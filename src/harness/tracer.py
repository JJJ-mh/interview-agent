"""
Tracer — 记录 Agent 每一步决策，可观测性的核心。

只负责"记录"，不参与 Agent 决策。出问题时翻 traces 表就能还原现场。
"""

import json
from datetime import datetime

from src.data.database import insert_trace


class Tracer:
    """决策追踪器 — 每次 Agent 做决定时记录一笔。

    用法：
        tracer = Tracer(session_id="sess_001")
        tracer.think("用户问Python面试，需要找题")
        tracer.tool_call("get_question", {"topic": "Python"})
        tracer.tool_result("get_question", {"result": "题目内容..."})
        tracer.respond("第一题：请解释GIL...")
    """

    def __init__(self, session_id: str):
        self.session_id = session_id

    def _record(self, step: int, event_type: str, module: str, detail: dict) -> None:
        """写一条 trace 到 SQLite。失败不抛异常，追踪不应影响主流程。"""
        try:
            insert_trace(
                session_id=self.session_id,
                step=step,
                event_type=event_type,
                module=module,
                detail=detail,
            )
        except Exception as e:
            # trace 写入失败不该中断 Agent 运行
            print(f"[Tracer] 写入失败 (step={step}, type={event_type}): {e}")

    def think(self, step: int, module: str, thought: str) -> None:
        """LLM 的思考内容"""
        self._record(step, "think", module, {"thought": thought[:2000]})

    def tool_call(self, step: int, module: str, tool_name: str, args: dict) -> None:
        """Agent 决定调用工具"""
        self._record(step, "tool_call", module, {
            "tool": tool_name,
            "args": json.dumps(args, ensure_ascii=False),
        })

    def tool_result(self, step: int, module: str, tool_name: str, result: str) -> None:
        """工具执行结果"""
        self._record(step, "tool_result", module, {
            "tool": tool_name,
            "result": result[:3000],  # 截断长结果
        })

    def respond(self, step: int, module: str, text: str) -> None:
        """Agent 返回给用户的文字"""
        self._record(step, "respond", module, {
            "text": text[:2000],
        })

    def error(self, step: int, module: str, error_msg: str) -> None:
        """错误记录"""
        self._record(step, "error", module, {"error": error_msg})
