"""
索引构建器 — 将题库、JD、简历知识向量化入库。

首次运行会自动下载 embedding 模型（~100MB），
然后把所有知识库内容编码为向量存入 Chroma。

用法:
  python -m src.rag.indexer          # 手动运行索引
  from src.rag.indexer import ensure_indexed
  ensure_indexed()                   # 首次调用自动索引
"""

import json
import logging
from pathlib import Path

from src.data.database import get_connection
from src.rag.vector_store import init_all, index_texts

logger = logging.getLogger(__name__)

KNOWLEDGE_DIR = Path(__file__).parent / "knowledge"

_indexed = False


def ensure_indexed():
    """确保所有知识库已索引（幂等，多次调用只执行一次）"""
    global _indexed
    if _indexed:
        return
    _indexed = True
    build_all()


def build_all():
    """重建所有索引"""
    logger.info("Building RAG indexes...")
    init_all()

    _index_questions()
    _index_jobs()
    _index_resume_knowledge()

    logger.info("RAG indexes ready")


def _index_questions():
    """索引面试题库"""
    conn = get_connection()
    rows = conn.execute("SELECT id, topic, difficulty, content, tags FROM questions WHERE is_active = 1").fetchall()
    conn.close()

    texts, metadatas, ids = [], [], []
    for r in rows:
        text = f"[{r['topic']}] [{r['difficulty']}] {r['content'][:2000]}"
        texts.append(text)
        metadatas.append({"id": r["id"], "topic": r["topic"], "difficulty": r["difficulty"], "tags": r["tags"] or ""})
        ids.append(f"q_{r['id']}")

    index_texts("questions", texts, metadatas, ids)
    logger.info(f"  questions: {len(texts)} indexed")


def _index_jobs():
    """索引岗位 JD — 全部来自 SQLite 真实数据"""
    conn = get_connection()
    rows = conn.execute(
        "SELECT id, title, company, job_type, description, requirements, skills "
        "FROM jobs WHERE is_active = 1"
    ).fetchall()
    conn.close()

    texts, metadatas, ids = [], [], []
    for r in rows:
        text = (
            f"{r['title']} @ {r['company']} [{r['job_type']}] "
            f"要求: {r['requirements'][:500]} 技能: {r['skills']}"
        )
        texts.append(text)
        metadatas.append({
            "id": r["id"], "title": r["title"],
            "company": r["company"], "job_type": r["job_type"] or "",
        })
        ids.append(f"jd_{r['id']}")

    index_texts("jobs", texts, metadatas, ids)
    logger.info(f"  jobs: {len(texts)} indexed (all from real JDs)")


def _index_resume_knowledge():
    """索引简历优化知识 — 从真实数据源构建，不手写。

    数据来源:
      1. 简历指南 (GitHub开源 + 社区总结) — 爬虫入库到 questions 表
      2. AI技能热词 — LLM从SQLite真实JD中提取，不做假数据
    """
    texts, metadatas, ids = [], [], []

    # 1. 简历指南（从 questions 表中读取 resume_guide 爬虫入库的数据）
    conn = get_connection()
    rows = conn.execute(
        "SELECT id, content, tags FROM questions WHERE topic='简历优化' AND is_active=1"
    ).fetchall()
    conn.close()

    if not rows:
        # 爬虫没跑过，先跑一次
        from src.data.scraper.questions.resume_guide import ResumeGuideScraper
        logger.info("  首次运行简历指南爬虫...")
        scraper = ResumeGuideScraper()
        result = scraper.run()
        logger.info(f"  {result.summary()}")
        conn = get_connection()
        rows = conn.execute(
            "SELECT id, content, tags FROM questions WHERE topic='简历优化' AND is_active=1"
        ).fetchall()
        conn.close()

    for r in rows:
        texts.append(r["content"][:2000])
        metadatas.append({"source": "resume_guide", "id": r["id"]})
        ids.append(f"res_guide_{r['id']}")

    # 2. AI 技能热词（LLM 从真实 JD 中提取）
    from src.data.scraper.questions.resume_guide import extract_skills_from_jobs
    real_skills = extract_skills_from_jobs()

    if not real_skills:
        # JD 太少（<1条），LLM 无法提取技能
        logger.info("  技能提取: JD 数据不足，跳过（至少需要 1 条 JD）")
    else:
        for i, item in enumerate(real_skills):
            text = (
                f"{item['skill']} [{item['category']}] "
                f"频率:{item['frequency']} 趋势:{item['trend']} 掌握程度:{item['required_level']}"
            )
            texts.append(text)
            metadatas.append({
                "source": "jd_extracted_skill",
                "skill": item["skill"],
                "category": item["category"],
                "frequency": item["frequency"],
            })
            ids.append(f"jd_skill_{i}")

    index_texts("resume_know", texts, metadatas, ids)
    logger.info(f"  resume_know: {len(texts)} indexed "
                f"(resume guides + {len(real_skills)} extracted skills from real JDs)")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    build_all()
    print("\nRAG indexing complete")
