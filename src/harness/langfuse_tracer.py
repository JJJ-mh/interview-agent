"""
LangfuseTracer — 用 LangFuse 替换本地 SQLite Tracer。

接口跟 Tracer 完全一致，外部（agent_loop）不需要改调用方式。
内部用 LangFuse 的 @observe 装饰器自动管理 trace 生命周期。

启用条件：.env 中设置 LANGFUSE_PUBLIC_KEY 和 LANGFUSE_SECRET_KEY。
未设置时自动降级为本地 SQLite Tracer。
"""

import os
from typing import Optional

from langfuse import observe, get_client
from langfuse import Langfuse as LangfuseClient

from src.harness.tracer import Tracer


# ── 是否启用 LangFuse ──

def _langfuse_configured() -> bool:
    return bool(
        os.getenv("LANGFUSE_PUBLIC_KEY") and os.getenv("LANGFUSE_SECRET_KEY")
    )


def _get_langfuse() -> Optional[LangfuseClient]:
    """延迟初始化 LangFuse 客户端（仅在配置了 key 时）"""
    if not _langfuse_configured():
        return None
    # LANGFUSE_HOST 和 LANGFUSE_BASE_URL 都支持
    host = os.getenv("LANGFUSE_HOST") or os.getenv("LANGFUSE_BASE_URL") or "https://cloud.langfuse.com"
    client = LangfuseClient(
        public_key=os.getenv("LANGFUSE_PUBLIC_KEY"),
        secret_key=os.getenv("LANGFUSE_SECRET_KEY"),
        host=host,
    )
    return client


# ── LangFuse 版本的 Tracer ──

class LangfuseTracer:
    """Tracer 的 LangFuse 实现。

    用法（完全兼容原 Tracer）：
        tracer = LangfuseTracer(session_id="abc")
        tracer.tool_call(step=1, module="interview", tool_name="get_question", args={...})
        tracer.tool_result(step=1, module="interview", tool_name="get_question", result="...")
        tracer.respond(step=1, module="interview", text="第一题...")

    区别：数据发送到 LangFuse 云平台，而非 SQLite。
    """

    def __init__(self, session_id: str):
        self.session_id = session_id
        self._client = _get_langfuse()
        self._trace_id: Optional[str] = None
        self._current_step: dict = {}  # step -> {tool_name, start_time, ...}

    @property
    def enabled(self) -> bool:
        return self._client is not None

    def _create_event(self, name: str, step: int, module: str,
                      input_data: dict = None, output_data: dict = None) -> None:
        """创建一条 LangFuse event"""
        if not self._client:
            return
        try:
            self._client.create_event(
                trace_context={"trace_id": self._trace_id} if self._trace_id else {},
                name=name,
                input=input_data,
                output=output_data,
                metadata={"step": step, "module": module, "session_id": self.session_id},
            )
        except Exception:
            pass  # LangFuse 挂了不影晌主流程

    def set_trace_id(self, trace_id: str) -> None:
        self._trace_id = trace_id

    def think(self, step: int, module: str, thought: str) -> None:
        self._create_event(
            "think", step, module,
            input_data={"thought": thought[:500]},
        )

    def tool_call(self, step: int, module: str, tool_name: str, args: dict) -> None:
        self._current_step[step] = tool_name
        self._create_event(
            f"tool_call", step, module,
            input_data={"tool": tool_name, "args": args},
        )

    def tool_result(self, step: int, module: str, tool_name: str, result: str) -> None:
        self._create_event(
            f"tool_result", step, module,
            input_data={"tool": tool_name},
            output_data={"result": result[:500]},
        )

    def respond(self, step: int, module: str, text: str) -> None:
        self._create_event(
            "respond", step, module,
            output_data={"text": text[:500]},
        )

    def error(self, step: int, module: str, error_msg: str) -> None:
        self._create_event(
            "error", step, module,
            output_data={"error": error_msg},
            input_data={"level": "ERROR"},
        )

    def flush(self):
        """确保所有数据发送完毕"""
        if self._client:
            self._client.flush()


# ── 工厂函数 ──

def create_tracer(session_id: str) -> Tracer | LangfuseTracer:
    """创建 tracer 实例 — 自动选择 LangFuse 或本地 SQLite。

    Returns:
        LangfuseTracer — 如果配置了 LangFuse key
        Tracer          — 否则（本地 SQLite）
    """
    if _langfuse_configured():
        return LangfuseTracer(session_id=session_id)
    return Tracer(session_id=session_id)
