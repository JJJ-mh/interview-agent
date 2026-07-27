"""
Question Adapter — ScrapedItem → Question dict (给 insert_question 用)。

爬虫不知道数据库 schema，Adapter 负责转换。
"""

from src.data.scraper.models import ScrapedItem


def scraped_to_question(item: ScrapedItem) -> dict:
    """ScrapedItem → dict，key 对齐 database.py 的 insert_question 命名参数。

    所有字段都给默认值，确保 dict 完整。
    """
    return {
        "topic": item.topic or "未分类",
        "difficulty": item.difficulty or "medium",
        "content": item.content or item.title,
        "reference_answer": item.answer or "",
        "tags": ",".join(item.tags) if item.tags else "",
        "source": item.source.value,
        "source_url": item.source_url,
        "source_id": item.source_id,
        "scraped_at": item.scraped_at,
        "is_active": 1,
    }
