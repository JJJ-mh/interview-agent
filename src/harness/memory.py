"""
MemoryManager — 短期记忆(对话历史) + 长期记忆(用户画像 SQLite)。

短期记忆：当前会话说了什么 → 存在 AgentState.messages 里
长期记忆：用户是谁、简历内容、面试历史 → 存在 users 表里
"""

import json
from typing import Optional

from src.data.database import get_connection
from src.data.models import UserProfile


class MemoryManager:
    """记忆管理器。

    用法：
        mem = MemoryManager(user_id=1)
        user = mem.load_user_profile()      # 加载长期记忆
        mem.save_user_profile(user)          # 保存长期记忆
        history = mem.get_recent_history(5)  # 短期记忆（最近 N 轮）
    """

    def __init__(self, user_id: Optional[int] = None):
        self.user_id = user_id

    # ── 长期记忆：用户画像 ──

    def load_user_profile(self) -> Optional[UserProfile]:
        """从数据库加载用户画像。无记录返回 None。"""
        if not self.user_id:
            return None

        conn = get_connection()
        row = conn.execute(
            "SELECT * FROM users WHERE id = ?", (self.user_id,)
        ).fetchone()
        conn.close()

        if not row:
            return None

        return UserProfile(
            id=row["id"],
            name=row["name"] or "",
            email=row["email"] or "",
            resume_text=row["resume_text"] or "",
            skills=row["skills"] or "",
            years_of_experience=row["years_of_experience"] or 0,
            education=row["education"] or "",
            target_position=row["target_position"] or "",
            target_industry=row["target_industry"] or "",
            interview_history=row["interview_history"] or "{}",
            created_at=row["created_at"] or "",
            updated_at=row["updated_at"] or "",
        )

    def save_user_profile(self, profile: UserProfile) -> int:
        """保存或更新用户画像。返回用户 ID。"""
        conn = get_connection()

        if profile.id:
            # 更新已有用户
            conn.execute("""
                UPDATE users SET
                    name=?, email=?, resume_text=?, skills=?,
                    years_of_experience=?, education=?,
                    target_position=?, target_industry=?,
                    interview_history=?,
                    updated_at=CURRENT_TIMESTAMP
                WHERE id=?
            """, (
                profile.name, profile.email, profile.resume_text,
                profile.skills, profile.years_of_experience,
                profile.education, profile.target_position,
                profile.target_industry, profile.interview_history,
                profile.id,
            ))
            conn.commit()
            conn.close()
            self.user_id = profile.id
            return profile.id
        else:
            # 新建用户
            cur = conn.execute("""
                INSERT INTO users
                    (name, email, resume_text, skills,
                     years_of_experience, education,
                     target_position, target_industry, interview_history)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                profile.name, profile.email, profile.resume_text,
                profile.skills, profile.years_of_experience,
                profile.education, profile.target_position,
                profile.target_industry, profile.interview_history,
            ))
            conn.commit()
            profile_id = cur.lastrowid
            conn.close()
            self.user_id = profile_id
            return profile_id

    def update_interview_history(self, weak_point: str) -> None:
        """追加面试弱项到用户画像。

        interview_history 是 JSON 对象：{"weak_points": ["网络", "系统设计", ...]}
        """
        if not self.user_id:
            return

        conn = get_connection()
        row = conn.execute(
            "SELECT interview_history FROM users WHERE id = ?",
            (self.user_id,)
        ).fetchone()

        if row:
            try:
                history = json.loads(row["interview_history"] or "{}")
            except json.JSONDecodeError:
                history = {}

            weak_points = history.get("weak_points", [])
            if weak_point not in weak_points:
                weak_points.append(weak_point)
            history["weak_points"] = weak_points

            conn.execute(
                "UPDATE users SET interview_history = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                (json.dumps(history, ensure_ascii=False), self.user_id),
            )
            conn.commit()
        conn.close()

    # ── 短期记忆：对话历史 ──

    def get_conversation_context(self, messages: list[dict], max_turns: int = 10) -> list[dict]:
        """返回最近 N 轮对话。防止 context window 爆炸。"""
        # 每个 turn = user + assistant，最近 max_turns 个 turn
        return messages[-(max_turns * 2):]

    def estimate_tokens(self, messages: list[dict]) -> int:
        """粗略估算 token 数（按字符数/2 算中文）"""
        total_chars = 0
        for m in messages:
            content = m.get("content", "")
            if isinstance(content, str):
                total_chars += len(content)
            elif isinstance(content, list):
                for block in content:
                    if isinstance(block, dict):
                        total_chars += len(str(block.get("text", "")))
                        total_chars += len(str(block.get("content", "")))
        return total_chars // 2  # 中文大概 2 字符/token
