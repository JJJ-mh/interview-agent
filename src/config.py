"""
配置管理 — 统一管理所有配置项。

为什么要有 config 模块？
  1. 所有配置集中一处，改环境变量/路径不影响业务代码
  2. 不同环境（开发/生产）只需改这里
"""
import os
from pathlib import Path
from dotenv import load_dotenv

# 项目根目录
PROJECT_ROOT = Path(__file__).parent.parent

# 加载 .env 文件
load_dotenv(PROJECT_ROOT / ".env")

# ── API 配置 ──
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
ANTHROPIC_BASE_URL = os.getenv("ANTHROPIC_BASE_URL", "https://api.anthropic.com")
DEFAULT_MODEL = os.getenv("DEFAULT_MODEL", "claude-sonnet-4-20250514")

# ── 数据库配置 ──
DATABASE_PATH = PROJECT_ROOT / "data" / "interview_agent.db"

# ── 数据目录 ──
DATA_DIR = PROJECT_ROOT / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)  # 确保存在

# ── Trace 配置 ──
TRACE_ENABLED = True  # 是否启用全量 tracing
TRACE_DB_PATH = DATABASE_PATH  # traces 和业务数据共用 SQLite

# ── 面试配置 ──
DEFAULT_INTERVIEW_ROUNDS = 5     # 默认面试题数
MAX_ANSWER_LENGTH = 5000         # 单次回答最大字符数


def validate_config():
    """启动时校验配置是否完整，缺失项给出明确提示"""
    errors = []
    if not ANTHROPIC_API_KEY:
        errors.append("ANTHROPIC_API_KEY 未设置，请复制 .env.example 为 .env 并填入 API Key")
    if errors:
        print("⚠️ 配置警告：")
        for e in errors:
            print(f"  - {e}")
        return False
    return True
