"""
数据库层 — SQLite 初始化 + 基本 CRUD 操作。

设计原则：
  - 表结构尽量简单，够用即可
  - 每个表都有 created_at，方便追溯
  - Trace 表独立，不跟业务表耦合（trace 是横切关注点）
"""
import sqlite3
import os
import json
from pathlib import Path
from typing import Optional

from src.config import DATABASE_PATH


def get_connection() -> sqlite3.Connection:
    """获取数据库连接。

    为什么封装一个函数而不是直接 connect？
      方便以后切换数据库类型（比如换 PostgreSQL 只改这里）
    """
    conn = sqlite3.connect(str(DATABASE_PATH))
    conn.row_factory = sqlite3.Row  # 让查询结果可以用 row['column'] 访问
    conn.execute("PRAGMA journal_mode=WAL")  # 写入性能更好
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init_db():
    """初始化数据库 — 创建所有表（如果不存在）。

    可以反复调用，CREATE TABLE IF NOT EXISTS 幂等。
    """
    os.makedirs(DATABASE_PATH.parent, exist_ok=True)
    conn = get_connection()

    # ── 面试题库 ──
    conn.execute("""
        CREATE TABLE IF NOT EXISTS questions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            topic TEXT NOT NULL,
            difficulty TEXT NOT NULL DEFAULT 'medium',
            content TEXT NOT NULL,
            reference_answer TEXT DEFAULT '',
            tags TEXT DEFAULT '',
            source TEXT DEFAULT 'manual',
            source_url TEXT DEFAULT '',
            source_id TEXT DEFAULT '',
            scraped_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            is_active INTEGER DEFAULT 1,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # ── 岗位 JD 库 ──
    conn.execute("""
        CREATE TABLE IF NOT EXISTS jobs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            company TEXT DEFAULT '',
            description TEXT NOT NULL,
            requirements TEXT DEFAULT '',
            skills TEXT DEFAULT '',
            salary_range TEXT DEFAULT '',
            location TEXT DEFAULT '',
            job_type TEXT DEFAULT '',
            source TEXT DEFAULT 'manual',
            source_url TEXT DEFAULT '',
            source_id TEXT DEFAULT '',
            scraped_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            is_active INTEGER DEFAULT 1,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    # 兼容旧表：如果表已存在但缺少新列，逐个补充
    _migrate_schema(conn)

    # ── 用户画像 — 长期记忆的载体 ──
    conn.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT DEFAULT '',
            email TEXT DEFAULT '',
            resume_text TEXT DEFAULT '',
            skills TEXT DEFAULT '',
            years_of_experience INTEGER DEFAULT 0,
            education TEXT DEFAULT '',
            target_position TEXT DEFAULT '',
            target_industry TEXT DEFAULT '',
            interview_history TEXT DEFAULT '{}',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # ── Trace — 可观测性的核心 ──
    conn.execute("""
        CREATE TABLE IF NOT EXISTS traces (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id TEXT NOT NULL,
            step INTEGER NOT NULL,
            event_type TEXT NOT NULL,
            module TEXT DEFAULT '',
            detail TEXT DEFAULT '{}',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # ── 评测结果记录 ──
    conn.execute("""
        CREATE TABLE IF NOT EXISTS eval_results (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            eval_name TEXT NOT NULL,
            module TEXT NOT NULL,
            total_cases INTEGER NOT NULL,
            passed_cases INTEGER NOT NULL,
            accuracy REAL NOT NULL,
            details TEXT DEFAULT '[]',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    conn.commit()
    conn.close()
    print(f"✅ 数据库初始化完成: {DATABASE_PATH}")


def _migrate_schema(conn: sqlite3.Connection) -> None:
    """增量迁移：给旧表补新列，使旧数据库升级后可用。

    设计原则：SQLite 不支持 IF NOT EXISTS for ALTER TABLE，
    所以用 try/except 逐个尝试添加新列。
    如果数据库是新建的（schema 已含新列），这些语句会报错但被静默忽略。
    """
    migrations = {
        "questions": [
            "source_url TEXT DEFAULT ''",
            "source_id TEXT DEFAULT ''",
            "scraped_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP",
            "is_active INTEGER DEFAULT 1",
        ],
        "jobs": [
            "job_type TEXT DEFAULT ''",
            "source_url TEXT DEFAULT ''",
            "source_id TEXT DEFAULT ''",
            "scraped_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP",
            "is_active INTEGER DEFAULT 1",
        ],
    }
    for table, columns in migrations.items():
        for col_def in columns:
            col_name = col_def.split()[0]
            try:
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {col_def}")
            except sqlite3.OperationalError:
                pass  # 列已存在


# ── 基础 CRUD 操作 ──

def insert_question(q: dict) -> int:
    """插入一道面试题，返回插入的 ID"""
    conn = get_connection()
    cur = conn.execute("""
        INSERT INTO questions
            (topic, difficulty, content, reference_answer, tags,
             source, source_url, source_id, scraped_at, is_active)
        VALUES
            (:topic, :difficulty, :content, :reference_answer, :tags,
             :source, :source_url, :source_id, :scraped_at, :is_active)
    """, q)
    conn.commit()
    qid = cur.lastrowid
    conn.close()
    return qid


def search_questions(topic: str = "", difficulty: str = "", keyword: str = "", limit: int = 10) -> list[dict]:
    """搜索面试题 — 支持按 topic、难度、关键词筛选"""
    conn = get_connection()
    query = "SELECT * FROM questions WHERE 1=1"
    params = {}

    if topic:
        query += " AND topic = :topic"
        params["topic"] = topic
    if difficulty:
        query += " AND difficulty = :difficulty"
        params["difficulty"] = difficulty
    if keyword:
        query += " AND (content LIKE :kw OR tags LIKE :kw)"
        params["kw"] = f"%{keyword}%"

    query += " ORDER BY created_at DESC LIMIT :limit"
    params["limit"] = limit

    rows = conn.execute(query, params).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def insert_trace(session_id: str, step: int, event_type: str, module: str, detail: dict) -> int:
    """记录一条 trace"""
    conn = get_connection()
    cur = conn.execute("""
        INSERT INTO traces (session_id, step, event_type, module, detail)
        VALUES (:session_id, :step, :event_type, :module, :detail)
    """, {
        "session_id": session_id,
        "step": step,
        "event_type": event_type,
        "module": module,
        "detail": json.dumps(detail, ensure_ascii=False)
    })
    conn.commit()
    tid = cur.lastrowid
    conn.close()
    return tid


def insert_job(j: dict) -> int:
    """插入一个岗位 JD，返回插入的 ID"""
    conn = get_connection()
    cur = conn.execute("""
        INSERT INTO jobs
            (title, company, description, requirements, skills,
             salary_range, location, job_type,
             source, source_url, source_id, scraped_at, is_active)
        VALUES
            (:title, :company, :description, :requirements, :skills,
             :salary_range, :location, :job_type,
             :source, :source_url, :source_id, :scraped_at, :is_active)
    """, j)
    conn.commit()
    jid = cur.lastrowid
    conn.close()
    return jid


def search_jobs_by_keyword(keyword: str = "", limit: int = 10) -> list[dict]:
    """搜索岗位 JD — 关键词匹配"""
    conn = get_connection()
    rows = conn.execute("""
        SELECT * FROM jobs
        WHERE is_active = 1
          AND (title LIKE :kw OR description LIKE :kw OR skills LIKE :kw
               OR job_type LIKE :kw)
        ORDER BY scraped_at DESC
        LIMIT :limit
    """, {"kw": f"%{keyword}%", "limit": limit}).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_session_traces(session_id: str) -> list[dict]:
    """获取一次会话的完整决策链"""
    conn = get_connection()
    rows = conn.execute(
        "SELECT * FROM traces WHERE session_id = ? ORDER BY step", (session_id,)
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


if __name__ == "__main__":
    # 直接运行此文件可以测试数据库初始化
    init_db()
