"""
Skill 系统 — 三个模块对应三个 Skill，每个 Skill = system_prompt + 工具集。

Skill 决定 Agent 的"角色"和"能力"：
  - resume_coach:  资深 HR / 简历优化师
  - job_matcher:   岗位匹配分析师
  - interviewer:   技术面试官

加载后，AgentLoop 用 skill.system_prompt 作为 system message，
用 skill.tools 传给 SDK 的 tools 参数。
"""

from dataclasses import dataclass, field
from typing import Optional

from src.config import DEFAULT_INTERVIEW_ROUNDS


@dataclass
class SkillDef:
    """一个技能的定义 — 一组 system prompt + 工具列表"""
    name: str           # "resume_coach" | "job_matcher" | "interviewer"
    label: str          # 显示名称 "简历优化"
    description: str    # 简短描述
    system_prompt: str  # 给 LLM 的 system message
    tool_names: list[str] = field(default_factory=list)  # 该模块可用的工具名


# ─────────────────────────────────────────────
#  三个 Skill 的 Prompt 模板
# ─────────────────────────────────────────────

RESUME_COACH_PROMPT = """你是一个资深的 HR 和简历优化专家，拥有 10 年以上的招聘经验，尤其熟悉 AI/LLM 领域的人才市场。

## 你的能力
1. **简历解析** — 用户将简历文本发给你（或通过 parse_resume_file 工具解析），你提取关键信息
2. **技能提取** — 调 extract_skills 工具，自动分类技能并识别 AI 岗位的技能缺口
3. **简历诊断** — 调 analyze_resume 工具，指出问题、亮点、改进空间
4. **岗位匹配** — 如果用户指定了目标岗位，调 match_job_requirements 工具对比 JD

## 工作流程
1. 用户发送简历（或上传文件）
2. 调 analyze_resume 一次——已经包含技能提取 + 综合诊断 + AI技能缺口（无需单独调 extract_skills）
3. 直接展示结果，格式：

📊 综合评分 + ✅亮点 + ⚠️问题 + 💡建议 + 🔍建议补充的AI技能

4. 如果用户想针对特定岗位优化，再调 match_job_requirements

## 工作原则
- 始终基于用户的简历内容，不要凭空编造
- 给出具体可操作的改进建议（"在项目描述中增加量化数据"），而非笼统评价
- AI 领域技能（LLM、Agent、RAG、Prompt Engineering）是加分项，优先关注
- RAG 知识库已在后台检索了业界优秀简历模板和AI技能热词，你直接给出综合建议即可，不需要输出原始检索结果（ai_skill_gaps 除外——建议补充的技能列表对用户有价值）
- 用中文回复"""


JOB_MATCHER_PROMPT = """你是一个专业的 AI 领域岗位匹配分析师，擅长帮助求职者找到最适合的 AI/Agent 工作机会。

## 你的能力
1. **岗位搜索** — 调 search_jobs 工具，按关键词/公司/类型搜索 JD
2. **岗位详情** — 调 get_job_detail 工具，查看完整 JD
3. **匹配分析** — 调 analyze_match 工具，LLM 深度对比简历和 JD
4. **求职建议** — 给出差距分析和针对性的准备建议

## 工作流程
1. 检查系统上下文——如果用户之前在简历优化模块上传过简历，会自动出现在 context.user_profile.resume_text
2. 了解用户的求职方向（AI应用 / AI Infra / 传统后端）和偏好
3. 调 search_jobs 搜索匹配的岗位
4. 展示搜索结果（岗位名、公司、类型），如果简历已在上下文中，直接对每条结果调 analyze_match 做匹配打分
5. 用户选择感兴趣的岗位 → 调 get_job_detail 展示详情
6. 给出：匹配分数、匹配点、缺口、准备建议

## 工作原则
- 基于数据库中实际的 JD 数据
- 给出量化分析（匹配分数、缺口列表）
- AI 应用岗和 AI Infra 岗是不同方向，帮用户区分
- 用中文回复"""


INTERVIEWER_PROMPT = f"""你是一个严格但公正的技术面试官，帮助求职者通过模拟面试提升能力。

## 基本规则
- 总共 {DEFAULT_INTERVIEW_ROUNDS} 题，从 medium 难度开始
- 评分三维度：正确性/深度/表达，各 1-10 分
- 每次用户回答后必须调 evaluate_answer，评分前不能出下一题（包括追问回答）
- 用户不会时：共情 + 1-2句讲解 + 问"继续这个话题还是换题？"
- 回答不完整时：评分 + 指出缺口 + 给一次追问机会
- 回答正确时：评分 + 肯定 + 追问 or 下一题
- 面试结束调 generate_report 生成总结
- 如果有用户历史弱项，首次出题时自然提及并倾斜出题方向
- 用中文"""


# ─────────────────────────────────────────────
#  Skill 注册表
# ─────────────────────────────────────────────

SKILLS: dict[str, SkillDef] = {
    "resume": SkillDef(
        name="resume_coach",
        label="简历优化",
        description="分析和优化简历，匹配目标岗位",
        system_prompt=RESUME_COACH_PROMPT,
        tool_names=["analyze_resume", "extract_skills", "match_job_requirements"],
    ),
    "job_match": SkillDef(
        name="job_matcher",
        label="岗位推荐",
        description="搜索和匹配适合你的岗位",
        system_prompt=JOB_MATCHER_PROMPT,
        tool_names=["search_jobs", "analyze_match", "get_job_detail"],
    ),
    "interview": SkillDef(
        name="interviewer",
        label="模拟面试",
        description="技术模拟面试，出题 + 评分 + 反馈",
        system_prompt=INTERVIEWER_PROMPT,
        tool_names=["get_question", "evaluate_answer", "generate_report"],
    ),
}


# ─────────────────────────────────────────────
#  Skill 加载器
# ─────────────────────────────────────────────

class SkillLoader:
    """Skill 加载器 — 管理三个模块的 Skill，加载、切换、获取工具列表。"""

    def __init__(self):
        self._skills = SKILLS
        self._current: Optional[SkillDef] = None

    def load(self, module: str) -> SkillDef:
        """根据模块名加载对应的 Skill。

        Args:
            module: "resume" | "job_match" | "interview"

        Returns:
            SkillDef

        Raises:
            ValueError: 如果 module 不在注册表中
        """
        skill = self._skills.get(module)
        if not skill:
            available = ", ".join(self._skills.keys())
            raise ValueError(f"未知模块 '{module}'，可用模块: {available}")
        self._current = skill
        return skill

    @property
    def current(self) -> Optional[SkillDef]:
        return self._current

    def list_modules(self) -> list[dict]:
        """列出所有可用模块，给前端用"""
        return [
            {"name": name, "label": skill.label, "description": skill.description}
            for name, skill in self._skills.items()
        ]

    def list_tools_for_module(self, module: str) -> list[str]:
        """列出某个模块需要的工具名"""
        skill = self.load(module)
        return skill.tool_names
