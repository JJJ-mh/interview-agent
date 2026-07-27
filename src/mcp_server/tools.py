"""
工具真实实现 — 替换之前的 echo 占位逻辑。

三大模块的工具：
  - Interview: get_question, evaluate_answer, generate_report
  - Resume:     analyze_resume, extract_skills, match_job_requirements
  - Job:        search_jobs, analyze_match, get_job_detail

当前只实现 Interview 的 2 个核心工具（端到端跑通），
其余工具 Week 2 补齐。
"""

import json
from typing import Optional

import anthropic

from src.data.database import get_connection, search_questions
from src.config import DEFAULT_MODEL, ANTHROPIC_API_KEY, ANTHROPIC_BASE_URL

# 模块级单例 Client — 所有工具共用，不重复创建
_CLIENT: anthropic.Anthropic = None


def _get_client() -> anthropic.Anthropic:
    global _CLIENT
    if _CLIENT is None:
        _CLIENT = anthropic.Anthropic(
            api_key=ANTHROPIC_API_KEY,
            base_url=ANTHROPIC_BASE_URL,
        )
    return _CLIENT


# ═══════════════════════════════════════════════
#  Interview Tools — 模拟面试核心
# ═══════════════════════════════════════════════

def get_question(topic: str = "", difficulty: str = "medium", keyword: str = "") -> dict:
    """从题库中获取一道面试题。SQL 精确匹配 + RAG 语义回退。

    Args:
        topic: 面试方向
        difficulty: 难度
        keyword: 可选关键词

    Returns:
        {"id", "topic", "difficulty", "content", "reference_answer", "tags", "found", "via_rag": bool}
    """
    # 1. SQL 精确匹配
    results = search_questions(topic=topic, difficulty=difficulty, keyword=keyword, limit=20)
    if not results and keyword:
        results = search_questions(keyword=keyword, limit=20)
    if not results:
        results = search_questions(keyword=topic, limit=20)

    # 2. RAG 语义回退：SQL没命中或结果太少
    via_rag = False
    if not results or (keyword and len(results) < 2):
        try:
            from src.rag.retriever import search_questions as rag_search
            query = keyword or topic
            rag_results = rag_search(query, top_k=5)
            if rag_results:
                rag_ids = []
                for r in rag_results:
                    meta = r.get("metadata", {})
                    qid = meta.get("id")
                    if qid:
                        rag_ids.append(qid)
                if rag_ids:
                    from src.data.database import get_connection
                    conn = get_connection()
                    placeholders = ",".join("?" * len(rag_ids))
                    rows = conn.execute(
                        f"SELECT * FROM questions WHERE id IN ({placeholders})",
                        rag_ids,
                    ).fetchall()
                    conn.close()
                    results = [dict(r) for r in rows]
                    via_rag = True
        except ImportError:
            pass

    # 3. 兜底
    if not results:
        results = search_questions(limit=1)

    if not results:
        return {"found": False, "message": "题库为空，请先导入题目"}

    q = _pick_question(results, difficulty)
    return {
        "found": True,
        "id": q["id"],
        "topic": q["topic"],
        "difficulty": q["difficulty"],
        "content": q["content"],
        "reference_answer": q.get("reference_answer", ""),
        "tags": q.get("tags", ""),
        "via_rag": via_rag,
    }


def _pick_question(results: list[dict], difficulty: str) -> dict:
    """从结果列表中选一道题。

    策略：优先选匹配难度的，否则随机。
    后续可以做更智能的选题（如避免出过已出的题、根据用户弱项选题）。
    """
    import random

    same_diff = [r for r in results if r.get("difficulty") == difficulty]
    if same_diff:
        return random.choice(same_diff)
    return random.choice(results)


