# Agent 开发知识笔记

> 边做项目边学，每完成一个阶段补充一章。

---

## 第一课：Agent 的骨架 — 六大组件

我们写的 Harness 不是凭空设计的，它反映了一个 Agent 的最小必要结构：

```
Agent = Loop + Tools + Prompt + State + Memory + Trace
```

### 1. Agent Loop（决策循环）

Agent 和普通程序最大的区别：**不是一次性输入→输出，而是"想→做→看→再想"的循环。**

```
while 用户的问题还没完全解决:
    ① Think: 调 LLM，它决定"现在该干什么"
    ② Act:  如果是回复文字 → 发给用户，等待
             如果是调工具    → 执行工具，把结果喂回 ①
```

这就是 **ReAct 模式**（Reasoning + Acting），是所有 Agent 的基础。LangChain 的 AgentExecutor、OpenAI 的 Assistant API、Claude 的 tool_use——底层全是这个循环。

**我们项目里：** [agent_loop.py](src/harness/agent_loop.py) 的 `AgentLoop.run()` 就是这个循环。

### 2. Tools（工具）

Agent 没有工具 = 只会聊天的 chatbot。工具给了 Agent 改变世界的能力。

一个工具包含三要素：
- **描述**（给 LLM 看，影响它会不会选这个工具）
- **参数 schema**（JSON Schema 格式，LLM 按这个填参数）
- **执行函数**（实际的 Python 代码）

**我们项目里：** [tool_def.py](src/harness/tool_def.py) 定义工具形状，[tools.py](src/mcp_server/tools.py) 实现具体逻辑。

### 3. System Prompt（行为设计）⚠️ 重点

**System prompt 就是 Agent 的"性格"和"行为准则"。它不是可选的说明书，而是 Agent 行为的源代码。**

刚才修的问题就是典型案例：prompt 里没写"用户说不知道时该怎么办"，Agent 就按默认逻辑（打分→跳过）处理了，结果像个冷血机器。

**Effective System Prompt 应该包含：**
1. **角色定义** — 你是谁（"你是一个严格但公正的面试官"）
2. **能力边界** — 你能做什么
3. **工作流程** — 按什么步骤干活
4. **边界场景规则** ⚠️ — 用户说不知道、回答偏题、想跳过、不满意评分……这些必须显式写进去
5. **输出规范** — 语言、格式、风格

**核心理念：写 prompt 就是设计行为。你以为 LLM 会"自然"做对的事——不会，你得告诉它。**

**我们项目里：** [skill_loader.py](src/harness/skill_loader.py) 里三个 Skill 的 prompt。

### 4. State（状态管理）

State 回答"现在在哪，进行到哪了"。

没有 state 的 Agent = 金鱼记忆，每轮对话都是从头开始。State 存什么直接影响 Agent 能做多复杂的任务。

**我们项目里：** [state.py](src/harness/state.py) 的 `AgentState`，存了 module、messages、context、step。

### 5. Memory（记忆）

记忆分两层：
- **短期记忆** = 当前对话历史（存在 messages 里，每次调 LLM 都带过去）
- **长期记忆** = 跨会话的信息（存在 SQLite，下次打开还记得你）

记忆管理的核心矛盾：**context window 有限，不能把所有历史都塞进去。** 需要做截断、摘要、检索。

**我们项目里：** [memory.py](src/harness/memory.py) 的 `MemoryManager`。

### 6. Trace（可观测性）

没有 trace 的 Agent = 黑盒。出问题时你只知道"输出不对"，不知道怎么错的。

好的 trace 记录每一轮循环的：LLM 想了什么 → 调了什么工具 → 工具返回了什么 → 最终回复了什么。

**我们项目里：** [tracer.py](src/harness/tracer.py) 的 `Tracer`，每步写入 traces 表。

---

## 一个请求的生命周期

把上面六个组件串起来，就是一次 Agent 调用的完整过程：

```
用户: "开始 Python 面试"
  ↓
① AgentLoop 收到消息
② State 记录用户消息、步数+1
③ SkillLoader 加载 interviewer prompt
④ MemoryManager 加载用户画像（如果有）
  ↓
⑤ [Loop 开始]
⑥ LLM Think: prompt + history + tools → 决定调 get_question
⑦ Tracer 记录: tool_call / get_question
⑧ ToolRegistry 执行 get_question → 查 SQLite → 返回题目
⑨ Tracer 记录: tool_result
⑩ State 追加 tool_use 和 tool_result 到 messages
  ↓
⑪ [Loop 继续]
⑫ LLM Think: 拿到题目了 → 组织文字发给用户
⑬ Tracer 记录: respond
⑭ 返回文字给 Gradio → 显示
```

---

## 学了什么

