"""
目标公司注册表 — AI 应用 + AI Infra 方向。

增删公司只需改 COMPANIES 列表，career_page.py 自动遍历。
每家公司定义: 名称、招聘页 URL、岗位分类、解析器类型。
"""

# ── 公司列表 ──

COMPANIES = [
    # ═══ AI 应用层 ═══
    {
        "name": "字节跳动",
        "slug": "bytedance",
        "career_url": "https://job.bytedance.com/api/job/list?keyword=AI",
        "job_type": "AI应用",
        "parser": "bytedance",
        "keywords": ["LLM", "Agent", "大模型", "RAG", "AI", "深度学习", "NLP"],
    },
    {
        "name": "智谱AI",
        "slug": "zhipu",
        "career_url": "https://www.zhipuai.cn/aboutus/careers",
        "job_type": "AI应用",
        "parser": "generic",
        "keywords": ["大模型", "Agent", "LLM", "深度学习", "NLP"],
    },
    {
        "name": "月之暗面",
        "slug": "moonshot",
        "career_url": "https://www.moonshot.cn/careers",
        "job_type": "AI应用",
        "parser": "generic",
        "keywords": ["大模型", "Agent", "推理", "应用开发"],
    },
    {
        "name": "MiniMax",
        "slug": "minimax",
        "career_url": "https://www.minimaxi.com/career",
        "job_type": "AI应用",
        "parser": "generic",
        "keywords": ["LLM", "多模态", "Agent", "AI应用"],
    },
    {
        "name": "阿里通义",
        "slug": "alibaba",
        "career_url": "https://tongyi.aliyun.com/",
        "job_type": "AI应用",
        "parser": "generic",
        "keywords": ["大模型", "NLP", "Agent", "AI平台"],
    },
    {
        "name": "腾讯AI Lab",
        "slug": "tencent",
        "career_url": "https://ai.tencent.com/",
        "job_type": "AI应用",
        "parser": "generic",
        "keywords": ["LLM", "深度学习", "NLP", "Agent"],
    },

    # ═══ AI Infra ═══
    {
        "name": "NVIDIA",
        "slug": "nvidia",
        "career_url": "https://api.nvidia.com/careers/search?keyword=AI",
        "job_type": "AI Infra",
        "parser": "nvidia",
        "keywords": ["CUDA", "GPU", "深度学习", "推理", "训练", "TensorRT"],
    },
    {
        "name": "华为",
        "slug": "huawei",
        "career_url": "https://career.huawei.com/",
        "job_type": "AI Infra",
        "parser": "generic",
        "keywords": ["昇腾", "CANN", "MindSpore", "AI芯片", "推理"],
    },
    {
        "name": "寒武纪",
        "slug": "cambricon",
        "career_url": "https://www.cambricon.com/",
        "job_type": "AI Infra",
        "parser": "generic",
        "keywords": ["AI芯片", "推理引擎", "MLU", "深度学习"],
    },
    {
        "name": "摩尔线程",
        "slug": "mthreads",
        "career_url": "https://www.mthreads.com/",
        "job_type": "AI Infra",
        "parser": "generic",
        "keywords": ["GPU", "AI推理", "CUDA兼容", "MUSA"],
    },
]


# ── 查询工具 ──

def get_company(slug: str) -> dict | None:
    """按 slug 查找公司"""
    for c in COMPANIES:
        if c["slug"] == slug:
            return c
    return None


def get_by_type(job_type: str) -> list[dict]:
    """按岗位类型筛选"""
    return [c for c in COMPANIES if c["job_type"] == job_type]


def list_all() -> list[dict]:
    return COMPANIES
