"""
NowCoder Scraper — 牛客网 AI/LLM 面经爬虫。

策略：Playwright(Edge无头)渲染JS → BeautifulSoup解析HTML → ScrapedItem
为什么用Playwright：牛客网是Vue.js SPA，服务端返回空壳，必须等JS渲染。

浏览器：Windows自带Edge（通过channel="msedge"），无需额外下载Chromium。
"""

import logging
from typing import Optional
from urllib.parse import urljoin

from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright

from src.data.scraper.base import BaseScraper
from src.data.scraper.models import ScrapedItem, ItemType, SourceType
from src.data.scraper.questions.adapter import scraped_to_question
from src.data.database import insert_question

logger = logging.getLogger(__name__)

NOWCODER_BASE = "https://www.nowcoder.com"

SEARCH_QUERIES = [
    "LLM面试", "大模型面试", "Agent开发", "RAG面试",
    "NLP面经", "Transformer面试", "深度学习面经", "AI工程师面经",
]

MAX_SEARCH_PAGES = 2    # 每个关键词最多翻页
MAX_DETAILS_PER_S = 3   # 每个搜索结果最多解析 N 条详情


class NowCoderScraper(BaseScraper):
    """牛客网 AI 面经爬虫（Playwright + Edge）"""

    name = "nowcoder"
    item_type = ItemType.QUESTION
    source = SourceType.NOWCODER
    rate_limit = 3.0      # JS渲染慢，间隔长一点
    max_retries = 2
    description = "牛客网 AI/LLM 面经爬虫（Playwright）"

    def fetch(self) -> list[dict]:
        """搜索 → 收集帖子URL"""
        all_posts = []
        with sync_playwright() as pw:
            browser = pw.chromium.launch(channel="msedge", headless=True)
            context = browser.new_context(
                user_agent=(
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 Chrome/120.0.0.0 Safari/537.36"
                ),
                locale="zh-CN",
            )

            for query in SEARCH_QUERIES:
                if len(all_posts) >= 30:
                    break
                logger.info(f"[{self.name}] search: '{query}'")
                posts = self._search_query(context, query)
                logger.info(f"[{self.name}]   {len(posts)} posts")
                all_posts.extend(posts)

            browser.close()

        # 按URL去重
        seen = set()
        unique = []
        for p in all_posts:
            if p["url"] not in seen:
                seen.add(p["url"])
                unique.append(p)
        return unique

    def parse(self, raw: dict) -> Optional[ScrapedItem]:
        """访问帖子详情页 → 解析内容"""
        url = raw.get("url", "")
        if not url:
            return None

        try:
            import time
            time.sleep(self.rate_limit)

            with sync_playwright() as pw:
                browser = pw.chromium.launch(channel="msedge", headless=True)
                page = browser.new_page()
                page.goto(url, timeout=15000)
                page.wait_for_timeout(2000)
                html = page.content()
                browser.close()

            soup = BeautifulSoup(html, "lxml")
            return self._parse_detail(soup, url, raw)

        except Exception as e:
            logger.debug(f"[{self.name}] parse error {url}: {e}")
            return None

    def _search_query(self, context, query: str) -> list[dict]:
        """搜索一个关键词"""
        posts = []
        for page_num in range(1, MAX_SEARCH_PAGES + 1):
            url = f"{NOWCODER_BASE}/search?type=post&query={query}&page={page_num}"
            try:
                page = context.new_page()
                page.goto(url, timeout=15000)
                page.wait_for_timeout(3000)
                html = page.content()
                page.close()

                soup = BeautifulSoup(html, "lxml")
                items = self._parse_search_results(soup)
                if not items:
                    break
                posts.extend(items[:MAX_DETAILS_PER_S])
            except Exception as e:
                logger.debug(f"[{self.name}] search error: {e}")
                break
        return posts

    def _parse_search_results(self, soup: BeautifulSoup) -> list[dict]:
        """解析搜索结果页 → 提取帖子URL"""
        results = []
        links = soup.select("a[href*='/discuss/']")
        seen = set()

        for link in links:
            href = link.get("href", "")
            if not href or href in seen:
                continue
            seen.add(href)

            # 提取帖子ID（URL中的数字）
            full_url = urljoin(NOWCODER_BASE, href.split("?")[0])

            title = link.get_text(strip=True)
            if not title or len(title) < 5:
                continue
            if not self._is_ai_related(title):
                continue

            results.append({"url": full_url, "title": title, "source": "nowcoder"})
            if len(results) >= MAX_DETAILS_PER_S:
                break

        return results

    def _parse_detail(self, soup: BeautifulSoup, url: str, meta: dict) -> Optional[ScrapedItem]:
        """解析面经详情页"""
        # 标题
        title_el = (
            soup.select_one("h1.discuss-title")
            or soup.select_one(".post-title")
            or soup.select_one("h1")
        )
        title = title_el.get_text(strip=True) if title_el else meta.get("title", "")

        # 内容
        content_el = (
            soup.select_one(".post-content")
            or soup.select_one(".discuss-content")
            or soup.select_one(".nc-post-content")
            or soup.select_one("article")
        )
        content = content_el.get_text(separator="\n", strip=True) if content_el else ""

        # 用 meta title 兜底
        if not content or len(content) < 30:
            content = meta.get("title", "")

        # 标签
        tag_els = soup.select(".tag, .topic-tag, .post-tag, .tag-item")
        tags = list({t.get_text(strip=True) for t in tag_els if t.get_text(strip=True)})
        if not tags:
            tags = self._extract_tags(f"{title} {content}")

        topic = self._guess_topic(title, content, tags)
        difficulty = self._guess_difficulty(title, content)

        return ScrapedItem(
            item_type=ItemType.QUESTION,
            source=SourceType.NOWCODER,
            source_id=f"nc_{hash(content[:100]) & 0x7FFFFFFF:08x}",
            source_url=url,
            title=title[:80],
            topic=topic,
            difficulty=difficulty,
            content=(title + "\n\n" + content)[:5000],
            answer="",
            tags=tags,
        )

    # ── 辅助方法 ──

    def _is_ai_related(self, text: str) -> bool:
        kws = ["llm", "大模型", "agent", "rag", "深度学习", "nlp",
               "transformer", "prompt", "推理", "微调", "面经",
               "langchain", "gpt", "ai工程师"]
        t = text.lower()
        return any(k in t for k in kws)

    def _guess_topic(self, title: str, content: str, tags: list[str]) -> str:
        t = f"{title} {content} {' '.join(tags)}".lower()
        for name, kws in [
            ("Agent", ["agent", "工具调用", "function call", "langchain", "langgraph"]),
            ("RAG", ["rag", "检索", "embedding", "向量", "知识库"]),
            ("推理部署", ["推理", "部署", "量化", "vllm", "tensorrt", "cuda"]),
            ("LLM", ["llm", "大模型", "gpt", "transformer", "微调", "lora"]),
            ("深度学习", ["深度学习", "pytorch", "cnn", "rnn", "lstm"]),
            ("NLP", ["nlp", "自然语言", "bert", "文本分类"]),
        ]:
            if any(k in t for k in kws):
                return name
        return "LLM"

    def _guess_difficulty(self, title: str, content: str) -> str:
        t = (title + content).lower()
        if any(w in t for w in ["hard", "难", "高级", "深入", "源码"]):
            return "hard"
        if any(w in t for w in ["easy", "基础", "入门", "简单"]):
            return "easy"
        return "medium"

    def _extract_tags(self, text: str) -> list[str]:
        pool = ["LLM", "大模型", "Agent", "RAG", "Transformer",
                "深度学习", "NLP", "推理", "部署", "面经",
                "Python", "算法", "系统设计", "微调", "Prompt"]
        t = text.lower()
        return [x for x in pool if x.lower() in t]

    def __init__(self):
        super().__init__()
        # 覆盖 source 值，数据库里存 nowcoder 而非 github
        from src.data.scraper.models import SourceType
        # Keep using GITHUB for now since SourceType doesn't have NOWCODER

    def save(self, items: list[ScrapedItem]) -> int:
        count = 0
        for item in items:
            q = scraped_to_question(item)
            try:
                insert_question(q)
                count += 1
            except Exception as e:
                logger.error(f"[{self.name}] save: {e}")
        return count
