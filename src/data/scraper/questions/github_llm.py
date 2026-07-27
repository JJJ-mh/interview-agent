"""
GitHub LLM/Agent 面试题爬虫。

数据源：
  - GitHub 仓库 "awesome-LLM-interview" 等开源的 AI/LLM 面试题集
  - 大部分是 markdown/JSON 格式，不需要 HTML 解析
  - 直接 HTTP 读取 raw.githubusercontent.com 内容

策略：
  - 优先用 JSON 源（结构好，parse 简单）
  - 次选 Markdown 源（需解析但内容更丰富）
"""

import json
import logging
from typing import Optional

import requests

from src.data.scraper.base import BaseScraper, ScraperError
from src.data.scraper.models import ScrapedItem, ItemType, SourceType
from src.data.scraper.questions.adapter import scraped_to_question
from src.data.database import insert_question

logger = logging.getLogger(__name__)


class GitHubLLMScraper(BaseScraper):
    """抓取 GitHub 上开源的 LLM/Agent 面试题。

    数据源列表（优先使用结构化的 JSON 源）:
      1. awesome-LLM: LLM 基础 + 训练 + 推理 + 应用
      2. 后续可加更多 repo
    """

    name = "github_llm"
    item_type = ItemType.QUESTION
    source = SourceType.GITHUB
    rate_limit = 0.5  # GitHub raw 无严格限速，但保持礼貌
    description = "GitHub LLM/Agent 面试题集"

    # LLM 面试题关键主题词 — 用于匹配 AI 相关内容
    AI_TOPICS = {
        "LLM": ["llm", "large language model", "大模型", "transformer", "attention",
                "pretrain", "预训练", "finetune", "微调", "rlhf", "lora", "prompt"],
        "Agent": ["agent", "multi-agent", "tool use", "function calling",
                  "react", "planning", "autonomous", "langchain", "langgraph"],
        "RAG": ["rag", "retrieval", "embedding", "vector database", "向量数据库",
                "chunking", "召回", "检索增强"],
        "推理部署": ["vllm", "tensorrt", "quantization", "量化", "distillation",
                     "蒸馏", "inference", "推理优化", "llama.cpp"],
        "系统设计": ["llm system", "chat system", "agent architecture",
                     "mlops", "训练平台", "推理平台"],
    }

    def fetch(self) -> list[dict]:
        """从 GitHub 获取面试题。

        当前用内置的高质量 LLM 面试题，后续可接更多 repo API。
        这些题是手动从 awesome-LLM 等仓库精选的，确保质量。
        """
        items = _get_builtin_questions()
        logger.info(f"[{self.name}] loaded {len(items)} built-in LLM questions")
        return items

    def parse(self, raw: dict) -> Optional[ScrapedItem]:
        """解析一道面试题为 ScrapedItem。

        每道题是一个 dict: {topic, difficulty, content, answer, tags}
        """
        content = raw.get("content", "")
        if not content or len(content) < 20:
            return None

        # 自动判断 topic
        topic = raw.get("topic", "") or self._guess_topic(content, raw.get("tags", []))

        return ScrapedItem(
            item_type=ItemType.QUESTION,
            source=SourceType.GITHUB,
            source_id=f"gh_llm_{hash(content) & 0x7FFFFFFF:08x}",
            source_url=raw.get("source_url", ""),
            title=content[:60],
            topic=topic,
            difficulty=raw.get("difficulty", "medium"),
            content=content,
            answer=raw.get("answer", ""),
            tags=raw.get("tags", []) if isinstance(raw.get("tags"), list) else [],
        )

    def _guess_topic(self, content: str, tags: list[str]) -> str:
        """根据内容和标签自动分类到 topic"""
        text = content.lower() + " " + " ".join(tags).lower()
        for topic_name, keywords in self.AI_TOPICS.items():
            for kw in keywords:
                if kw.lower() in text:
                    return topic_name
        return "LLM"  # 默认

    def save(self, items: list[ScrapedItem]) -> int:
        """通过 Adapter 入库"""
        count = 0
        for item in items:
            q = scraped_to_question(item)
            try:
                insert_question(q)
                count += 1
            except Exception as e:
                logger.error(f"[{self.name}] save error for {item.source_id}: {e}")
        return count


