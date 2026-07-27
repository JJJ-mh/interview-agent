"""
Job Adapter — ScrapedItem → Job dict (给 insert_job 用)。
"""

from src.data.scraper.models import ScrapedItem


def scraped_to_job(item: ScrapedItem) -> dict:
    """ScrapedItem → dict，key 对齐 database.py 的 insert_job 命名参数。"""
    return {
        "title": item.title or "未命名岗位",
        "company": item.company or "",
        "description": item.description or "",
        "requirements": item.requirements or "",
        "skills": ",".join(item.skills) if item.skills else "",
        "salary_range": item.salary_range or "",
        "location": item.location or "",
        "job_type": item.job_type or "",
        "source": item.source.value,
        "source_url": item.source_url,
        "source_id": item.source_id,
        "scraped_at": item.scraped_at,
        "is_active": 1,
    }