| 概念 | 一句话 | 在我们项目里 |
|------|--------|-------------|
| ReAct Loop | Agent 的核心决策模式 | `agent_loop.py` |
| Tool Calling | 让 Agent 能做事 | `tool_def.py` + `tools.py` |
| System Prompt | Agent 的行为源代码 | `skill_loader.py` |
| State | 当前会话状态 | `state.py` |
| Memory | 短期+长期记忆 | `memory.py` |
| Trace | 决策可观测性 | `tracer.py` |
| MCP | 工具通信协议标准 | `mcp_server/` |
| RAG | 检索增强生成 | Week 3 |
| Guard | 代码级状态机约束 | `guard.py` |
| LangFuse | 可观测平台 | `langfuse_tracer.py` |

---

## 第二课：行为漂移 — Prompt 约束为什么不够

### 问题

我们在两次修 prompt 后发现：**prompt 写得再清楚，LLM 还是可能"跳步"。** 这不是 prompt 没写好，而是 prompt 本质上只是"建议"，不是"强制"。

```
传统程序                      Agent
────────                     ─────
if state == "ANSWERED":      "请务必先评分再出下一题"
    must_evaluate()           ↑ LLM 可以不听
```

这个现象学名叫 **Behavior Drift（行为漂移）**。

### 约束的三层模型

| 层级 | 机制 | 可靠性 | 我们项目里 |
|------|------|--------|-----------|
| **L1: Prompt 约束** | 自然语言描述行为规则 | 70-80% | `skill_loader.py` 的 interviewer prompt |
| **L2: 代码级 Guard** | 状态机 + 工具调用前拦截 | 95%+ | `guard.py` 的 `InterviewGuard` |
| **L3: 语义校验器** | 事后分析轨迹，检测漂移模式 | 评测用 | 待设计（Week 3） |

**关键认知：三层不是替代关系，是叠加关系。** Prompt 让 LLM 尽量做对，Guard 拦住做错的，校验器发现拦不住的。

### Guard 是怎么工作的

```python
# guard.py 的核心逻辑
if tool_name == "get_question":
    if self.state == State.ANSWER_RECEIVED:
        # 用户刚回答完但还没评分 → 拦截！
        return False, GuardError("必须先调 evaluate_answer")

# 拦截后的错误信息会作为 tool_result 喂回 LLM
# LLM 读到 {"error": "state_violation", "hint": "必须先调 evaluate_answer"}
# → 自纠正：调 evaluate_answer
```

**不是事后检测，是事前拦截。** LLM 违规的 tool call 根本不会执行，而是收到一个错误提示，然后 LLM 自己调整行为。

### RAG vs 语义校验器

这是两个完全正交的概念，容易混淆：

| | RAG | 语义校验器 |
|---|-----|-----------|
| **做什么** | 检索知识喂给 LLM | 检查 Agent 行为是否合规 |
| **输入** | 用户查询文本 | Agent 执行轨迹 |
| **输出** | 相关文档/参考答案 | 合规率/异常标记 |
| **用在哪** | 增强回答质量 | 度量行为质量 |

**可能的组合（Week 3）：** 语义校验器需要"参考轨迹"来比较实际行为。RAG 可以从轨迹库中检索跟当前场景最匹配的理想轨迹，让校验更智能。但校验器本身不依赖 RAG。

### 学了什么（新增）

| 概念 | 一句话 | 在我们项目里 |
|------|--------|-------------|
| Behavior Drift | LLM 的实际行为偏离预期流程 | 两次修 prompt 的根因 |
| Guard | 代码级状态机，工具调用前拦截 | `guard.py` |
| 三层约束 | Prompt → Guard → 校验器，逐步加固 | L1+L2 已实现 |
| @observe | 装饰器自动管理 trace 生命周期 | `agent_loop.py` 三个 @observe |

---

## 第三课：RAG — 检索是给 LLM 用的，不是给用户看的

### RAG 的正确使用姿势

RAG = 检索 + 增强 + 生成。三个环节的职责：

```
检索（Retrieve）→ Embedding + 向量库，从知识库中找相关文档
增强（Augment） → 把检索结果注入 LLM prompt，作为上下文
生成（Generate）→ LLM 基于原始输入 + 检索上下文，生成答案
```

**关键认知：检索结果是 LLM 的内部上下文，不应直接展示给用户。** 用户要的是 LLM 消化了知识库后给出的综合答案，不是原始检索片段。

```
❌ 错误: RAG 检索 → 把原始文档片段展示给用户
✅ 正确: RAG 检索 → 注入 prompt → LLM 综合 → 输出答案（技能缺口除外——这对用户有直接价值）
```

我们在项目中也犯了这个错误——一开始在 resume_coach prompt 里要求展示 `rag_tips` 和 `ai_skill_gaps`。后来意识到 `rag_tips`（简历对比片段）是给 LLM 内化的，不是给用户看的。只有 `ai_skill_gaps`（技能缺口列表）对用户有直接价值。

### RAG 架构（我们的实现）

```
3 个 Collection:
  questions   (35条) — 面试题语义检索
  jobs        (9条)  — JD + JD语料语义匹配
  resume_know (40条) — 简历技巧 + AI技能热词

3 个接入点:
  get_question   → SQL 搜不到时 RAG 回退
  search_jobs    → 语义补充 SQL LIKE
  analyze_resume → 检索相关JD + 技能热词，增强分析
```

