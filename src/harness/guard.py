"""
Interview Guard — 面试状态机 + 代码级约束。

核心理念：
  状态机存在代码里（不是 prompt 里）。LLM 自由决策，但代码在工具执行前校验。
  非法操作被拦截 + 错误信息喂回 LLM → LLM 看到错误后自纠正。

这是 Agent 开发中"结构化输出 + 安全护栏"的标准模式。
"""

import json
from enum import Enum
from typing import Optional


class State(Enum):
    """面试状态机"""
    IDLE = "idle"                     # 面试未开始
    QUESTION_ASKED = "question_asked" # 已出题，等待用户回答
    ANSWER_RECEIVED = "answer_received" # 用户已回答（追问回答也算），等待评分
    FEEDBACK = "feedback"             # 已评分+反馈，等待决定下一步
    FOLLOW_UP_ASKED = "follow_up"     # 已追问，等待用户回答
    COMPLETED = "completed"           # 面试结束


# 合法的状态转换
TRANSITIONS: dict[State, set[State]] = {
    State.IDLE:            {State.QUESTION_ASKED},
    State.QUESTION_ASKED:  {State.ANSWER_RECEIVED},
    State.ANSWER_RECEIVED: {State.FEEDBACK},             # 必须评分 → 反馈
    State.FEEDBACK:        {State.QUESTION_ASKED,         # 出下一题
                            State.FOLLOW_UP_ASKED,        # 追问
                            State.COMPLETED},             # 结束面试
    State.FOLLOW_UP_ASKED: {State.ANSWER_RECEIVED},      # 追问回答 → 必须评分
    State.COMPLETED:       set(),
}


class GuardError(Exception):
    """状态机违规 — 被拦截的操作"""
    def __init__(self, current: State, tool: str, allowed: str):
        self.current = current
        self.tool = tool
        self.allowed = allowed
        super().__init__(str(self))

    def __str__(self):
        return (
            f"[Guard] 当前状态 {self.current.value} 不允许执行 {self.tool}。"
            f"合法操作: {self.allowed}。"
        )

    def to_llm_message(self) -> str:
        """转为 LLM 能理解的错误提示，喂回对话让 LLM 自纠正"""
        return json.dumps({
            "error": "state_violation",
            "current_state": self.current.value,
            "blocked_action": self.tool,
            "allowed_actions": self.allowed,
            "hint": (
                f"你当前处于 '{self.current.value}' 状态，不允许执行 '{self.tool}'。"
                f"你可以做的是: {self.allowed}。"
                f"请根据当前状态调整你的下一步决策。"
            ),
        }, ensure_ascii=False)


class InterviewGuard:
    """面试状态机 — 在工具调用前校验，拦截违规操作。

    用法：
        guard = InterviewGuard()
        guard.transition(State.QUESTION_ASKED)  # 开始出题

        # 在 agent_loop 的 _handle_tool_use 中：
        ok, err = guard.can_call("get_question")
        if not ok:
            return err.to_llm_message()  # 喂回 LLM

        guard.on_tool_called("get_question")
        # ... 执行工具 ...
    """

    def __init__(self):
        self.state: State = State.IDLE
        self.history: list[dict] = []  # [{state, action, timestamp}]
        self.question_count: int = 0
        self.follow_up_count: int = 0  # 当前题的追问次数
        self.max_follow_ups: int = 2
        self._last_evaluated: bool = False  # 当前回答是否已评分

    # ── 状态转换 ──

    def transition(self, to: State) -> None:
        """执行状态转换。不合法会抛 GuardError。"""
        allowed = TRANSITIONS.get(self.state, set())
        if to not in allowed:
            allowed_names = ", ".join(s.value for s in allowed)
            raise GuardError(self.state, f"transition to {to.value}", allowed_names)
        self.state = to
        self.history.append({"state": to.value, "timestamp": ""})

    # ── 工具调用前校验 ──

    def can_call(self, tool_name: str) -> tuple[bool, Optional[GuardError]]:
        """检查当前状态下是否可以调用这个工具。

        Returns:
            (True, None) — 允许
            (False, GuardError) — 不允许，err.to_llm_message() 喂回 LLM
        """
        # get_question — 出新题
        if tool_name == "get_question":
            # 只能在 IDLE、FEEDBACK 状态出新题
            if self.state not in (State.IDLE, State.FEEDBACK):
                # 最关键的拦截：没评分就想出新题
                if self.state == State.ANSWER_RECEIVED:
                    hint = "用户已回答但还没评分。必须先调 evaluate_answer，再决定下一步。"
                elif self.state == State.QUESTION_ASKED:
                    hint = "用户还没回答，不能出新题。等待用户回答。"
                elif self.state == State.FOLLOW_UP_ASKED:
                    hint = "追问还没被回答，等待用户回答追问。"
                else:
                    hint = f"当前状态 '{self.state.value}' 不允许出新题。"
                return False, GuardError(
                    self.state, "get_question",
                    f"先完成当前步骤。{hint}"
                )

        # evaluate_answer — 评分
        if tool_name == "evaluate_answer":
            # 只能在有回答待评时调用
            if self.state not in (State.ANSWER_RECEIVED,):
                return False, GuardError(
                    self.state, "evaluate_answer",
                    "当前没有待评分的回答。先等用户回答。"
                )

        # generate_report — 总结
        if tool_name == "generate_report":
            if self.state not in (State.FEEDBACK,):
                return False, GuardError(
                    self.state, "generate_report",
                    "先完成当前题的评分再生成报告。"
                )

        return True, None

    # ── 工具调用后更新状态 ──

    def on_tool_called(self, tool_name: str) -> None:
        """工具被成功调用后，更新状态机。"""
        if tool_name == "get_question":
            self.transition(State.QUESTION_ASKED)
            self.question_count += 1
            self.follow_up_count = 0
            self._last_evaluated = False

        elif tool_name == "evaluate_answer":
            self.transition(State.FEEDBACK)
            self._last_evaluated = True

        elif tool_name == "generate_report":
            self.transition(State.COMPLETED)

    def on_user_message(self) -> None:
        """用户发了一条消息"""
        if self.state == State.QUESTION_ASKED:
            self.transition(State.ANSWER_RECEIVED)
        elif self.state == State.FOLLOW_UP_ASKED:
            self.transition(State.ANSWER_RECEIVED)
            self.follow_up_count += 1

    def on_follow_up_decision(self) -> None:
        """LLM 决定追问（从 FEEDBACK → FOLLOW_UP_ASKED）"""
        if self.state == State.FEEDBACK:
            if self.follow_up_count >= self.max_follow_ups:
                raise GuardError(
                    self.state, "follow_up",
                    f"当前题已追问 {self.follow_up_count} 次（最多 {self.max_follow_ups}），请出新题或结束面试"
                )
            self.transition(State.FOLLOW_UP_ASKED)

    def get_context(self) -> dict:
        """返回当前状态摘要，可注入 system prompt"""
        return {
            "state": self.state.value,
            "question_count": self.question_count,
            "follow_up_count": self.follow_up_count,
            "last_evaluated": self._last_evaluated,
        }
