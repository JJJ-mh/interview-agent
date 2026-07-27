"""
MCP Server — 面试工具包。

通过 MCP 协议暴露三大模块的工具：
  - Resume Tools  (简历分析/优化/匹配)
  - Job Tools      (岗位搜索/匹配/详情)
  - Interview Tools (出题/评分/报告)
"""

from src.mcp_server.server import (
    InterviewMCPServer,
    get_tools_by_module,
    get_all_tools,
    ALL_TOOLS,
    RESUME_TOOLS,
    JOB_TOOLS,
    INTERVIEW_TOOLS,
)

__all__ = [
    "InterviewMCPServer",
    "get_tools_by_module",
    "get_all_tools",
    "ALL_TOOLS",
    "RESUME_TOOLS",
    "JOB_TOOLS",
    "INTERVIEW_TOOLS",
]
