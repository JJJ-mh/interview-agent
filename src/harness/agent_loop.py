"""
AgentLoop — 整个系统的心脏。

ReAct 循环：接收用户消息 → 调 LLM → 执行工具 → 回到 LLM → 返回回复。

LangFuse 可观测性：
  - @observe 装饰器自动管理 trace/span 生命周期
  - _call_llm()   → as_type="generation" → token、model 自动记录
  - _execute_tool() → 工具调用自动成为 child span
  - 嵌套关系由调用栈自动创建，无需手动管理
"""

import json
import uuid
from typing import Optional, Generator

import anthropic
from langfuse import observe, get_client

from src.config import ANTHROPIC_API_KEY, ANTHROPIC_BASE_URL, DEFAULT_MODEL, MAX_ANSWER_LENGTH
from src.data.models import UserProfile
from src.harness.state import AgentState
from src.harness.memory import MemoryManager
from src.harness.skill_loader import SkillLoader
from src.harness.langfuse_tracer import create_tracer
from src.harness.tool_def import ToolDef
from src.harness.guard import InterviewGuard, GuardError


class ToolRegistry:
    """工具注册表 — 管理所有可用工具的注册、查找和执行。

    跟 MCP Server 共享同一套工具定义，确保一致性。
    """

    def __init__(self):
        self._tools: dict[str, ToolDef] = {}

    def register(self, tool: ToolDef) -> None:
        self._tools[tool.name] = tool

    def register_many(self, tools: list[ToolDef]) -> None:
        for t in tools:
            self.register(t)

    def get(self, name: str) -> Optional[ToolDef]:
        return self._tools.get(name)

    def list_all(self) -> list[ToolDef]:
        return list(self._tools.values())

    def get_by_names(self, names: list[str]) -> list[ToolDef]:
        return [self._tools[n] for n in names if n in self._tools]

    def to_anthropic_format(self, tool_names: Optional[list[str]] = None) -> list[dict]:
        if tool_names:
            tools = self.get_by_names(tool_names)
        else:
            tools = self.list_all()
        return [t.to_anthropic_format() for t in tools]

    def execute(self, name: str, args: dict) -> str:
        tool = self.get(name)
        if not tool:
            available = ", ".join(self._tools.keys())
            raise ValueError(f"工具 '{name}' 不存在。可用工具: {available}")

        try:
            result = tool.execute(**args)
            if isinstance(result, str):
                return result
            return json.dumps(result, ensure_ascii=False, default=str)
        except Exception as e:
            return json.dumps({"error": str(e), "tool": name}, ensure_ascii=False)


