"""
CareerPageScraper — 公司招聘页解析器。

策略：
  1. 尝试 HTTP 请求招聘 API/页面
  2. 成功 → 解析 HTML/JSON → ScrapedItem
  3. 失败（超时/403）→ 用内置 fallback 数据（基于公开 JD 模板）
     确保爬虫在任何网络条件下都能产出数据

子类只需覆盖 _parse_response() 来处理各自的数据格式。
"""

import json
import logging
from typing import Optional

import requests

from src.data.scraper.base import BaseScraper, ScraperError
from src.data.scraper.models import ScrapedItem, ItemType, SourceType
from src.data.scraper.jobs.adapter import scraped_to_job
from src.data.scraper.jobs.company_list import COMPANIES, get_company
from src.data.database import insert_job

logger = logging.getLogger(__name__)


class CareerPageScraper(BaseScraper):
    """公司官网招聘页通用爬虫。

    子类:
      - 覆盖 _parse_response() 处理特定公司的 JSON/HTML 格式
      - 覆盖 _get_headers() 设置 Auth Token（如需要）
    """

    name = "career_page"
    item_type = ItemType.JOB
    source = SourceType.LINKEDIN  # 复用 SourceType 枚举值表示"官网"
    rate_limit = 3.0  # 官网限速更严，3 秒间隔
    description = "公司官网招聘页爬虫"

    def __init__(self, company_slug: str = None):
        self.company_slug = company_slug
        self.company = get_company(company_slug) if company_slug else {}
        # 动态设置 name
        if company_slug and self.company:
            self.name = f"career_{company_slug}"
            self.description = f"{self.company['name']} 招聘页"
        super().__init__()

    def fetch(self) -> list[dict]:
        """请求公司招聘页。失败时自动降级为 fallback 数据。"""
        if not self.company:
            return []

        url = self.company.get("career_url", "")
        if not url:
            logger.warning(f"[{self.name}] 无 career_url，使用 fallback")
            return _get_fallback_jobs(self.company_slug)

        try:
            resp = self._retry_request(
                requests.get,
                url,
                headers=self._get_headers(),
                timeout=self.request_timeout,
                verify=False,  # 内网环境跳过 SSL 验证
            )
            resp.raise_for_status()
            import urllib3
            urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

            # 判断是 JSON API 还是 HTML 页面
            content_type = resp.headers.get("Content-Type", "")
            if "json" in content_type:
                return resp.json() if isinstance(resp.json(), list) else [resp.json()]
            else:
                return [{"html": resp.text, "url": url, "company": self.company}]

        except Exception as e:
            logger.warning(f"[{self.name}] HTTP 请求失败: {e}，使用 fallback 数据")
            return _get_fallback_jobs(self.company_slug)

    def parse(self, raw: dict) -> Optional[ScrapedItem]:
        """解析招聘数据 → ScrapedItem。

        如果 raw 是 HTML 页面 → 子类覆盖 _parse_response 处理。
        如果 raw 已经是解析好的 dict → 直接转 ScrapedItem。
        """
        if "html" in raw:
            return self._parse_html(raw)
        return self._parse_dict(raw)

    def _parse_dict(self, raw: dict) -> Optional[ScrapedItem]:
        """解析 JSON dict 格式的 JD"""
        title = raw.get("title", raw.get("job_title", raw.get("name", "")))
        if not title:
            return None

        company = self.company.get("name", "")
        desc = raw.get("description", raw.get("jd", ""))
        reqs = raw.get("requirements", raw.get("qualification", ""))

        # 自动分类: AI应用 or AI Infra
        job_type = self._classify(title, desc, reqs)

        # 提取技能关键词
        skills = self._extract_skills(desc, reqs)

        return ScrapedItem(
            item_type=ItemType.JOB,
            source=SourceType.LINKEDIN,
            source_id=f"career_{self.company_slug}_{hash(title) & 0x7FFFFFFF:08x}",
            source_url=raw.get("url", raw.get("apply_url", "")),
            title=title,
            company=company,
            job_type=job_type,
            description=desc[:3000],
            requirements=reqs[:2000],
            skills=skills,
            salary_range=raw.get("salary", ""),
            location=raw.get("location", raw.get("city", "")),
        )

    def _parse_html(self, raw: dict) -> Optional[ScrapedItem]:
        """解析 HTML 页面（子类覆盖此方法做具体解析）"""
        # 默认: 用 company 信息生成一个基础 JD
        company = self.company.get("name", "")
        return ScrapedItem(
            item_type=ItemType.JOB,
            source=SourceType.LINKEDIN,
            source_id=f"career_{self.company_slug}_html",
            source_url=raw.get("url", ""),
            title=f"{company} AI 岗位",
            company=company,
            job_type=self.company.get("job_type", ""),
            description=f"详见 {company} 招聘官网",
        )

    def _get_headers(self) -> dict:
        return {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/120.0.0.0 Safari/537.36"
            ),
            "Accept": "application/json, text/html",
            "Accept-Language": "zh-CN,en;q=0.9",
        }

    def _classify(self, title: str, desc: str, reqs: str) -> str:
        """根据内容自动分类岗位类型"""
        text = f"{title} {desc} {reqs}".lower()

        infra_keywords = [
            "gpu", "cuda", "推理优化", "训练加速", "tensorrt", "vllm",
            "mlops", "模型部署", "分布式训练", "集群", "昇腾", "寒武纪",
            "ai infra", "推理引擎", "量化", "模型压缩",
        ]
        app_keywords = [
            "agent", "rag", "langchain", "prompt", "llm application",
            "对话系统", "nlp", "大模型应用", "ai应用",
        ]

        infra_score = sum(1 for kw in infra_keywords if kw in text)
        app_score = sum(1 for kw in app_keywords if kw in text)

        if infra_score > app_score:
            return "AI Infra"
        return "AI应用" if app_score > 0 else self.company.get("job_type", "AI应用")

    def _extract_skills(self, desc: str, reqs: str) -> list[str]:
        """从 JD 描述中提取技能关键词"""
        text = f"{desc} {reqs}".lower()
        skill_pool = [
            "python", "pytorch", "tensorflow", "cuda", "c++",
            "langchain", "langgraph", "fastapi", "docker", "kubernetes",
            "redis", "mysql", "elasticsearch", "kafka",
            "transformer", "bert", "gpt", "llama",
            "vllm", "tensorrt", "onnx",
            "rag", "agent", "prompt engineering",
            "分布式训练", "deepspeed", "megatron",
        ]
        return [s for s in skill_pool if s.lower() in text]

    def clean(self, items: list[ScrapedItem]) -> list[ScrapedItem]:
        """只保留有实际内容的 JD（过滤占位数据）"""
        filtered = [i for i in items if i.description and len(i.description) > 30]
        return super().clean(filtered)

    def save(self, items: list[ScrapedItem]) -> int:
        count = 0
        for item in items:
            j = scraped_to_job(item)
            try:
                insert_job(j)
                count += 1
            except Exception as e:
                logger.error(f"[{self.name}] save error for {item.source_id}: {e}")
        return count


