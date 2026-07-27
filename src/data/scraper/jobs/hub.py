"""
JD 爬虫统一入口 — 遍历所有公司，逐家爬取。

用法:
  from src.data.scraper.jobs.hub import run_all_job_scrapers
  report = run_all_job_scrapers()
"""

import logging

from src.data.scraper.models import ScrapeReport
from src.data.scraper.jobs.company_list import COMPANIES
from src.data.scraper.jobs.career_page import CareerPageScraper

logger = logging.getLogger(__name__)


def run_all_job_scrapers() -> ScrapeReport:
    """遍历公司列表，逐家爬取 JD。

    Returns:
        ScrapeReport — 汇总每家公司的抓取结果
    """
    report = ScrapeReport()

    for company in COMPANIES:
        slug = company["slug"]
        logger.info(f"Scraping {company['name']} ({slug})...")

        scraper = CareerPageScraper(company_slug=slug)
        result = scraper.run()
        report.results.append(result)
        logger.info(f"  {result.summary()}")

    report.mark_finished()
    logger.info(f"\n{report.summary()}")
    return report


def run_company(slug: str) -> dict:
    """抓取单家公司"""
    scraper = CareerPageScraper(company_slug=slug)
    result = scraper.run()
    return {"company": slug, "result": result.summary()}


# ── 命令行入口 ──

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    report = run_all_job_scrapers()
    print(f"\nDone: {report.total_new} new JDs")