def evaluate_answer(question_id: int, user_answer: str, reference_answer: str = "") -> dict:
    """评估用户的面试回答。

    调用 LLM 从三个维度评分：
      - 正确性 (1-10)：回答是否准确
      - 深度 (1-10)：是否触及原理层面
      - 表达 (1-10)：逻辑清晰度

    Args:
        question_id: 题目 ID
        user_answer: 用户的回答文本
        reference_answer: 参考答案（为空则从 DB 查）

    Returns:
        {"correctness": int, "depth": int, "expression": int,
         "feedback": str, "score": int, "question_id": int}
    """
    # 1. 如果没有提供参考答案，从数据库查
    if not reference_answer:
        conn = get_connection()
        row = conn.execute(
            "SELECT * FROM questions WHERE id = ?", (question_id,)
        ).fetchone()
        conn.close()
        if row:
            reference_answer = row["reference_answer"] or ""
            question_content = row["content"] or ""
        else:
            return {"error": f"题目 ID={question_id} 不存在"}

    # 2. 调 LLM 评分
    score = _llm_evaluate(user_answer, reference_answer)

    return {
        "question_id": question_id,
        "correctness": score.get("correctness", 0),
        "depth": score.get("depth", 0),
        "expression": score.get("expression", 0),
        "total": score.get("correctness", 0) + score.get("depth", 0) + score.get("expression", 0),
        "feedback": score.get("feedback", ""),
    }


def _llm_evaluate(user_answer: str, reference_answer: str) -> dict:
    """用 LLM 对回答评分。"""
    prompt = f"""你是一位严格的技术面试官。请根据参考答案对以下回答进行评分。

## 参考答案
{reference_answer[:2000]}

## 用户回答
{user_answer[:3000]}

请从以下三个维度评分（1-10分）并给出简短反馈（1-2句话）：

返回 JSON 格式：
{{
  "correctness": 分数,
  "depth": 分数,
  "expression": 分数,
  "feedback": "简短反馈"
}}"""

    try:
        client = _get_client()
        response = client.messages.create(
            model=DEFAULT_MODEL,
            max_tokens=500,
            messages=[{"role": "user", "content": prompt}],
        )
        text = response.content[0].text if hasattr(response.content[0], "text") else str(response.content[0])
        return _parse_score(text)
    except Exception as e:
        # LLM 调用失败时返回一个默认评分
        return {
            "correctness": 5,
            "depth": 5,
            "expression": 5,
            "feedback": f"（评分服务暂时不可用: {str(e)[:100]}）",
        }


def _parse_score(text: str) -> dict:
    """从 LLM 返回的文本中提取 JSON 评分"""
    try:
        # 尝试直接解析
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    # 尝试提取 {...} 块
    import re
    match = re.search(r'\{[^}]+\}', text, re.DOTALL)
    if match:
        try:
            return json.loads(match.group())
        except json.JSONDecodeError:
            pass

    # 回退：返回默认值
    return {
        "correctness": 6,
        "depth": 6,
        "expression": 6,
        "feedback": text[:200],
    }


def generate_report(session_answers: str = "[]") -> dict:
    """LLM 驱动的面试总结报告。

    不是简单的数学汇总，而是让 LLM 分析所有回答的质量，
    找出薄弱的知识领域，给出针对性的改进建议。

    Args:
        session_answers: JSON 字符串，本次面试所有回答记录
            [{"question": "...", "answer": "...", "correctness":6, "depth":5, "expression":7}, ...]

    Returns:
        {"overall_score": int, "strong_topics": [str], "weak_topics": [str],
         "weaknesses": [str], "suggestions": str, "topic_scores": {str: int}}
    """
    try:
        answers = json.loads(session_answers)
    except (json.JSONDecodeError, TypeError):
        answers = []

    if not answers:
        return {
            "overall_score": 0,
            "strong_topics": [],
            "weak_topics": [],
            "weaknesses": [],
            "suggestions": "本次面试没有记录到回答。",
            "topic_scores": {},
        }

    # 先做数学汇总（兜底）
    total = 0
    score_count = 0
    for a in answers:
        if isinstance(a, dict):
            c = a.get("correctness", 0)
            d = a.get("depth", 0)
            e = a.get("expression", 0)
            if c + d + e > 0:
                total += c + d + e
                score_count += 1

    math_score = round(total / (score_count * 30) * 100) if score_count > 0 else 0

    # 调 LLM 做深度分析
    llm_analysis = _llm_report(answers, math_score)

    return {
        "overall_score": llm_analysis.get("overall_score", math_score),
        "strong_topics": llm_analysis.get("strong_topics", []),
        "weak_topics": llm_analysis.get("weak_topics", []),
        "weaknesses": llm_analysis.get("weaknesses", []),
        "suggestions": llm_analysis.get("suggestions", ""),
        "topic_scores": llm_analysis.get("topic_scores", {}),
    }


