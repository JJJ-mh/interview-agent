"""
NVIDIA Parser — NVIDIA 招聘 API 解析。

NVIDIA 有公开的 careers API (JSON)，返回标准格式。
"""

from typing import Optional

from src.data.scraper.models import ScrapedItem, ItemType, SourceType


class NVIDIAParser:

    @staticmethod
    def parse(raw: dict, company: dict) -> Optional[ScrapedItem]:
        title = raw.get("title", raw.get("name", ""))
        if not title:
            return None

        desc = raw.get("description", raw.get("detail", ""))

        return ScrapedItem(
            item_type=ItemType.JOB,
            source=SourceType.LINKEDIN,
            source_id=f"nvidia_{hash(title) & 0x7FFFFFFF:08x}",
            source_url=raw.get("url", raw.get("apply_url", "")),
            title=title,
            company="NVIDIA",
            job_type="AI Infra",
            description=desc[:3000],
            requirements=raw.get("requirements", "")[:2000],
            skills=_extract_skills(desc),
            salary_range="",
            location=raw.get("location", raw.get("city", "")),
        )


def _extract_skills(text: str) -> list[str]:
    text_lower = text.lower()
    pool = ["cuda", "c++", "python", "tensorrt", "gpu", "pytorch",
            "deep learning", "hpc", "llm", "transformer", "vllm"]
    return [s for s in pool if s in text_lower]