### 学了什么

| 概念 | 一句话 |
|------|--------|
| Embedding | 文本→向量，语义相似的文本向量距离近 |
| Vector Store | 向量存哪里（Chroma/FAISS/Milvus）|
| RAG 与 Agent 工具的关系 | RAG 在工具层被调用，增强工具的输出质量 |
| RAG 结果 ≠ 用户可见 | 检索片段是 LLM 的上下文，不是用户界面 |

---

## 第四课：可观测性 — 观测 SDK 不应阻塞业务

### 问题

我们两次因为 LangFuse SDK 导致 Agent 阻塞（6 分钟无响应）：

1. 在无 `@observe` 上下文的函数里调 `get_client().update_current_generation()`
2. 在 `tools.py` 里加 `@observe` 装饰器

**根因：** LangFuse SDK 初始化时会连接 `cloud.langfuse.com`。在受限网络环境下，TCP 连接阻塞在 C 层，Python 的 `try/except` 抓不到。

### 设计原则

> **可观测 SDK 是"辅助"组件，不应拉垮"主"业务。它挂了，Agent 应该继续工作。**

```
❌ 错误: Agent → LangFuse SDK → 网络超时 → Agent 停摆
✅ 正确: Agent → LangFuse SDK → 网络超时 → 静默跳过 → Agent 继续
```

### 我们的最终方案

| 文件 | 是否接入 LangFuse | 原因 |
|------|------------------|------|
| `agent_loop.py` | ✅ `@observe` | SDK 在 `setup()` 时已初始化完，安全 |
| `tools.py` | ❌ 不接入 | 工具函数被调用时触发 SDK 初始化路径 → 阻塞 |

**Token 追踪仅覆盖 `agent_loop._call_llm()`**——Agent 对话中 LLM 调用的 Token（占 90%+ 消耗）。工具函数的 LLM 调用（prompt 短、max_tokens 600）不上报。

### 学了什么

| 概念 | 一句话 |
|------|--------|
| 可观测隔离 | SDK 出问题不应影响主业务，观测是旁路 |
| 上下文前置条件 | 调观测 API 前确认上下文存在 |
| 网络环境适配 | 受限网络下 SDK 初始化路径可能阻塞，需逐个文件验证 |

Phase 2: 工具实现 (三个模块全部跑通)
  ├─ 简历优化：LLM 分析 → 技能提取 → 优化建议
  ├─ 岗位推荐：关键词匹配 + LLM 匹配分析
  └─ 面试强化：report 生成 + 弱项记录到用户画像

Phase 3: RAG 检索增强
  ├─ 题库向量化 (Embedding + Chroma/FAISS)
  ├─ 面试中实时检索相关题目/面经
  └─ JD 语义匹配（不只是关键词）

Phase 4: 语义校验器 + 评测
  ├─ 轨迹抽象 → 步骤序列类型
  ├─ 结构相似度对比
  ├─ Schema 合规率统计
  └─ 自动化评测脚本

Phase 5: 打磨
  ├─ 前端优化（会话管理、评分历史）
  ├─ 长期记忆（跨会话弱项追踪、自适应出题）
  └─ 文档 + 演示

---

## 第五课：上下文管理 — context window 不是无限的

### 问题

每次 LLM 调用带完整对话历史，50轮面试后 context window 必爆。

### 三种策略

| 策略 | 做法 | 优点 | 缺点 | 适用 |
|------|------|------|------|------|
| 滑动窗口 | 只保留最近 N 轮 | 零延迟 | 丢早期关键信息 | 短对话 |
| 动态摘要 | LLM 压缩全部历史 | 保留全局信息 | 多一次 LLM 调用 | 长对话 |
| **混合策略** | 最近 N 轮保留 + 早期压缩 | 兼顾细节和全局 | 实现稍复杂 | **面试场景** |

### 我们的实现

[agent_loop.py](src/harness/agent_loop.py) `_compact_context()`:

```
每次 run() 开始前:
  estimate_tokens(messages) > 50000 ?
    Y → 最近 5 轮保留完整 + 前面所有对话 LLM 压缩为一句摘要
    N → 什么都不做
```

**效果：** 30 条消息 (~42K tokens) → 7 条 (1 摘要 + 6 近期)，token 降为 ~3K。

**压缩 prompt：**"将以下面试对话压缩为一句话摘要，保留：用户方向、薄弱知识点、已出过的话题"——专为面试场景设计的摘要目标。

**调用方式：** 不走 `@observe` 装饰器（避免嵌套），直接用 client 调一次轻量 LLM（max_tokens=150）。

### 学了什么

| 概念 | 一句话 |
|------|--------|
| Context Window | LLM 能处理的 token 上限，超了就截断或报错 |
| 混合上下文管理 | 近期保留细节 + 远期保留结构 = Agent 的"记忆层次" |
| 摘要粒度由场景定 | 面试摘要抓"方向+弱项+话题"，比通用摘要更有用 |