"""
会话状态 — Agent 做决策时需要的所有"当前信息"。

State 只存运行时信息，不存长期记忆（长期记忆在 MemoryManager）。
State 的生命周期 = 一次会话，会话结束可以序列化到 DB。
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional


@dataclass
class AgentState:
    """Agent 的当前状态 — "现在在哪，说了什么，进行到哪了"。

    注意：messages 格式跟 Anthropic Messages API 对齐：
      {"role": "user" | "assistant", "content": "..." | [{...}]}
    这样传给 SDK 不需要转换。
    """

    # ── 会话标识 ──
    session_id: str = field(default_factory=lambda: datetime.now().strftime("%Y%m%d-%H%M%S-%f"))
    user_id: Optional[int] = None

    # ── 当前模块 ──
    module: str = ""  # "resume" | "job_match" | "interview"

    # ── 对话历史 (Anthropic 格式) ──
    messages: list[dict] = field(default_factory=list)

    # ── 模块特定上下文 ──
    # interview: {"topic": "Python", "difficulty": "medium", "round": 3, "score": 75}
    # resume:    {"resume_text": "...", "parsed_skills": [...]}
    # job_match: {"target_company": "字节", "target_role": "后端"}
    context: dict = field(default_factory=dict)

    # ── 步数计数器 ──
    step: int = 0

    def add_user_message(self, content: str) -> None:
        """追加一条用户消息到对话历史"""
        self.messages.append({
            "role": "user",
            "content": content,
        })

    def add_assistant_message(self, content: str) -> None:
        """追加一条助手消息到对话历史"""
        self.messages.append({
            "role": "assistant",
            "content": content,
        })

    def add_tool_use_message(self, content: list[dict]) -> None:
        """追加 assistant 的 tool_use 消息（Anthropic 格式）"""
        self.messages.append({
            "role": "assistant",
            "content": content,
        })

    def add_tool_results(self, results: list[dict]) -> None:
        """追加所有 tool 执行结果（合并为一个 user 消息）。

        DeepSeek API 要求：assistant tool_use 之后的第一个 user 消息
        必须包含所有对应的 tool_result block，不能拆成多条消息。
        """
        self.messages.append({
            "role": "user",
            "content": [
                {
                    "type": "tool_result",
                    "tool_use_id": r["id"],
                    "content": r["result"],
                }
                for r in results
            ],
        })

    def next_step(self) -> int:
        """步数 +1，返回新步数"""
        self.step += 1
        return self.step

    def to_summary(self) -> str:
        """给 Tracer 看的状态摘要"""
        return (
            f"session={self.session_id}, module={self.module}, "
            f"step={self.step}, msgs={len(self.messages)}"
        )
