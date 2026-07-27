# Interview Agent — AI 求职助手

从零构建的 LLM Agent 系统，覆盖**模拟面试、简历优化、岗位推荐**三个场景。

## 架构

```
Frontend (Gradio) → Mini Harness (自研) → MCP Server (工具层) → SQLite + Chroma
                         │
                    ┌────┼────┐
                 AgentLoop State Memory
                    │    │    │
                 Guard Tracer Skill
```

- **AgentLoop**: ReAct 循环，基于 anthropic SDK (兼容 DeepSeek)
- **Guard**: 代码级状态机，拦截违规工具调用
- **RAG**: Chroma + BGE Embedding，语义检索题库和 JD
- **LangFuse**: @observe 装饰器，自动 trace 管理

## 快速开始

```bash
pip install -r requirements.txt
cp .env.example .env   # 填入 API Key

python -m src.main --init-db    # 初始化数据库
python -m src.data.seed_questions  # 导入种子题
python -m src.rag.indexer       # 构建 RAG 索引

python -m src.main --serve      # 启动 → http://127.0.0.1:7860
```

## 项目结构

```
src/
├── harness/         # Agent 编排层
│   ├── agent_loop.py    # ReAct 循环 + 上下文压缩
│   ├── state.py         # 会话状态
│   ├── memory.py        # 短期+长期记忆
│   ├── guard.py         # 状态机约束
│   ├── tracer.py        # 决策追踪
│   └── skill_loader.py  # 三模块 Skill
├── mcp_server/      # MCP 工具层
│   ├── server.py        # 10 个工具注册
│   └── tools.py         # 工具实现 (LLM 驱动)
├── rag/             # 检索增强
│   ├── embedder.py      # BGE Embedding
│   ├── vector_store.py  # Chroma
│   ├── indexer.py       # 索引构建
│   └── retriever.py     # 检索接口
├── data/            # 数据层
│   ├── database.py      # SQLite
│   ├── models.py        # Dataclass
│   └── scraper/         # 爬虫 (GitHub + 牛客 Playwright)
└── frontend/        # Gradio UI
    └── app.py
```

## 技术栈

| 层 | 选型 |
|---|------|
| Agent 框架 | 自研 Mini Harness (ReAct + Guard) |
| LLM | Anthropic SDK / DeepSeek API |
| 工具协议 | MCP (Model Context Protocol) |
| RAG | Chroma + BAAI/bge-small-zh |
| 可观测 | LangFuse (@observe) |
| 爬虫 | requests + Playwright (Edge) |
| 前端 | Gradio 6.0 |
| 存储 | SQLite + Chroma |

## License

MIT
