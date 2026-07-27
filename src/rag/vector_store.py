"""
Chroma 向量库 — 三个 collection 分别管理不同知识库。

Collections:
  - questions:    面试题库 (语义检索题目)
  - jobs:         岗位JD + JD片段 (JD 语义匹配)
  - resume_know:  简历技巧 + AI技能热词

设计原则：每个 collection 独立索引，互不干扰。
"""

import os
import chromadb
from pathlib import Path
from threading import Lock

from src.rag.embedder import embed
from src.config import DATA_DIR

DB_PATH = str(DATA_DIR / "chroma_db")
os.makedirs(DB_PATH, exist_ok=True)

_client: chromadb.PersistentClient = None
_lock = Lock()


def _get_client() -> chromadb.PersistentClient:
    global _client
    if _client is None:
        with _lock:
            if _client is None:
                _client = chromadb.PersistentClient(path=DB_PATH)
    return _client


_COLLECTIONS = {}


def get_collection(name: str) -> chromadb.Collection:
    """获取或创建 collection"""
    if name not in _COLLECTIONS:
        client = _get_client()
        _COLLECTIONS[name] = client.get_or_create_collection(name)
    return _COLLECTIONS[name]


# ── 初始化 ──

def init_all():
    """确保三个 collection 存在"""
    for name in ["questions", "jobs", "resume_know"]:
        get_collection(name)


def index_texts(collection_name: str, texts: list[str],
                metadatas: list[dict] = None, ids: list[str] = None):
    """批量向量化 + 入库"""
    if not texts:
        return

    collection = get_collection(collection_name)
    vectors = embed(texts)
    ids = ids or [f"{collection_name}_{i}" for i in range(len(texts))]
    metadatas = metadatas or [{}] * len(texts)

    # 清空重建（简单策略，生产环境应增量更新）
    try:
        collection.delete(ids=collection.get()["ids"])
    except Exception:
        pass

    collection.add(embeddings=vectors, documents=texts, metadatas=metadatas, ids=ids)


def search(collection_name: str, query: str, top_k: int = 5) -> list[dict]:
    """语义搜索"""
    collection = get_collection(collection_name)
    if collection.count() == 0:
        return []

    query_vec = embed([query])[0]
    results = collection.query(query_embeddings=[query_vec], n_results=min(top_k, collection.count()))

    items = []
    if results["ids"] and results["ids"][0]:
        for i in range(len(results["ids"][0])):
            items.append({
                "id": results["ids"][0][i],
                "text": results["documents"][0][i] if results["documents"] and results["documents"][0] else "",
                "metadata": results["metadatas"][0][i] if results["metadatas"] and results["metadatas"][0] else {},
                "score": results["distances"][0][i] if results["distances"] and results["distances"][0] else 0,
            })
    return items