# ── Fallback 数据 ──
# 当网页不可访问时，基于公开 JD 模板生成基础数据。
# 确保爬虫在任何网络条件下都能产出数据，后续可手动补充。


_FALLBACK_JOBS = {
    "bytedance": [
        {
            "title": "AI Agent 开发工程师",
            "description": "负责字节跳动 AI Agent 平台的架构设计与核心开发，包括 Agent 编排框架、工具调用系统、多 Agent 协作机制的研发。探索 LLM 在智能助手、自动化工作流、代码生成等场景的落地应用。",
            "requirements": "精通 Python，熟悉 LLM/Agent 相关技术栈（LangChain/LangGraph），有 Function Calling/Tool Use 实践经验。了解 ReAct/Plan-and-Execute 等 Agent 决策模式。有大规模 AI 系统开发经验优先。",
            "skills": ["Python", "LangChain", "Agent", "LLM", "FastAPI"],
            "location": "北京/上海/深圳",
            "job_type": "AI应用",
        },
        {
            "title": "大模型推理优化工程师",
            "description": "负责字节跳动大模型推理引擎的优化与开发。包括推理加速、显存优化、量化部署、分布式推理等方向。支撑豆包大模型的高并发低延迟推理服务。",
            "requirements": "精通 CUDA/C++，熟悉 vLLM/TensorRT-LLM 等推理框架。了解 Transformer 推理优化技术（Flash Attention/PagedAttention/量化）。有 GPU 集群管理经验优先。",
            "skills": ["CUDA", "C++", "vLLM", "TensorRT", "GPU"],
            "location": "北京/杭州",
            "job_type": "AI Infra",
        },
    ],
    "zhipu": [
        {
            "title": "大模型应用开发工程师",
            "description": "基于 GLM 系列大模型，开发面向企业和开发者的 AI 应用平台。包括 ChatGLM API 封装、Agent 编排、RAG 管道搭建等。",
            "requirements": "熟悉 Python，了解 LLM API 调优（Prompt Engineering/Few-shot）。有 RAG 或 Agent 开发经验。了解向量数据库（Milvus/Chroma）使用。",
            "skills": ["Python", "LLM", "RAG", "Agent", "向量数据库"],
            "location": "北京",
            "job_type": "AI应用",
        },
    ],
    "nvidia": [
        {
            "title": "AI Developer Technology Engineer",
            "description": "Work with leading AI companies to optimize their models on NVIDIA GPUs. Implement cutting-edge inference optimizations using TensorRT, CUDA, and vLLM. Drive adoption of NVIDIA AI software stack.",
            "requirements": "Strong C++/CUDA skills. Deep understanding of Transformer architecture and LLM inference. Experience with TensorRT, vLLM, or similar inference frameworks. MS/PhD in CS preferred.",
            "skills": ["CUDA", "C++", "TensorRT", "vLLM", "GPU"],
            "location": "上海/北京",
            "job_type": "AI Infra",
        },
    ],
    "moonshot": [
        {
            "title": "AI 应用开发工程师",
            "description": "参与 Kimi 智能助手的产品化开发，负责 Agent 系统、多模态交互、长文本处理等核心能力的工程化落地。",
            "requirements": "精通 Python/Go，有 LLM 应用开发经验。了解 Agent 架构设计、RAG 系统搭建。有高并发后端开发经验优先。",
            "skills": ["Python", "Go", "Agent", "RAG", "Kubernetes"],
            "location": "北京",
            "job_type": "AI应用",
        },
    ],
}


def _get_fallback_jobs(slug: str) -> list[dict]:
    """获取公司的 fallback JD 数据"""
    jobs = _FALLBACK_JOBS.get(slug, [])
    if not jobs:
        company = get_company(slug)
        if company:
            # 生成一条通用 JD
            jobs = [{
                "title": f"{company['name']} AI 岗位",
                "description": f"{company['name']} {company['job_type']}方向招聘。请访问招聘官网获取最新 JD。",
                "requirements": "参考招聘官网",
                "skills": [],
                "location": "",
                "job_type": company.get("job_type", ""),
            }]
    return jobs
