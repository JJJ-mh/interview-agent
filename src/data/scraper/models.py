"""
爬虫数据模型 — 爬虫产出的中间格式。

ScrapedItem 是爬虫和 Adapter 之间的通用契约：
  爬虫: 外部源 → ScrapedItem
  Adapter: ScrapedItem → Question/Job (dataclass)

为什么需要中间格式？
  不同源的数据格式各异（GitHub 是 {q, a, tags}，arxiv 是 {title, abstract}），
  爬虫不应知道内部 dataclass，只产出通用中间格式。
"""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Optional


class ItemType(Enum):
    QUESTION = "question"
    JOB = "job"


class SourceType(Enum):
    """数据源类型 — 决定去重策略"""
    GITHUB = "github"
    ARXIV = "arxiv"
    LINKEDIN = "linkedin"
    LAGOU = "lagou"
    NOWCODER = "nowcoder"
    MANUAL = "manual"


@dataclass
class ScrapedItem:
    """爬虫产出的中间格式。跟具体数据表解耦。

    source_id 是去重 key：同一源 + 同一 source_id = 重复。
    例如 GitHub 用 issue 编号，arxiv 用 paper ID，LinkedIn 用 job ID。
    """
    item_type: ItemType                     # question or job
    source: SourceType
    source_id: str                          # 外部源的唯一标识（去重 key）
    source_url: str = ""                    # 原文链接
    title: str = ""

    # ── 面试题专用字段 ──
    topic: str = ""                         # Python / 系统设计 / LLM
    difficulty: str = "medium"              # easy / medium / hard
    content: str = ""                       # 题目内容
    answer: str = ""                        # 参考答案
    tags: list[str] = field(default_factory=list)

    # ── JD 专用字段 ──
    company: str = ""                       # 公司名
    job_type: str = ""                      # "AI应用" / "AI Infra" / "传统后端"
    description: str = ""                   # 职位描述
    requirements: str = ""                  # 任职要求
    skills: list[str] = field(default_factory=list)
    salary_range: str = ""                  # 薪资范围
    location: str = ""                      # 工作地点

    # ── 元信息 ──
    scraped_at: str = field(default_factory=lambda: datetime.now().isoformat())
    raw_data: Optional[dict] = None         # 原始数据（调试用）


@dataclass
class ScrapeResult:
    """一次爬虫执行的结果"""
    source: str
    item_type: str
    fetched: int = 0    # 抓取到的原始条数
    new: int = 0        # 新入库条数
    skipped: int = 0    # 跳过（已存在）
    errors: int = 0     # 解析失败条数
    duration_seconds: float = 0.0
    error_details: list[str] = field(default_factory=list)

    @property
    def total(self) -> int:
        return self.new + self.skipped + self.errors

    def summary(self) -> str:
        return (
            f"[{self.source}] {self.item_type}: "
            f"fetched={self.fetched}, new={self.new}, "
            f"skipped={self.skipped}, errors={self.errors}, "
            f"time={self.duration_seconds:.1f}s"
        )


@dataclass
class ScrapeReport:
    """一次全量抓取的总报告"""
    results: list[ScrapeResult] = field(default_factory=list)
    started_at: str = field(default_factory=lambda: datetime.now().isoformat())
    finished_at: str = ""

    @property
    def total_new(self) -> int:
        return sum(r.new for r in self.results)

    @property
    def total_fetched(self) -> int:
        return sum(r.fetched for r in self.results)

    @property
    def total_errors(self) -> int:
        return sum(r.errors for r in self.results)

    def mark_finished(self):
        self.finished_at = datetime.now().isoformat()

    def summary(self) -> str:
        lines = [f"Scrape finished: {self.total_new} new, "
                 f"{self.total_errors} errors "
                 f"({len(self.results)} scrapers)"]
        for r in self.results:
            lines.append(f"  {r.summary()}")
        return "\n".join(lines)
