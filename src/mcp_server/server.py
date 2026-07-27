"""
MCP Server — 面试工具包。

基于 mcp SDK，暴露三个模块的工具：
  - Resume Tools: 简历相关
  - Job Tools: 岗位相关
  - Interview Tools: 面试相关

工具实现是纯 Python 函数，通过 MCP 协议暴露。
AgentLoop 的 ToolRegistry 和这里的工具定义保持一致（共享 ToolDef）。
"""

from mcp.server import Server
from mcp.server.stdio import stdio_server

from src.harness.tool_def import ToolDef


# ─────────────────────────────────────────────
#  导入真实工具实现（src/mcp_server/tools.py）
# ─────────────────────────────────────────────

from src.mcp_server.tools import (
    # Interview
    get_question,
    evaluate_answer,
    generate_report,
    # Resume
    parse_resume_file,
    analyze_resume,
    extract_skills,
    match_job_requirements,
    # Job
    search_jobs,
    analyze_match,
    get_job_detail,
)


# ── Resume Tools ──

RESUME_TOOLS = [
    ToolDef(
        name="parse_resume_file",
        description="解析简历文件（PDF/Word/TXT），提取纯文本内容。上传文件路径，返回简历全文",
        input_schema={
            "type": "object",
            "properties": {
                "file_path": {"type": "string", "description": "简历文件本地路径（支持 .pdf/.docx/.txt）"},
            },
            "required": ["file_path"],
        },
        handler=parse_resume_file,
    ),
    ToolDef(
        name="analyze_resume",
        description="分析用户提供的简历文本，提取结构化信息（技能、经验、学历等）",
        input_schema={
            "type": "object",
            "properties": {
                "resume_text": {
                    "type": "string",
                    "description": "简历全文（纯文本格式）",
                },
            },
            "required": ["resume_text"],
        },
        handler=analyze_resume,
    ),
    ToolDef(
        name="extract_skills",
        description="从简历中提取技能列表，归类为：编程语言、框架、工具、软技能",
        input_schema={
            "type": "object",
            "properties": {
                "resume_text": {"type": "string", "description": "简历全文"},
            },
            "required": ["resume_text"],
        },
        handler=extract_skills,
    ),
    ToolDef(
        name="match_job_requirements",
        description="对比简历和目标岗位JD，计算匹配分数，列出匹配点和差距",
        input_schema={
            "type": "object",
            "properties": {
                "job_id": {"type": "integer", "description": "目标岗位的 DB ID，0 表示通用评估"},
                "resume_text": {"type": "string", "description": "简历全文"},
            },
            "required": ["job_id"],
        },
        handler=match_job_requirements,
    ),
]


# ── Job Tools ──

JOB_TOOLS = [
    ToolDef(
        name="search_jobs",
        description="根据条件搜索岗位 JD：技能关键词、公司、薪资范围、地点等",
        input_schema={
            "type": "object",
            "properties": {
                "keyword": {"type": "string", "description": "搜索关键词"},
                "company": {"type": "string", "description": "公司名（可选）"},
                "location": {"type": "string", "description": "工作地点（可选）"},
                "limit": {"type": "integer", "description": "返回条数，默认 10"},
            },
            "required": ["keyword"],
        },
        handler=search_jobs,
    ),
    ToolDef(
        name="analyze_match",
        description="分析用户和目标岗位的匹配度，返回匹配分数和详细分析",
        input_schema={
            "type": "object",
            "properties": {
                "job_id": {"type": "integer", "description": "岗位 ID"},
            },
            "required": ["job_id"],
        },
        handler=analyze_match,
    ),
    ToolDef(
        name="get_job_detail",
        description="获取某个岗位的完整 JD 信息",
        input_schema={
            "type": "object",
            "properties": {
                "job_id": {"type": "integer", "description": "岗位 ID"},
            },
            "required": ["job_id"],
        },
        handler=get_job_detail,
    ),
]


# ── Interview Tools ──

INTERVIEW_TOOLS = [
    ToolDef(
        name="get_question",
        description="从题库中获取一道面试题。支持按主题、难度筛选。返回题目内容和参考答案",
        input_schema={
            "type": "object",
            "properties": {
                "topic": {
                    "type": "string",
                    "description": "面试主题：Python / 系统设计 / 算法 / 行为面试",
                },
                "difficulty": {
                    "type": "string",
                    "enum": ["easy", "medium", "hard"],
                    "description": "难度等级，默认 medium",
                },
                "keyword": {
                    "type": "string",
                    "description": "可选关键词，在题目和标签中搜索",
                },
            },
            "required": ["topic"],
        },
        handler=get_question,
    ),
    ToolDef(
        name="evaluate_answer",
        description="评估用户的面试回答。从正确性(1-10)、深度(1-10)、表达(1-10)三个维度评分，返回总分和反馈",
        input_schema={
            "type": "object",
            "properties": {
                "question_id": {"type": "integer", "description": "题目 ID"},
                "user_answer": {"type": "string", "description": "用户的完整回答文本"},
                "reference_answer": {"type": "string", "description": "参考答案（可选，为空则自动查数据库）"},
            },
            "required": ["question_id", "user_answer"],
        },
        handler=evaluate_answer,
    ),
    ToolDef(
        name="generate_report",
        description="生成面试总结报告：总分、回答数量、强项、弱项、改进建议",
        input_schema={
            "type": "object",
            "properties": {
                "session_answers": {
                    "type": "string",
                    "description": "JSON字符串，本次面试所有评分记录的列表",
                },
            },
        },
        handler=generate_report,
    ),
]


# ── 所有工具汇总 ──

ALL_TOOLS = RESUME_TOOLS + JOB_TOOLS + INTERVIEW_TOOLS


# ─────────────────────────────────────────────
#  MCP Server
# ─────────────────────────────────────────────

class InterviewMCPServer:
    """面试工具 MCP Server — 用 mcp SDK 暴露工具。

    两种运行模式：
      1. 内嵌模式：AgentLoop 直接通过 ToolRegistry 调工具（开发/调试用）
      2. 独立模式：作为 MCP Server 进程运行，AgentLoop 通过 MCP Client 连接
    """

    def __init__(self):
        self.server = Server("interview-tools")
        self._register_tools()

    def _register_tools(self):
        """注册所有工具到 MCP Server"""
        for tool in ALL_TOOLS:
            self._register_one(tool)

    def _register_one(self, tool: ToolDef):
        """注册单个工具"""
        # 闭包捕获 tool，避免参数顺序问题
        @self.server.tool()
        def handler(**kwargs) -> str:
            return str(tool.execute(**kwargs))
        # 设置工具元数据
        handler.__name__ = tool.name
        handler.__doc__ = tool.description

    def get_all_tools(self) -> list[ToolDef]:
        """返回所有工具（供 AgentLoop 的 ToolRegistry 使用）"""
        return ALL_TOOLS

    async def run_stdio(self):
        """以 stdio 模式运行 MCP Server"""
        async with stdio_server() as streams:
            await self.server.run(
                streams[0],
                streams[1],
                self.server.create_initialization_options(),
            )


# ── 工具列表工具函数 ──

def get_tools_by_module(module: str) -> list[ToolDef]:
    """按模块获取工具列表"""
    tool_map = {
        "resume": RESUME_TOOLS,
        "job_match": JOB_TOOLS,
        "interview": INTERVIEW_TOOLS,
    }
    return tool_map.get(module, [])


def get_all_tools() -> list[ToolDef]:
    """获取所有工具"""
    return ALL_TOOLS
