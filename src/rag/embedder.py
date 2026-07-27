"""
Embedding 封装 — 用 sentence-transformers 本地模型。

选型: BAAI/bge-small-zh-v1.5
  - 中文语义好，~100MB，首次自动下载
  - 本地运行，不依赖外部 API

单例模式确保模型只加载一次。
"""

import os
# 国内网络使用镜像 — 必须在 import sentence_transformers 之前设置
if "HF_ENDPOINT" not in os.environ:
    os.environ["HF_ENDPOINT"] = "https://hf-mirror.com"

from pathlib import Path
from threading import Lock
from sentence_transformers import SentenceTransformer

_MODEL_NAME = "BAAI/bge-small-zh-v1.5"
_model: SentenceTransformer = None
_lock = Lock()


def get_embedder() -> SentenceTransformer:
    """获取 embedding 模型（全局单例）"""
    global _model
    if _model is None:
        with _lock:
            if _model is None:
                _model = SentenceTransformer(_MODEL_NAME)
    return _model


def embed(texts: list[str]) -> list[list[float]]:
    """将文本列表转为向量列表"""
    model = get_embedder()
    return model.encode(texts, normalize_embeddings=True).tolist()


def embed_one(text: str) -> list[float]:
    """单条文本向量化"""
    return embed([text])[0]
