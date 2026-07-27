# Troubleshooting

## 1. Gradio 6.0：Chatbot API 变化

**现象：** 发送消息报错 `Data incompatible with messages format.`

**原因：** Gradio 6 废弃了 tuples 格式 `[(user, bot), ...]`，改为 messages 格式 `[{"role": "user", "content": "..."}, ...]`，`type` 参数被移除。

**修复：** history 全链路改为 dict 格式。

## 2. 手写 SQL 与 dataclass 不一致

**现象：** 种子题入库 `You did not supply a value for binding parameter :source`。

**原因：** `insert_question()` 用 SQL 命名参数绑定，要求 dict 包含全部字段，但调用方漏了 `source`。dataclass 定义和 SQL schema 之间没有编译期检查。

**修复：** `q.setdefault("source", "manual")`。更根本的解法是让 `insert_question` 接受 `Question` dataclass 而非裸 dict，由函数内部做 dict 转换，避免调用方漏字段。

## 3. Agent 对"不知道"处理呆板

**现象：** 面试中用户说"我不知道"，Agent 直接跳到下一题，没有讲解、没有追问、没有教学。

**原因：** System prompt 只定义了"出题 → 评分 → 下一题"的机械流程，没有告诉 LLM 如何处理用户表示不会的场景。LLM 按照默认规则评分（低分）然后自然换题，但从用户体验看非常冷漠。

**修复：** 在 interviewer 的 system prompt 中增加「关键处理规则」章节，明确三种场景：
- 用户说不知道 → 共情 + 简短讲解 + 询问是否重试
- 回答不完整 → 指出缺口 + 给补充机会
- 回答正确 → 评分 + 肯定

**教训：** Agent 的行为由 system prompt 决定。边界场景（用户不会、用户偏题、用户想跳题）必须显式写进 prompt，否则 LLM 的默认行为往往不符合产品预期。Prompt 设计就是 Agent 的行为设计。

## 4. 追问后跳过评分直接出下一题

**现象：** Agent 追问了一个问题，用户简答后，Agent 不评分、不给反馈，直接跳到下一道完全不相关的题。

**原因：** Prompt 定义了"追问"的行为，但没有定义"追问被回答后该怎么办"的流程。LLM 看到用户简短回答追问，不知道是应该先评分、还是先点评、还是直接跳过，选了最省事的——跳过。

**修复：**
1. 给 prompt 加了面试流程图，明确"一道题 → 下一题之间必须经过 evaluate_answer"
2. 把追问定义为"同一道题的延伸"，追问回答也必须评分，不能跳过
3. 开篇加了一句硬约束：**永远不要在没评分的情况下跳到新题**

**教训：** Agent 的 prompt 就是在设计一个状态机。每个状态之间的转换条件必须显式定义。"追问后怎么办"和"不知道怎么办"一样，都是状态机的边，不写就不会。

## 5. DeepSeek API：多 tool_result 必须合并为一条消息

**现象：** 简历分析时 Agent 同时调用 `analyze_resume` + `extract_skills`，API 返回 400 错误：`tool_use ids were found without tool_result blocks immediately after`。

**原因：** 当 LLM 同时调用多个工具时，Anthropic API 要求 assistant tool_use 后的第一条 user 消息包含所有对应的 tool_result block。DeepSeek 对此校验更严格，不接受拆成多条消息。

**修复：** `AgentState.add_tool_result_message` 改为 `add_tool_results`，一次性写入所有 tool_result block。

## 6. LangFuse 不显示 Token 消耗（DeepSeek 适配）

**现象：** LangFuse 面板有 Trace/Generation 记录，延迟百分位正常，但 Token 消耗和成本始终为 0/$0.00。

**原因：** DeepSeek 返回的 `response.usage` 数据存在且正确（`input_tokens`/`output_tokens`），但 LangFuse 的 Anthropic SDK 集成只对 Anthropic 官方 API 做了自动解析，对 DeepSeek 这种兼容端点无效。

**修复：** 在所有 LLM 调用点，手动调用 `get_client().update_current_generation(usage={"input": ..., "output": ...}, model=...)` 显式上报。改动涉及 `agent_loop.py` 的 `_call_llm()` 和 `tools.py` 的 `_call_llm_json()`。

**教训：** 可观测平台（LangFuse）对非官方 API 端点的自动解析不可靠。接入兼容端点时，Token/成本数据应走手动上报通道，不能依赖框架的自动解析。**update_current_generation() 必须在 @observe(as_type="generation") 上下文内调用，否则会阻塞。**

