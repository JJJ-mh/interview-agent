"""
ByteDance Parser — 字节跳动招聘页解析。

字节有公开的招聘 API（JSON 格式），不需要 HTML 解析。
API 返回标准的 JD 结构: {title, description, requirements, location, ...}
"""

from typing import Optional

from src.data.scraper.models import ScrapedItem, ItemType, SourceType
from src.data.scraper.jobs.career_page import CareerPageScraper


class ByteDanceParser:

    @staticmethod
    def parse(raw: dict, company: dict) -> Optional[ScrapedItem]:
        """解析字节 API 返回的单条 JD"""
        title = raw.get("title", raw.get("job_title", raw.get("name", "")))
        if not title:
            return None

        desc = raw.get("description", raw.get("jd", raw.get("detail", "")))
        reqs = raw.get("requirements", raw.get("qualification", ""))

        # 过滤非 AI 岗
        if not _is_ai_job(title, desc, reqs, company.get("keywords", [])):
            return None

        return ScrapedItem(
            item_type=ItemType.JOB,
            source=SourceType.LINKEDIN,
            source_id=f"bytedance_{hash(title) & 0x7FFFFFFF:08x}",
            source_url=raw.get("url", raw.get("apply_url", "")),
            title=title,
            company="字节跳动",
            job_type=_classify_job(title, desc, reqs),
            description=desc[:3000],
            requirements=reqs[:2000],
            skills=_extract_skills(desc, reqs),
            salary_range=raw.get("salary", ""),
            location=raw.get("location", raw.get("city", "")),
        )


def _is_ai_job(title: str, desc: str, reqs: str, keywords: list[str]) -> bool:
    """判断是否是 AI 相关岗位"""
    text = f"{title} {desc} {reqs}".lower()
    if not keywords:
        return True
    return any(kw.lower() in text for kw in keywords)


def _classify_job(title: str, desc: str, reqs: str) -> str:
    """AI应用 vs AI Infra"""
    text = f"{title} {desc} {reqs}".lower()
    infra_words = ["gpu", "cuda", "推理优化", "训练加速", "tensorrt", "vllm",
                   "部署", "分布式训练", "集群", "mlops", "量化"]
    app_words = ["agent", "rag", "langchain", "prompt", "对话",
                 "nlp", "应用开发", "llm application"]

    infra = sum(1 for w in infra_words if w in text)
    app = sum(1 for w in app_words if w in text)
    return "AI Infra" if infra > app else "AI应用"


def _extract_skills(desc: str, reqs: str) -> list[str]:
    """提取技能关键词"""
    text = f"{desc} {reqs}".lower()
    pool = [
        "python", "pytorch", "tensorflow", "cuda", "c++", "go",
        "langchain", "fastapi", "docker", "kubernetes",
        "redis", "kafka", "elasticsearch",
        "transformer", "llm", "rag", "agent",
        "vllm", "tensorrt", "deepspeed",
    ]
    return [s for s in pool if s.lower() in text]
