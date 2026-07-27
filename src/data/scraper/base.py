"""
BaseScraper — 所有爬虫的基类。

提供：
  - 限速 (rate_limit: 每秒最多 N 个请求)
  - 重试 (max_retries: 失败后重试 N 次)
  - 去重 (dedup_key: source_type + source_id 唯一)
  - 错误隔离 (单个 item 解析失败不中断整个爬取)

子类只需实现:
  - fetch()   → 从源获取原始数据，返回 list[dict]
  - parse()   → 原始数据 → ScrapedItem
  - clean()   → 去重 + 过滤（有默认实现）

依赖关系：
  BaseScraper → ScrapedItem (中间格式) → Adapter → Question/Job (入库)
"""

import time
import logging
from abc import ABC, abstractmethod
from datetime import datetime
from typing import Optional

from src.data.scraper.models import ScrapedItem, ScrapeResult, ItemType, SourceType

logger = logging.getLogger(__name__)


class ScraperError(Exception):
    """爬虫异常 — 不中断整体流程，向上汇报"""
    pass


class BaseScraper(ABC):
    """所有爬虫的基类。

    子类示例:
        class GitHubLLMScraper(BaseScraper):
            name = "github_llm"
            item_type = ItemType.QUESTION
            source = SourceType.GITHUB
            rate_limit = 0.5  # 每 2 秒一个请求

            def fetch(self) -> list[dict]: ...
            def parse(self, raw: dict) -> Optional[ScrapedItem]: ...
    """

    # ── 子类必须覆盖 ──
    name: str = ""              # 唯一标识
    item_type: ItemType = None  # question or job
    source: SourceType = None   # github / arxiv / linkedin / lagou

    # ── 子类可选覆盖 ──
    rate_limit: float = 1.0     # 每次请求的最小间隔（秒）
    max_retries: int = 3        # 单个请求失败最大重试次数
    request_timeout: int = 30   # 请求超时（秒）
    description: str = ""       # 爬虫描述

    def __init__(self):
        if not self.name or not self.item_type or not self.source:
            raise ValueError(f"{self.__class__.__name__}: 必须定义 name, item_type, source")
        self._last_request_time: float = 0.0
        self._conn = None

    # ── 公共入口 ──

    def run(self) -> ScrapeResult:
        """执行一次完整爬取：fetch → parse → clean。

        Returns:
            ScrapeResult — 包含新增/跳过/错误计数
        """
        start = time.time()
        result = ScrapeResult(
            source=self.name,
            item_type=self.item_type.value,
        )

        try:
            raw_items = self.fetch()
            result.fetched = len(raw_items)
            logger.info(f"[{self.name}] fetched {result.fetched} items")
        except Exception as e:
            result.errors = 1
            result.error_details.append(f"fetch failed: {e}")
            result.duration_seconds = time.time() - start
            return result

        # 解析每条数据
        items: list[ScrapedItem] = []
        for i, raw in enumerate(raw_items):
            try:
                item = self.parse(raw)
                if item is not None:
                    items.append(item)
            except Exception as e:
                result.errors += 1
                result.error_details.append(f"parse[{i}]: {e}")

        # 去重 + 过滤
        try:
            new_items = self.clean(items)
            result.skipped = len(items) - len(new_items)
        except Exception as e:
            result.errors += 1
            result.error_details.append(f"clean: {e}")
            new_items = items

        # 入库
        result.new = self.save(new_items)
        result.duration_seconds = time.time() - start
        logger.info(f"[{self.name}] {result.summary()}")
        return result

    # ── 子类必须实现 ──

    @abstractmethod
    def fetch(self) -> list[dict]:
        """从数据源拉取原始数据。

        Returns:
            list[dict] — 每条原始记录的 dict
        """
        ...

    @abstractmethod
    def parse(self, raw: dict) -> Optional[ScrapedItem]:
        """解析一条原始数据为 ScrapedItem。

        Returns:
            ScrapedItem — 解析成功
            None — 跳过这一条（不符合要求，不视为错误）
        """
        ...

    # ── 子类可选覆盖 ──

    def clean(self, items: list[ScrapedItem]) -> list[ScrapedItem]:
        """去重：移除 source + source_id 已存在的 item。

        子类可以覆盖来做额外过滤（如去除低质量题目）。
        """
        from src.data.database import get_connection

        seen_ids = self._get_existing_source_ids()
        new_items = []
        for item in items:
            key = f"{item.source.value}:{item.source_id}"
            if key in seen_ids:
                continue
            if key in {f"{i.source.value}:{i.source_id}" for i in new_items}:
                continue
            new_items.append(item)
        return new_items

    def save(self, items: list[ScrapedItem]) -> int:
        """批量入库。子类可覆盖以使用 Adapter 做格式转换。"""
        raise NotImplementedError("子类需实现 save() 或覆盖为 Adapter 调用")

    # ── 工具方法 ──

    def _rate_limit_wait(self) -> None:
        """限速：确保两次请求间隔 >= rate_limit 秒"""
        elapsed = time.time() - self._last_request_time
        if elapsed < self.rate_limit:
            time.sleep(self.rate_limit - elapsed)
        self._last_request_time = time.time()

    def _retry_request(self, fn, *args, **kwargs):
        """带重试的 HTTP 请求"""
        import requests

        last_error = None
        for attempt in range(1, self.max_retries + 1):
            try:
                self._rate_limit_wait()
                return fn(*args, **kwargs)
            except requests.RequestException as e:
                last_error = e
                if attempt < self.max_retries:
                    wait = 2 ** attempt  # 指数退避: 2s, 4s, 8s
                    logger.warning(f"[{self.name}] retry {attempt}/{self.max_retries} after {wait}s: {e}")
                    time.sleep(wait)
        raise ScraperError(f"重试 {self.max_retries} 次后仍失败: {last_error}")

    def _get_existing_source_ids(self) -> set[str]:
        """查询数据库中该源已有的 source_id，用于去重"""
        from src.data.database import get_connection

        conn = get_connection()
        table = "questions" if self.item_type == ItemType.QUESTION else "jobs"

        # 检查 source_id 列是否存在
        cols = [r[1] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()]
        if "source_id" not in cols:
            conn.close()
            return set()

        rows = conn.execute(
            f"SELECT source, source_id FROM {table} WHERE source_id IS NOT NULL"
        ).fetchall()
        conn.close()
        return {f"{r['source']}:{r['source_id']}" for r in rows}

    def __repr__(self):
        return f"<{self.__class__.__name__}: {self.name} ({self.item_type.value})>"
