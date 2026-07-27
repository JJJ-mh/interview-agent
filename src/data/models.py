"""
数据模型 — 定义项目中所有核心数据结构的"形状"。

为什么用 dataclass 而不是 dict？
  dict 随意加字段，时间久了不知道某个字段到底存在不存在。
  dataclass 有类型标注，IDE 能自动补全，写代码时减少字段名拼错。
"""
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional


@dataclass
class Question:
    """一道面试题"""
    id: Optional[int] = None
    topic: str = ""            # 方向：Python / 系统设计 / 算法 / 行为面试
    difficulty: str = ""       # 难度：easy / medium / hard
    content: str = ""          # 题目内容
    reference_answer: str = "" # 参考答案
    tags: str = ""             # 标签，逗号分隔，如 "TCP,网络,三次握手"
    source: str = ""           # 来源：crawled / manual
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())


@dataclass
class Job:
    """一个岗位 JD"""
    id: Optional[int] = None
    title: str = ""            # 岗位名称
    company: str = ""          # 公司名
    description: str = ""      # 职位描述
    requirements: str = ""     # 任职要求（结构化提取后）
    skills: str = ""           # 技能标签，逗号分隔
    salary_range: str = ""     # 薪资范围
    location: str = ""         # 工作地点
    source: str = ""           # 来源URL 或 "manual"
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())


@dataclass
class UserProfile:
    """用户画像 — 从简历提取的结构化信息，跨会话保留"""
    id: Optional[int] = None
    name: str = ""
    email: str = ""
    resume_text: str = ""         # 原始简历全文
    skills: str = ""              # 提取的技能，逗号分隔
    years_of_experience: int = 0
    education: str = ""           # 学历
    target_position: str = ""     # 目标岗位
    target_industry: str = ""     # 目标行业
    interview_history: str = ""   # 历史面试弱项（JSON格式）
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    updated_at: str = field(default_factory=lambda: datetime.now().isoformat())


@dataclass
class TraceRecord:
    """一次 Agent 决策的记录 — 可观测性的核心"""
    id: Optional[int] = None
    session_id: str = ""       # 会话ID，关联同一轮对话的所有 trace
    step: int = 0              # 本会话的第几步
    event_type: str = ""       # think | tool_call | tool_result | respond | error
    module: str = ""           # resume | job | interview
    detail: str = ""           # 详细内容（JSON字符串）
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())


@dataclass
class EvalCase:
    """一条评测用例"""
    id: Optional[int] = None
    module: str = ""           # resume | job | interview
    input_text: str = ""       # 用户输入
    expected_tool: str = ""    # Agent 应该调用的工具名
    expected_score_range: str = ""  # 预期的评分范围，如 "70-90"
    reference_answer: str = "" # 标准答案/参考