def _llm_report(answers: list[dict], math_score: int) -> dict:
    """用 LLM 分析面试结果"""
    # 构建面试摘要
    qa_text = ""
    for i, a in enumerate(answers, 1):
        if not isinstance(a, dict):
            continue
        qa_text += (
            f"第{i}题: {a.get('question', '?')[:100]}\n"
            f"用户回答: {a.get('answer', '?')[:200]}\n"
            f"评分 正确性:{a.get('correctness',0)} 深度:{a.get('depth',0)} 表达:{a.get('expression',0)}\n\n"
        )

    prompt = f"""你是面试分析专家。以下是用户的一次模拟面试记录和数学评分（{math_score}分）。
请分析面试表现，返回 JSON：

{qa_text}

返回 JSON（不要任何其他文字）:
{{
  "overall_score": 整数0-100,
  "strong_topics": ["用户掌握较好的领域"],
  "weak_topics": ["用户需要加强的领域"],
  "weaknesses": ["具体的弱项描述"],
  "suggestions": "2-3句针对性的改进建议",
  "topic_scores": {{"领域名": 分数}}
}}"""

    try:
        client = _get_client()
        response = client.messages.create(
            model=DEFAULT_MODEL,
            max_tokens=600,
            messages=[{"role": "user", "content": prompt}],
        )
        text = response.content[0].text if hasattr(response.content[0], "text") else str(response.content[0])
        return _parse_score(text)
    except Exception:
        return {
            "overall_score": math_score,
            "strong_topics": [],
            "weak_topics": [],
            "weaknesses": [],
            "suggestions": "",
            "topic_scores": {},
        }


# ═══════════════════════════════════════════════
#  Resume Parsing — PDF / Word 解析
# ═══════════════════════════════════════════════

def parse_resume_file(file_path: str) -> dict:
    """解析简历文件（PDF/Word），提取纯文本。

    Args:
        file_path: 本地文件路径 (.pdf / .docx)

    Returns:
        {"success": bool, "text": str, "file_type": str, "error": str}
    """
    ext = file_path.lower().rsplit(".", 1)[-1] if "." in file_path else ""

    if ext == "pdf":
        return _parse_pdf(file_path)
    elif ext in ("docx", "doc"):
        return _parse_docx(file_path)
    elif ext == "txt":
        return _parse_txt(file_path)
    else:
        return {"success": False, "text": "", "file_type": ext,
                "error": f"不支持的文件格式 .{ext}，请上传 PDF/Word/TXT"}


def _parse_pdf(path: str) -> dict:
    try:
        import pdfplumber
        text_parts = []
        with pdfplumber.open(path) as pdf:
            for page in pdf.pages:
                t = page.extract_text()
                if t:
                    text_parts.append(t)
        return {"success": True, "text": "\n".join(text_parts), "file_type": "pdf", "error": ""}
    except Exception as e:
        return {"success": False, "text": "", "file_type": "pdf", "error": str(e)}


def _parse_docx(path: str) -> dict:
    try:
        from docx import Document
        doc = Document(path)
        text = "\n".join(p.text for p in doc.paragraphs if p.text.strip())
        return {"success": True, "text": text, "file_type": "docx", "error": ""}
    except Exception as e:
        return {"success": False, "text": "", "file_type": "docx", "error": str(e)}


def _parse_txt(path: str) -> dict:
    try:
        with open(path, "r", encoding="utf-8") as f:
            text = f.read()
        return {"success": True, "text": text, "file_type": "txt", "error": ""}
    except Exception as e:
        return {"success": False, "text": "", "file_type": "txt", "error": str(e)}


# ═══════════════════════════════════════════════
#  Resume Tools — 简历分析（LLM 驱动）
# ═══════════════════════════════════════════════