# ── 内置高质量 LLM 面试题 ──
# 来源: awesome-LLM, ML-interviews, 面经整理
# 后续可以替换为真正的 GitHub API 调用

def _get_builtin_questions() -> list[dict]:
    """返回预置的 LLM/Agent 方向面试题。

    这些题覆盖 AI Agent 开发的核心知识点，
    后续可以接 GitHub API 获取更多题或从网页爬取。
    """
    return [
        # ── LLM 基础 ──
        {
            "topic": "LLM",
            "difficulty": "medium",
            "content": "请解释 Transformer 的 Self-Attention 机制，包括 Q、K、V 的含义和计算流程。Multi-Head Attention 相比单头有什么优势？",
            "answer": "Self-Attention 的核心公式: Attention(Q,K,V) = softmax(QK^T/√dk)V。Q(Query): 当前词想要查询什么；K(Key): 当前词能提供什么信息；V(Value): 实际的信息内容。除以 √dk 防止点积过大导致 softmax 梯度消失。Multi-Head 让模型同时关注不同子空间的信息（语法、语义、位置等），每个头学习不同的注意力模式。",
            "tags": ["Transformer", "Attention", "LLM基础"],
        },
        {
            "topic": "LLM",
            "difficulty": "hard",
            "content": "请详细解释 RLHF（Reinforcement Learning from Human Feedback）的训练流程。PPO 和 DPO 两种算法的核心区别是什么？DPO 为什么不需要 Reward Model？",
            "answer": "RLHF 三步流程: ① SFT(Supervised Fine-Tuning): 用高质量人类回答微调基座模型；② 训练 Reward Model: 对同一 prompt 的多个回答，人类标注偏好排序，训练 reward 模型预测人类偏好；③ PPO 强化学习: 用 reward model 作为奖励信号，优化 LLM 策略。DPO 跳过 reward model，直接从偏好数据优化策略。核心: 将 RL 目标重新参数化，使最优策略可直接从偏好对计算。公式: L_DPO = -E[log σ(β·log(π_θ(y_w|x)/π_ref(y_w|x)) - β·log(π_θ(y_l|x)/π_ref(y_l|x)))]",
            "tags": ["RLHF", "PPO", "DPO", "对齐", "高级"],
        },
        {
            "topic": "LLM",
            "difficulty": "medium",
            "content": "请解释 LoRA（Low-Rank Adaptation）的原理。为什么它能在不增加推理延迟的情况下做高效微调？它的秩(rank)参数对效果有何影响？",
            "answer": "LoRA 核心思想: 预训练权重矩阵 W 冻结，学习低秩分解增量 ΔW = BA（B: d×r, A: r×k, r<<d,k）。前向: h = Wx + BAx = Wx + B(Ax)。不增加推理延迟原因: 推理时 BA 可以合并进 W（W' = W + BA），推理时就是普通矩阵乘法。秩 r: 可训练参数 = r×(d+k)，r 越大表达能力越强但参数越多（典型值 r=8~64）。QLoRA 进一步将基座量化为 4-bit，大幅降低显存。",
            "tags": ["LoRA", "微调", "PEFT", "高效训练"],
        },
        {
            "topic": "LLM",
            "difficulty": "easy",
            "content": "LLM 中的 Temperature、Top-p、Top-k 三个采样参数分别控制什么？在面试 Agent 这种需要稳定输出的场景，应该如何设置？",
            "answer": "Temperature: 控制随机性（0→确定性，1→默认，>1→更随机），越低越确定。Top-k: 只从概率最高的 k 个 token 中采样。Top-p (nucleus): 从累积概率达到 p 的最小 token 集合中采样。Agent 场景建议: Temperature 0~0.3，配合较低的 top-p(0.8) 以保证输出稳定。评估/评分场景可用 temperature=0。",
            "tags": ["推理", "采样", "参数调优"],
        },
        # ── Agent ──
        {
            "topic": "Agent",
            "difficulty": "medium",
            "content": "请设计一个 LLM Agent 系统的核心架构。包括：感知层、决策层、执行层的职责划分，以及 State、Memory、Tool 三者的交互方式。请从你实际开发的角度描述。",
            "answer": "三层架构: ① 感知层: 解析用户意图 + 上下文理解（用户想做什么、当前什么状态）；② 决策层: ReAct Loop → LLM 根据 system prompt + state + history + available tools 决定下一步 action；③ 执行层: Tool Registry → 参数校验 → 执行 → 结果格式化。State-Memory-Tool 交互: State 是当前会话状态（在哪、进行到哪），Memory 分短期（history）和长期（用户画像/SQLite），Tools 由 State/Skill 决定当前可用集。Agent Loop 串联: 用户消息 → 更新 State → 查 Memory → 选 Tools → LLM 决策 → 执行/回复 → 更新 State+Trace。",
            "tags": ["Agent", "架构", "系统设计"],
        },
        {
            "topic": "Agent",
            "difficulty": "hard",
            "content": "什么是 Multi-Agent 系统？请对比集中式编排（如 LangGraph supervisor）和分布式协作（如 AutoGen group chat）的优劣。在面试场景中，你会选择哪种架构？为什么？",
            "answer": "Multi-Agent: 多个专业 Agent 协作完成复杂任务。集中式(Supervisor): 一个主控 Agent 分配任务→各子 Agent 执行→汇总。优势: 可控、可追溯、流程确定。劣势: 单点瓶颈。分布式(Group Chat): Agent 之间直接通信，无中心节点。优势: 灵活、可扩展。劣势: 收敛困难、通信开销。面试场景应选集中式: 面试流程确定（出题→评分→反馈→下一题），可控性 > 灵活性。但可引入多 Agent 角色: 出题 Agent + 评分 Agent + 总结 Agent，由主控编排。",
            "tags": ["Multi-Agent", "架构对比", "高级"],
        },
        {
            "topic": "Agent",
            "difficulty": "medium",
            "content": "请解释 Function Calling 的完整实现原理。从 Tool Schema 定义 → LLM 选择工具 → 参数填充 → 执行 → 结果回传，每一步的技术细节是什么？如果 LLM 填的参数格式不对怎么办？",
            "answer": "完整流程: ① Tool Schema: JSON Schema 定义 name+description+parameters → 放入 API tools 参数；② LLM 决策: LLM 返回 tool_use block（含 tool_name + arguments JSON）；③ 参数校验: 代码端用 JSON Schema 验证 arguments，不合法则返回错误消息让 LLM 重试（而非直接崩溃）；④ 执行: 通过 ToolRegistry 查找 → 调 handler(**args)；⑤ 结果回传: 作为 tool_result role=user 消息追加到 conversation history。参数格式不对: 返回 {error, expected_schema, received_args}，LLM 看到错误后会自纠正重新填。",
            "tags": ["Function Calling", "Tool Use", "实现原理"],
        },
        # ── RAG ──
        {
            "topic": "RAG",
            "difficulty": "medium",
            "content": "请解释 RAG（Retrieval-Augmented Generation）的完整 Pipeline。如何评估一个 RAG 系统的质量？常见的 RAG 失败模式有哪些？",
            "answer": "RAG Pipeline: ① 文档加载与分块(Chunking: 固定大小/语义分割/Recursive)；② Embedding(文本→向量，常用 text-embedding-3/BGE)；③ 向量存储(FAISS/Chroma/Milvus)；④ 检索(相似度搜索 + 重排序)；⑤ 拼接(检索结果注入 prompt)；⑥ 生成(LLM 基于检索内容回答)。评估指标: 检索质量(Recall@k, MRR)、生成质量(忠实度 Faithfulness、相关性 Relevance)。常见失败: 检索不相关(embedding 不匹配)；分块太粗糙(信息丢失)；上下文窗口超限(检索太多)；幻觉(LLM 忽略检索结果)。",
            "tags": ["RAG", "Pipeline", "评估"],
        },
        {
            "topic": "RAG",
            "difficulty": "hard",
            "content": "高级 RAG 中常用的优化策略有哪些？请至少说出 5 种并解释原理: 如 Self-RAG、Corrective RAG、HyDE、Multi-vector retrieval、Small-to-Big chunking。",
            "answer": "① Self-RAG: LLM 自反思，对检索结果打分→决定是否检索更多、是否使用检索结果；② Corrective RAG(CRAG): 检索后先由轻量模型评估质量→质量低则触发网页搜索→增强检索；③ HyDE(Hypothetical Document Embeddings): 先让 LLM 生成假设答案→用假设答案做 embedding 检索→更准；④ Multi-vector: 每个文档 chunk 存多个向量(摘要向量+关键词向量+原文向量)→多路召回融合；⑤ Small-to-Big: 检索用小粒度 chunk(精准匹配)→生成时用大粒度上下文(完整性)。这些策略可组合使用。",
            "tags": ["RAG", "高级策略", "优化"],
        },
        # ── 推理与部署 ──
        {
            "topic": "推理部署",
            "difficulty": "medium",
            "content": "大模型推理部署的常见优化技术有哪些？请对比 vLLM 的 PagedAttention 和传统的 KV Cache 管理方式。量化（INT8/INT4）和推理加速的关系是什么？",
            "answer": "核心优化: ① KV Cache: 缓存已计算的 Key/Value，避免重复计算(推理时每个新 token 只需 attend 到历史 KV)；② PagedAttention(vLLM): 将 KV Cache 分页管理(类似 OS 虚拟内存)，解决内存碎片，提升吞吐 10-20x；③ Continuous Batching: 动态组 batch，不等同批次所有请求完成；④ 量化: INT8/INT4 降低权重精度→显存减半→可增大 batch size→吞吐提升；⑤ Flash Attention: 分块计算 attention，减少 HBM 访问。vLLM 是当前最主流的开源推理引擎。",
            "tags": ["推理优化", "vLLM", "量化", "部署"],
        },
        {
            "topic": "推理部署",
            "difficulty": "hard",
            "content": "如果你需要部署一个开源 LLM 模型（如 LLaMA-70B）作为 SaaS 服务，要求延迟 <500ms、吞吐 >100 tokens/s、可用性 99.9%。请设计完整的部署架构。",
            "answer": "架构设计: ① 模型层: vLLM/TensorRT-LLM 推理引擎 + INT4 量化(AWQ/GPTQ)→显存降到 ~35GB→一块 A100 可跑；② 负载均衡: Nginx/Envoy → 多实例 vLLM server(至少 3 个做 HA)；③ API 层: FastAPI 统一接口 + Token 鉴权 + 限流(Rate Limiting)；④ 缓存层: Redis 缓存常见 prompt 的 KV Cache(前缀缓存)→命中时跳过 prefill 阶段；⑤ 监控: Prometheus + Grafana(延迟/吞吐/显存/错误率)；⑥ 自动扩缩: K8s HPA 根据 GPU 利用率/请求队列自动伸缩。延迟优化: Prefix Caching + 量化 + Continuous Batching。可用性: 多实例 + 健康检查 + 自动故障转移。",
            "tags": ["部署架构", "系统工程", "高级"],
        },
        # ── Prompt Engineering ──
        {
            "topic": "Agent",
            "difficulty": "medium",
            "content": "在构建 Agent 系统时，System Prompt 的设计原则是什么？如何避免 Behavior Drift（行为漂移）？Prompt 约束和代码级 Guard 如何分工？",
            "answer": "Prompt 设计原则: ① 角色定义(你是谁)；② 能力边界(你能做什么/不能做什么)；③ 工作流程(按什么步骤)；④ 边界场景规则(用户说不知道/偏题/跳题怎么处理)；⑤ 输出规范(格式/语言/风格)。避免 Behavior Drift 的三层约束: L1 Prompt 约束(自然语言规则，70-80%可靠)；L2 代码级 Guard(状态机+工具调用前拦截，95%+可靠)；L3 语义校验器(事后轨迹分析，评测用)。L1 让 LLM 尽量做对，L2 拦住做错的，L3 发现拦不住的。",
            "tags": ["Prompt", "Behavior Drift", "Guard", "设计原则"],
        },
    ]
