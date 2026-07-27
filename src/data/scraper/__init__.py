"""
Scraper 包 — 爬虫基础设施。

核心类:
  - BaseScraper    — 所有爬虫基类（重试/限速/去重）
  - ScraperRegistry — 自动发现+注册
  - ScrapedItem    — 中间数据格式
  - ScrapeReport   — 抓取总报告

扩展: 新加爬虫 = questions/或 jobs/下新建 .py → 在 __init__.py 中 import
"""
from src.data.scraper.registry import ScraperRegistry
from src.data.scraper.models import ScrapedItem, ScrapeResult, ScrapeReport
from src.data.scraper.base import BaseScraper

__all__ = [
    "ScraperRegistry",
    "ScrapedItem",
    "ScrapeResult",
    "ScrapeReport",
    "BaseScraper",
]