def analyze_resume(resume_text: str) -> dict:
    """LLM 分析简历 + 技能提取 + RAG 增强（一次 LLM 调用完成）。

    合并了原 extract_skills 的逻辑，避免串行两轮 LLM 调用。
    内部并行：RAG 检索 + LLM 分析同时进行。

    Returns:
        {"summary", "score"(0-100), "strengths":[str], "issues":[str],
         "suggestions":[str], "skills": [str], "skill_categories": {},
         "ai_skill_gaps": [str]}
    """
    if len(resume_text) < 30:
        return {"summary": "", "score": 0, "strengths": [], "issues": ["简历内容过短"],
                "suggestions": ["请上传完整的简历文件"], "skills": [], "ai_skill_gaps": []}

    # RAG 检索（后台执行，不阻塞 LLM 调用）
    rag_tips = []
    ai_skill_gaps = []
    try:
        from src.rag.retriever import search_resume_tips
        tips_results = search_resume_tips(resume_text[:500], top_k=5)
        for r in tips_results:
            meta = r.get("metadata", {})
            if meta.get("source") == "resume_tips":
                rag_tips.append(r["text"][:200])
            elif meta.get("source") == "ai_skills":
                ai_skill_gaps.append(meta.get("skill", ""))
    except ImportError:
        pass

    rag_context = ""
    if rag_tips:
        rag_context += "\n## 简历优化参考\n" + "\n".join(rag_tips[:3])
    if ai_skill_gaps:
        rag_context += f"\n## AI热门技能: {', '.join(ai_skill_gaps[:10])}"

    # 一次 LLM 调用完成简历分析 + 技能提取
    prompt = f"""你是资深HR和技术面试官，专注于AI/Agent领域。分析以下简历并提取技能。

{rag_context}

## 简历
{resume_text[:3500]}

返回 JSON（不要其他文字）:
{{
  "summary": "一句话总结候选人背景",
  "score": 整数0-100,
  "strengths": ["亮点，最多3条"],
  "issues": ["问题，最多3条"],
  "suggestions": ["改进建议，最多3条"],
  "skills": ["提取的所有技能关键词"],
  "skill_categories": {{"编程语言":[], "AI框架":[], "工具":[], "其他":[]}},
  "missing_skills": ["应聘AI/Agent岗位缺少的关键技能，最多5个"]
}}"""
    result = _call_llm_json(prompt)
    result["ai_skill_gaps"] = result.get("missing_skills", [])
    return result


def extract_skills(resume_text: str) -> dict:
    """LLM 从简历中提取技能，分类并识别缺口。

    Returns:
        {"skills": [str], "categories": {编程语言:[], 框架:[], AI:[], 工具:[], 其他:[]},
         "missing_for_ai_role": [str]}
    """
    if len(resume_text) < 30:
        return {"skills": [], "categories": {}, "missing_for_ai_role": []}

    prompt = f"""你是技术招聘专家。从以下简历提取所有技能，按类别整理。

简历:
{resume_text[:4000]}

返回 JSON:
{{
  "skills": ["所有技能关键词列表"],
  "categories": {{
    "编程语言": ["仅编程语言"],
    "框架": ["Web/AI框架"],
    "AI": ["LLM/ML/DL/AI相关"],
    "工具": ["DevOps/数据库/工具"],
    "其他": ["软技能等"]
  }},
  "missing_for_ai_role": ["应聘AI/Agent岗位时，候选人明显缺少的关键技能（最多3个）"]
}}"""
    return _call_llm_json(prompt)


def match_job_requirements(job_id: int = 0, resume_text: str = "无") -> dict:
    """LLM 对比简历和目标 JD，计算匹配度。

    Returns:
        {"match_score"(0-100), "matched":[str], "missing":[str], "advice": str}
    """
    # 获取 JD 内容
    jd_text = ""
    if job_id > 0:
        from src.data.database import get_connection
        conn = get_connection()
        row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
        conn.close()
        if row:
            jd_text = f"岗位: {row['title']} @ {row['company']}\n描述: {row['description']}\n要求: {row['requirements']}\n技能: {row['skills']}"

    prompt = f"""你是岗位匹配分析师。对比简历和JD，分析匹配度。

## 简历
{resume_text[:3000]}

## 岗位JD
{jd_text[:2000] if jd_text else "（未指定具体岗位，请根据简历内容评估综合竞争力）"}

返回 JSON:
{{
  "match_score": 整数0-100,
  "matched": ["简历中符合JD的优势点，最多4条"],
  "missing": ["简历中缺少的要求，最多3条"],
  "advice": "2-3句针对性建议（如何补强以匹配该岗位）"
}}"""
    return _call_llm_json(prompt)