class AgentLoop:
    """Agent 主循环 — 组装所有组件，提供统一的 run() 接口。

    LangFuse trace 层级（由 @observe 自动管理）：
      agent_turn                     ← trace
      ├── _call_llm                  ← generation (model, tokens 自动记录)
      │   └── anthropic API call
      ├── _execute_tool              ← span (工具名、args、result 自动记录)
      │   └── tool.execute(**args)
      ├── _call_llm                  ← 第二次 LLM 调用
      └── respond
    """

    MAX_LOOP_ITERATIONS = 10

    def __init__(self):
        self.state: Optional[AgentState] = None
        self.memory = MemoryManager()
        self.skills = SkillLoader()
        self.tracer = None  # create_tracer() 在 setup() 里赋值
        self.tools = ToolRegistry()
        self.guard: Optional[InterviewGuard] = None  # 仅 interview 模块启用

        self.client = anthropic.Anthropic(
            api_key=ANTHROPIC_API_KEY,
            base_url=ANTHROPIC_BASE_URL,
        )

    def setup(
        self,
        module: str,
        user_id: Optional[int] = None,
        session_id: Optional[str] = None,
    ) -> None:
        self.state = AgentState(
            session_id=session_id or str(uuid.uuid4())[:8],
            user_id=user_id,
            module=module,
        )
        self.skills.load(module)
        self.tracer = create_tracer(session_id=self.state.session_id)
        self.guard = InterviewGuard() if module == "interview" else None

        self.memory = MemoryManager(user_id=user_id)
        if user_id:
            profile = self.memory.load_user_profile()
            if profile:
                self.state.context["user_profile"] = {
                    "name": profile.name,
                    "skills": profile.skills,
                    "experience": profile.years_of_experience,
                    "target_position": profile.target_position,
                    "target_industry": profile.target_industry,
                    "resume_text": profile.resume_text,
                }

    # ── 顶层入口 ──

    @observe(name="agent_turn")
    def run(self, user_message: str) -> str:
        """执行一次 Agent 交互。

        LangFuse: 每次调用 = 一个 trace（由 @observe 自动创建）。
        _call_llm() 和 _execute_tool() 的调用自动成为 child span。
        """
        if not self.state:
            raise RuntimeError("请先调用 setup() 初始化会话")

        self.state.add_user_message(user_message)
        if self.guard:
            self.guard.on_user_message()

        # 上下文压缩：超 50K tokens 时自动压缩早期对话
        self._compact_context()

        iteration = 0
        while iteration < self.MAX_LOOP_ITERATIONS:
            iteration += 1
            step = self.state.next_step()

            # ── LLM 调用 (@observe 自动记录为 generation) ──
            response = self._call_llm()

            stop_reason = response.stop_reason
            content = response.content

            if stop_reason == "end_turn":
                text = self._extract_text(content)
                self.state.add_assistant_message(text)
                self.tracer.respond(step, self.state.module, text)
                return text

            elif stop_reason == "tool_use":
                tool_results = self._handle_tool_use(content, step)
                self.state.add_tool_use_message(
                    [b.model_dump() if hasattr(b, "model_dump") else dict(b) for b in content]
                )
                self.state.add_tool_results(tool_results)

            elif stop_reason == "max_tokens":
                text = self._extract_text(content) + "\n\n[回复被截断]"
                self.state.add_assistant_message(text)
                self.tracer.error(step, self.state.module, "max_tokens exceeded")
                return text

            else:
                text = self._extract_text(content)
                self.state.add_assistant_message(text)
                self.tracer.error(step, self.state.module, f"unexpected: {stop_reason}")
                return text

        fallback = "抱歉，处理你的请求时遇到了一些问题，请换个方式再试一次。"
        self.state.add_assistant_message(fallback)
        return fallback

    # ── LLM 调用 (LangFuse generation 自动捕获 token/model) ──

    @observe(as_type="generation")
    def _call_llm(self):
        """调 LLM — LangFuse 自动记录 model、input/output、token 用量。

        as_type="generation" 告诉 LangFuse 这是 LLM 调用，UI 会显示专用 panel。
        DeepSeek 返回的 usage 需要手动上报给 LangFuse。
        """
        skill = self.skills.current
        tool_names = skill.tool_names if skill else None
        anthropic_tools = self.tools.to_anthropic_format(tool_names)

        response = self.client.messages.create(
            model=DEFAULT_MODEL,
            max_tokens=MAX_ANSWER_LENGTH,
            system=skill.system_prompt if skill else "",
            messages=self.state.messages,
            tools=anthropic_tools if anthropic_tools else None,
        )

        # 手动上报 token 用量给 LangFuse（DeepSeek 的 usage 格式需要显式传递）
        try:
            from langfuse import get_client
            lf = get_client()
            if hasattr(response, "usage") and response.usage:
                lf.update_current_generation(
                    usage={
                        "input": response.usage.input_tokens or 0,
                        "output": response.usage.output_tokens or 0,
                    },
                    model=response.model,
                )
        except Exception:
            pass

        return response

    # ── 工具执行 (LangFuse 自动记录为 tool span) ──

    @observe()
    def _execute_one_tool(self, tool_name: str, tool_input: dict) -> str:
        """执行单个工具 — LangFuse 自动记录工具名和 I/O。"""
        try:
            return self.tools.execute(tool_name, tool_input)
        except Exception as e:
            return json.dumps({"error": str(e), "tool": tool_name}, ensure_ascii=False)

    # ── 流式运行 ──

    def run_stream(self, user_message: str) -> Generator[str, None, None]:
        if not self.state:
            raise RuntimeError("请先调用 setup() 初始化会话")

        self.state.add_user_message(user_message)

        iteration = 0
        while iteration < self.MAX_LOOP_ITERATIONS:
            iteration += 1
            step = self.state.next_step()

            skill = self.skills.current
            tool_names = skill.tool_names if skill else None
            anthropic_tools = self.tools.to_anthropic_format(tool_names)

            with self.client.messages.stream(
                model=DEFAULT_MODEL,
                max_tokens=MAX_ANSWER_LENGTH,
                system=skill.system_prompt if skill else "",
                messages=self.state.messages,
                tools=anthropic_tools if anthropic_tools else None,
            ) as stream:
                text_buffer = ""
                tool_blocks = []

                for event in stream:
                    if event.type == "content_block_delta":
                        if event.delta.type == "text_delta":
                            text_buffer += event.delta.text
                            yield event.delta.text
                    elif event.type == "content_block_start":
                        if event.content_block.type == "tool_use":
                            tool_blocks.append({
                                "id": event.content_block.id,
                                "name": event.content_block.name,
                                "input": {},
                            })
                    elif event.type == "content_block_delta":
                        if event.delta.type == "input_json_delta":
                            if tool_blocks:
                                tool_blocks[-1]["_json"] = \
                                    tool_blocks[-1].get("_json", "") + event.delta.partial_json

                final_msg = stream.get_final_message()
                stop_reason = final_msg.stop_reason
                content = final_msg.content

            if stop_reason == "end_turn":
                self.state.add_assistant_message(text_buffer)
                self.tracer.respond(step, self.state.module, text_buffer)
                return

            elif stop_reason == "tool_use":
                tool_results = self._handle_tool_use(content, step)
                self.state.add_tool_use_message(
                    [b.model_dump() if hasattr(b, "model_dump") else dict(b) for b in content]
                )
                self.state.add_tool_results(tool_results)
                yield "\n\n"

            else:
                self.state.add_assistant_message(text_buffer)
                return

    # ── 上下文管理 ──

    def _compact_context(self, keep_recent: int = 10, max_tokens: int = 50000) -> None:
        """混合策略：token 超限时保留最近 N 轮，早期对话压缩为摘要。

        面试场景的最佳设计：
          - 最近 5 轮 (10 messages) 保留完整（当前题需要完整上下文）
          - 之前的对话 → LLM 压缩为摘要（保留"用户方向/薄弱点/已回答过的话题"）
          - 不影响 Guard 步数、tracer 记录
        """
        messages = self.state.messages
        total = self.memory.estimate_tokens(messages)
        if total <= max_tokens:
            return

        recent = messages[-keep_recent:]
        old = messages[:-keep_recent]
        if len(old) < 4:
            return  # 太短不值得压缩

        summary = self._summarize_history(old)
        self.state.messages = [{
            "role": "user",
            "content": f"[对话历史摘要] {summary}",
        }] + recent

    def _summarize_history(self, messages: list[dict]) -> str:
        """把历史对话压缩为一段摘要文本。

        不走 _call_llm（避免 @observe 嵌套 + token 死循环），
        直接用 client 调一次轻量 LLM。
        """
        # 构建纯文本
        lines = []
        for m in messages:
            role = m.get("role", "")
            content = m.get("content", "")
            if isinstance(content, list):
                # tool_use/tool_result block → 跳过细节
                continue
            if isinstance(content, str) and len(content) > 10:
                lines.append(f"{role}: {content[:150]}")
        text = "\n".join(lines)

        if not text.strip():
            return "无重要历史"

        try:
            resp = self.client.messages.create(
                model=DEFAULT_MODEL,
                max_tokens=150,
                messages=[{"role": "user", "content": (
                    "将以下面试对话压缩为一句话摘要，"
                    "保留：用户方向、薄弱知识点、已出过的话题。"
                    f"\n\n{text[:3000]}"
                )}],
            )
            return self._extract_text(resp.content)
        except Exception:
            # LLM 不可用时用简单截断兜底
            key_words = ["Python", "LLM", "Agent", "系统设计", "算法", "面试"]
            hits = [w for w in key_words if w.lower() in text.lower()]
            return f"用户讨论过: {', '.join(hits[:5])}" if hits else "面试历史"

    # ── 工具注册 & 生命周期 ──

    def _record_weaknesses(self, result: str) -> None:
        """从 generate_report 结果中提取弱项，写入用户画像"""
        if not self.memory.user_id:
            return
        try:
            data = json.loads(result)
            weaknesses = data.get("weak_topics", []) + data.get("weaknesses", [])
            for w in weaknesses:
                if isinstance(w, str) and len(w) > 1:
                    self.memory.update_interview_history(w)
        except (json.JSONDecodeError, TypeError):
            pass

    def _save_resume(self, resume_text: str) -> None:
        """将简历文本保存到用户画像，跨模块共享"""
        if not self.memory.user_id or len(resume_text) < 30:
            return
        profile = self.memory.load_user_profile() or UserProfile()
        profile.resume_text = resume_text
        self.memory.save_user_profile(profile)

    def register_tool(self, tool: ToolDef) -> None:
        self.tools.register(tool)

    def register_tools(self, tools: list[ToolDef]) -> None:
        self.tools.register_many(tools)

    def reset(self) -> None:
        if self.state:
            user_id = self.state.user_id
            module = self.state.module
            self.setup(module=module, user_id=user_id)

    # ── 内部 ──

    def _extract_text(self, content) -> str:
        if isinstance(content, str):
            return content
        texts = []
        for block in content:
            block_dict = block.model_dump() if hasattr(block, "model_dump") else dict(block)
            if block_dict.get("type") == "text":
                texts.append(block_dict.get("text", ""))
        return "".join(texts)

    def _handle_tool_use(self, content, step: int) -> list[dict]:
        """处理工具调用 — 多工具时并行执行。

        LLM 一次请求多个工具（如 analyze_resume + extract_skills），
        这些工具相互独立 → 并行执行，不等上一个完成。
        """
        from concurrent.futures import ThreadPoolExecutor, as_completed

        # 1. 收集所有工具调用，先做 guard 校验
        tasks = []
        for block in content:
            block_dict = block.model_dump() if hasattr(block, "model_dump") else dict(block)
            if block_dict.get("type") != "tool_use":
                continue

            tool_name = block_dict.get("name", "")
            tool_id = block_dict.get("id", "")
            tool_input = block_dict.get("input", {})

            self.tracer.tool_call(step, self.state.module, tool_name, tool_input)

            # Guard 校验
            blocked_result = None
            if self.guard:
                ok, err = self.guard.can_call(tool_name)
                if not ok:
                    blocked_result = err.to_llm_message()

            tasks.append({
                "id": tool_id,
                "name": tool_name,
                "input": tool_input,
                "blocked": blocked_result,
            })

        # 2. 并行执行未被 guard 拦截的工具
        futures = {}
        with ThreadPoolExecutor(max_workers=len(tasks)) as executor:
            for t in tasks:
                if t["blocked"] is not None:
                    continue  # 被 guard 拦截，不执行
                future = executor.submit(self._execute_one_tool, t["name"], t["input"])
                futures[future] = t

            # 等待所有工具完成
            for future in as_completed(futures):
                t = futures[future]
                t["result"] = future.result()
                if self.guard:
                    self.guard.on_tool_called(t["name"])

        # 3. 汇总结果
        results = []
        for t in tasks:
            result = t.get("blocked") or t.get("result", "")
            self.tracer.tool_result(step, self.state.module, t["name"], result)
            results.append({"id": t["id"], "name": t["name"], "result": result})
            # 面试报告 → 自动记录弱项
            if t["name"] == "generate_report" and t.get("result"):
                self._record_weaknesses(t["result"])
            # 简历分析 → 自动保存简历到用户画像
            if t["name"] == "analyze_resume" and t.get("input"):
                self._save_resume(t["input"].get("resume_text", ""))

        return results
