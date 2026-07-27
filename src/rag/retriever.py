"""
统一检索接口 — 三个检索入口对应三个工具增强场景。

用法:
  from src.rag.retriever import search_questions, search_jobs, search_resume_tips
"""

from src.rag.vector_store import search
from src.rag.indexer import ensure_indexed


def search_questions(query: str, top_k: int = 5) -> list[dict]:
    """语义检索面试题"""
    ensure_indexed()
    return search("questions", query, top_k)


def search_jobs(query: str, top_k: int = 5) -> list[dict]:
    """语义检索 JD"""
    ensure_indexed()
    return search("jobs", query, top_k)


def search_resume_tips(query: str, top_k: int = 5) -> list[dict]:
    """检索简历技巧 + AI技能热词"""
    ensure_indexed()
    return search("resume_know", query, top_k)


def search_all(query: str, top_k: int = 3) -> dict:
    """全库检索（一次查询三个 collection）"""
    return {
        "questions": search_questions(query, top_k),
        "jobs": search_jobs(query, top_k),
        "resume_tips": search_resume_tips(query, top_k),
    }