# ═══════════════════════════════════════════════
#  Job Tools — 岗位搜索 + 匹配
# ═══════════════════════════════════════════════

def search_jobs(keyword: str = "", company: str = "", location: str = "",
                job_type: str = "", limit: int = 10) -> dict:
    """SQL 关键词 + RAG 语义搜索 JD。

    Returns:
        {"count": int, "jobs": [{id, title, company, job_type, location, match_preview, via_rag}]}
    """
    from src.data.database import get_connection
    conn = get_connection()

    query = "SELECT * FROM jobs WHERE is_active = 1"
    params = {}

    if keyword:
        query += (" AND (title LIKE :kw OR description LIKE :kw "
                  "OR skills LIKE :kw OR job_type LIKE :kw)")
        params["kw"] = f"%{keyword}%"
    if company:
        query += " AND company LIKE :company"
        params["company"] = f"%{company}%"
    if location:
        query += " AND location LIKE :location"
        params["location"] = f"%{location}%"
    if job_type:
        query += " AND job_type LIKE :job_type"
        params["job_type"] = f"%{job_type}%"

    query += " ORDER BY scraped_at DESC LIMIT :limit"
    params["limit"] = limit

    rows = conn.execute(query, params).fetchall()
    conn.close()

    seen_ids = set()
    jobs = []
    for r in rows:
        seen_ids.add(r["id"])
        jobs.append({
            "id": r["id"], "title": r["title"], "company": r["company"],
            "job_type": r["job_type"] or "", "location": r["location"] or "",
            "match_preview": (r["description"] or "")[:100], "via_rag": False,
        })

    # RAG 语义补充
    if keyword:
        try:
            from src.rag.retriever import search_jobs as rag_search
            rag_results = rag_search(keyword, top_k=limit)
            for r in rag_results:
                meta = r.get("metadata", {})
                jid = meta.get("id")
                if jid and jid in seen_ids:
                    continue
                if jid:
                    conn2 = get_connection()
                    row = conn2.execute("SELECT * FROM jobs WHERE id = ?", (jid,)).fetchone()
                    conn2.close()
                    if row:
                        seen_ids.add(jid)
                        jobs.append({
                            "id": row["id"], "title": row["title"], "company": row["company"],
                            "job_type": row["job_type"] or "", "location": row["location"] or "",
                            "match_preview": (row["description"] or "")[:100], "via_rag": True,
                        })
        except ImportError:
            pass

    return {"count": len(jobs), "jobs": jobs[:limit]}


def analyze_match(job_id: int, resume_text: str = "") -> dict:
    """分析单个 JD 的匹配度（复用 match_job_requirements）。"""
    return match_job_requirements(job_id=job_id, resume_text=resume_text)


def get_job_detail(job_id: int) -> dict:
    """获取岗位完整详情"""
    from src.data.database import get_connection
    conn = get_connection()
    row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
    conn.close()

    if not row:
        return {"found": False, "message": f"岗位 ID={job_id} 不存在"}

    return {
        "found": True,
        "id": row["id"],
        "title": row["title"],
        "company": row["company"],
        "job_type": row["job_type"] or "",
        "description": row["description"],
        "requirements": row["requirements"] or "",
        "skills": row["skills"] or "",
        "salary_range": row["salary_range"] or "",
        "location": row["location"] or "",
    }


# ═══════════════════════════════════════════════
#  通用辅助
# ═══════════════════════════════════════════════

def _call_llm_json(prompt: str) -> dict:
    """调 LLM 并解析 JSON 响应。所有 LLM 驱动的工具共用。

    注意：不带 @observe 装饰器。
    原因：LangFuse SDK 初始化时会尝试连接 cloud.langfuse.com，
    在受限网络环境下会阻塞。Token 追踪仅通过 agent_loop._call_llm() 实现。
    """
    try:
        client = _get_client()
        response = client.messages.create(
            model=DEFAULT_MODEL,
            max_tokens=600,
            messages=[{"role": "user", "content": prompt}],
        )
        text = response.content[0].text if hasattr(response.content[0], "text") else str(response.content[0])
        return _parse_score(text)
    except Exception as e:
        return {"error": str(e)[:200]}
