"""练习核心逻辑（从 apex-ui Streamlit 解耦）。

v5.1 集成 apex-math-formula：所有 LaTeX 公式先经过标准化和验证，
确保格式统一，避免渲染乱码。
"""

from __future__ import annotations

import re
from typing import Any

from apex_db import Database

from .util import safe_call

_STRIP_RE = re.compile(r"[\s$\\]")
_FULLWIDTH = str.maketrans("\uff08\uff09\uff0c\uff1b\uff1a\uff5b\uff5d", "(),;:{}")
_CJK_RE = re.compile(r"[\u4e00-\u9fff]")
_INF_MAP = (("\\infty", "\u221e"), ("+\u221e", "\u221e"), ("inf", "\u221e"), ("oo", "\u221e"))
_LATEX_RE = re.compile(r"\$[^$]+\$")

# 中文标点分隔符：用于从 answer 中提取纯答案
_BOUNDARY_CHARS = "\uff0c\u3002\uff1b\uff0e\uff08\n"


def _normalize_formula(text: str) -> str:
    """标准化 LaTeX 公式（使用 apex-math-formula）。
    
    失败时返回原始文本，不影响核心功能。
    """
    try:
        from apex_math_formula import normalize_latex
        return normalize_latex(text or "")
    except Exception:  # noqa: BLE001
        return text or ""


def _validate_formula(text: str) -> bool:
    """验证 LaTeX 公式是否合法。"""
    try:
        from apex_math_formula import validate_latex
        return bool(validate_latex(text or ""))
    except Exception:  # noqa: BLE001
        return True  # 验证失败时默认通过，避免误判


def _strip_math(text: str) -> str:
    return _normalize_formula((text or "").replace("$", "").strip())


def _normalize_text(text: str) -> str:
    normalized = _normalize_formula(text or "")
    return _STRIP_RE.sub("", normalized.translate(_FULLWIDTH)).lower()


def _norm_compare(text: str) -> str:
    s = _normalize_formula(text or "").strip().translate(_FULLWIDTH)
    for a, b in _INF_MAP:
        s = s.replace(a, b)
    return _STRIP_RE.sub("", s).lower()


_MATH_OP_RE = re.compile(r"[0-9=+\-*/^()<>]")


def _looks_algebraic(text: str) -> bool:
    """判断文本是否像可代数校验的表达式（而非自然语言）。

    apex-math 的解析器会把中文逐字当作符号相乘，导致散文被误判，
    先在这里过滤。（原 apex-socrates.looks_algebraic，包已裁撤，逻辑内联。）
    """
    text = (text or "").strip()
    if not text:
        return False
    has_math = bool(_MATH_OP_RE.search(text))
    if len(_CJK_RE.findall(text)) >= 2 and not has_math:
        return False
    return has_math or bool(re.search(r"[A-Za-z]", text))


def _judgeable_algebraic(text: str) -> bool:
    return ("{" not in text and "}" not in text
            and not _CJK_RE.search(text or "") and _looks_algebraic(text))


def _as_set(text: str) -> frozenset | None:
    s = _normalize_formula(text or "").strip().replace("\\{", "{").replace("\\}", "}")
    s = s.replace("\\,", ",").replace(" ", "")
    if not (s.startswith("{") and s.endswith("}")):
        return None
    inner = s[1:-1]
    if not inner:
        return frozenset()
    elems = set()
    for raw in inner.split(","):
        raw = raw.strip()
        if not raw:
            continue
        try:
            from apex_math import parse_expression
            elems.add(str(parse_expression(raw)))
        except Exception:  # noqa: BLE001
            elems.add(_normalize_text(raw))
    return frozenset(elems)


def _extract_core_answer(standard: str) -> str:
    """从包含解释文字的 DB answer 中取出纯数学答案。

    策略：
    1. 含 LaTeX 且 LaTeX 在分隔符之前 → 取第一个 $...$ 内容
    2. 含 LaTeX 但 LaTeX 在分隔符之后（如"奇函数，在 $R$ 上递增"）→ 取分隔符前文本
    3. 无 LaTeX → 取第一个分隔符前的文本
    4. 兜底返回原始 standard
    """
    s = (standard or "").strip()
    m = _LATEX_RE.search(s)
    if m:
        # 过滤掉不存在的分隔符位置（-1），只取实际找到的分隔符的最小位置
        delim_positions = [s.find(d) for d in _BOUNDARY_CHARS if s.find(d) > 0]
        delim_pos = min(delim_positions) if delim_positions else 100000
        if m.start() < delim_pos:
            return m.group()[1:-1].strip()
        if delim_pos < 100000:
            return s[:delim_pos].strip()
        return m.group()[1:-1].strip()
    for delim in _BOUNDARY_CHARS:
        idx = s.find(delim)
        if idx > 0:
            return s[:idx].strip()
    return s


# ── "如图"缺图过滤 ────────────────────────────────────────────────
# 题干说"如图/如右图/如下图"但没有配图的题，学生根本没法做——从练习/速练/
# 考试候选池整体排除（配图上传后自动回归）。管理员在题库管理页有"缺图题"
# 清单可逐题补图。
_FIGURE_KEYWORDS = ("如图", "如右图", "如下图", "如上图", "见图", "图中", "如图所示")


def figure_filter_sql(alias: str = "") -> str:
    """返回排除"说了如图却没图"题目的 AND 子句（无参数，直接拼接）。

    alias 为 questions 表别名（如 "q."），无别名传空串。
    question_figures 在主库；学生连接经 ATTACH 未限定名解析可达。
    """
    col = f"{alias}content"
    like = " OR ".join(f"{col} LIKE '%{kw}%'" for kw in _FIGURE_KEYWORDS)
    return (f" AND NOT (({like}) AND {alias}id NOT IN "
            f"(SELECT question_id FROM question_figures))")


# ── 选择题（单选/多选）支持 ──────────────────────────────────────
_CHOICE_TYPES = {"single_choice", "multi_choice"}
_CHOICE_LETTER_RE = re.compile(r"[A-Z]")


def parse_options(raw: Any) -> list[dict[str, str]]:
    """把 questions.options 的 JSON 文本解析为 [{key,text}] 列表；坏数据返回空列表。"""
    if isinstance(raw, list):
        items = raw
    else:
        try:
            import json
            items = json.loads(raw or "[]")
        except Exception:  # noqa: BLE001
            return []
    out: list[dict[str, str]] = []
    if not isinstance(items, list):
        return out
    for i, item in enumerate(items):
        if isinstance(item, dict) and item.get("text") is not None:
            key = str(item.get("key") or chr(ord("A") + i)).strip().upper()[:1]
            out.append({"key": key or chr(ord("A") + i), "text": str(item["text"])})
        elif isinstance(item, str):
            out.append({"key": chr(ord("A") + i), "text": item})
    return out


def _choice_letters(text: str) -> str:
    """从作答文本提取选项字母集合（排序去重），"b, a" → "AB"。"""
    return "".join(sorted(set(_CHOICE_LETTER_RE.findall((text or "").upper()))))


def _check_choice_answer(question: Any, user_answer: str) -> dict[str, Any]:
    """选择题判分：单选精确匹配；多选全对/漏选（partial）/错选。"""
    standard = _choice_letters(question.answer or "")
    user = _choice_letters(user_answer)
    result: dict[str, Any] = {
        "correct": None, "verdict": "无法本地判定", "error_type": "",
        "detail": "", "suggestions": [], "standard_answer": standard,
        "question_type": question.question_type,
    }
    if not standard:
        # 题目数据缺正确选项，如实报告而非误判
        result["verdict"] = "本题缺少标准选项，无法判定"
        return result
    if not user:
        result["verdict"] = "未作答"
        return result
    if user == standard:
        result["correct"] = True
        result["verdict"] = "答案正确"
        return result
    result["correct"] = False
    if question.question_type == "multi_choice":
        if set(user) < set(standard):
            result["verdict"] = f"漏选：正确答案是 {standard}，你选了 {user}（按高考规则可得部分分）"
            result["error_type"] = "漏选"
            result["partial"] = True
        else:
            result["verdict"] = f"有错选：正确答案是 {standard}，你选了 {user}"
            result["error_type"] = "错选"
    else:
        result["verdict"] = f"答案有误：正确答案是 {standard}，你选了 {user}"
        result["error_type"] = "选择错误"
    result["detail"] = f"正确选项：{standard}"
    return result


def _exclude_ids(exclude: Any) -> list[int]:
    if exclude is None:
        return []
    if isinstance(exclude, int):
        return [exclude]
    out: list[int] = []
    for x in exclude:
        try:
            out.append(int(x))
        except (TypeError, ValueError):
            continue
    return out


def _pick_random(db: Database, *, where: str = "", params: tuple = (), exclude: Any = None) -> int | None:
    ex = _exclude_ids(exclude)
    clauses = [c for c in [where] if c]
    if ex:
        clauses.append(f"id NOT IN ({','.join('?' * len(ex))})")
    clauses.append("parent_id IS NULL")

    # 年级过滤：高一二不出还没学到的内容（按当前登录用户的学习阶段）
    from apex_web.core.grade import grade_filter_sql
    grade_clause, grade_params = grade_filter_sql()

    sql = "SELECT id FROM questions"
    if clauses:
        sql += " WHERE " + " AND ".join(clauses) + grade_clause + figure_filter_sql()
    sql += " ORDER BY RANDOM() LIMIT 1"
    rows = safe_call(lambda: db.query_all(sql, (*params, *ex, *grade_params)), [])
    return int(rows[0]["id"]) if rows else None


def _question_card_data(q: Any, db: Database | None = None) -> dict[str, Any]:
    """题卡数据。

    配图策略（v5.1 重设）：自动画图（matplotlib 启发式解析题干）符号标注经常跑偏，
    错图比无图更误导学生，已整体弃用。改为管理员在「题库管理」为题目上传的精确配图
    （question_figures 表），有则置 has_figure，前端经 /api/questions/{id}/figure 展示。
    """
    if q is None:
        return None
    card = {
        "id": q.id,
        "content": q.content,
        "answer": q.answer,
        "difficulty": float(q.difficulty or 0.5),
        "difficulty_stars": "\u2605" * max(1, min(5, round((q.difficulty or 0.5) * 5))),
        "category": q.category,
        "sub_category": q.sub_category,
        "question_type": getattr(q, "question_type", "fill") or "fill",
        "options": parse_options(getattr(q, "options", "[]")),
        "has_figure": False,
    }
    if db is not None:
        card["has_figure"] = safe_call(
            lambda: db.query_one(
                "SELECT question_id FROM question_figures WHERE question_id=?", (q.id,)
            ) is not None,
            False,
        )
    return card


def _category_core(category: str) -> str:
    """把知识图谱风格的长分类名压成题库检索核心词。

    图谱/报告页的分类命名和题库 questions.category 不同源（如
    "立体几何与空间向量模块" vs "立体几何"），去掉修饰后再做 LIKE 匹配。
    """
    s = (category or "").strip()
    for suffix in ("模块", "专题", "部分", "篇"):
        s = s.removesuffix(suffix)
    # 取"与"前主干（"立体几何与空间向量"→"立体几何"）；短名如"函数与导数"保持原样
    if "与" in s and len(s) > 5:
        s = s.split("与", 1)[0]
    return s or (category or "")


def practice_data(db: Database, mode: str = "random", *,
                  category: str | None = None, sub_category: str | None = None,
                  qid: int | None = None,
                  exclude: Any = None) -> dict[str, Any]:
    from apex_db.crud import memory as memory_crud
    from apex_db.crud import questions as questions_crud

    _MODE_ALIAS = {"weak": "mistakes", "due": "fsrs", "mistake": "mistakes", "daily": "fsrs", "smart": "adaptive"}
    mode = _MODE_ALIAS.get(mode, mode)
    _DATA_MODES = {"random", "new", "special", "mistakes", "fsrs", "adaptive", "vague_challenge"}
    if mode not in _DATA_MODES:
        mode = "random"

    remaining = safe_call(lambda: questions_crud.count_all(db), 0)
    chosen = None

    if qid is not None:
        chosen = int(qid)
        remaining = 1
    elif mode == "fsrs":
        due = safe_call(lambda: memory_crud.due_questions(db, limit=1), [])
        chosen = due[0].question_id if due else None
        remaining = safe_call(lambda: memory_crud.count_due(db), 0)
    elif mode == "mistakes":
        mids = [m for m in safe_call(lambda: __import__("apex_mistakes").mistake_question_ids(db), [])
                if m not in _exclude_ids(exclude)]
        chosen = mids[0] if mids else None
        remaining = len(mids)
    elif mode == "new":
        chosen = _pick_random(
            db, where="id NOT IN (SELECT DISTINCT question_id FROM attempts)", exclude=exclude)
        remaining = safe_call(lambda: db.query_all(
            "SELECT COUNT(*) AS c FROM questions WHERE id NOT IN "
            "(SELECT DISTINCT question_id FROM attempts)")[0]["c"], 0)
    elif mode == "adaptive":
        # v5.3: 自适应模式 — 动态难度窗口 + 渐进式坡度
        def _adaptive_pick() -> int | None:
            try:
                from apex_adaptive import AdaptiveEngine
                engine = AdaptiveEngine(db)
                rec_diff = engine.recommended_difficulty()
                
                # v5.3: 动态调整难度窗口
                # 根据最近 5 题正确率自适应缩放窗口
                recent_attempts = safe_call(
                    lambda: db.query_all(
                        "SELECT is_correct FROM attempts ORDER BY created_at DESC LIMIT 5",
                        (),
                    ), [],
                )
                if recent_attempts:
                    recent_acc = sum(r["is_correct"] for r in recent_attempts) / len(recent_attempts)
                    if recent_acc >= 0.8:
                        # 正确率高，扩大向上窗口（挑战）
                        window_low, window_high = 0.10, 0.25
                    elif recent_acc <= 0.4:
                        # 正确率低，缩小窗口并偏向下（巩固）
                        window_low, window_high = 0.08, 0.08
                    else:
                        # 正常窗口
                        window_low, window_high = 0.15, 0.15
                else:
                    window_low, window_high = 0.15, 0.15
                
                min_diff = max(0.1, rec_diff - window_low)
                max_diff = min(1.0, rec_diff + window_high)
                ex = _exclude_ids(exclude)
                from apex_web.core.grade import grade_filter_sql
                g_clause, g_params = grade_filter_sql()
                clauses = ["difficulty >= ?", "difficulty <= ?"]
                params = [min_diff, max_diff]
                if ex:
                    clauses.append(f"id NOT IN ({','.join('?' * len(ex))})")
                    params.extend(ex)
                sql = (f"SELECT id FROM questions WHERE {' AND '.join(clauses)}{g_clause}"
                       f"{figure_filter_sql()} ORDER BY RANDOM() LIMIT 1")
                rows = db.query_all(sql, (*params, *g_params))
                if rows:
                    return int(rows[0]["id"])
                # 范围内没题，退化为中等难度而非纯随机
                mid_low = max(0.1, rec_diff - 0.25)
                mid_high = min(1.0, rec_diff + 0.25)
                rows2 = db.query_all(
                    f"SELECT id FROM questions WHERE difficulty >= ? AND difficulty <= ?"
                    f"{' AND id NOT IN (' + ','.join('?' * len(ex)) + ')' if ex else ''}"
                    f"{g_clause}{figure_filter_sql()} ORDER BY RANDOM() LIMIT 1",
                    (mid_low, mid_high, *ex, *g_params),
                )
                if rows2:
                    return int(rows2[0]["id"])
                return _pick_random(db, exclude=exclude)
            except Exception:  # noqa: BLE001
                return _pick_random(db, exclude=exclude)
        chosen = safe_call(_adaptive_pick, None)
        remaining = safe_call(lambda: questions_crud.count_all(db), 0)
    elif mode == "special" and (category or sub_category):
        # 精确匹配 → LIKE 兜底：知识图谱/报告页的分类名和题库 category 命名不完全一致
        # （如"立体几何与空间向量模块" vs "立体几何"），此前不匹配会静默漏到随机题，
        # "去练习"点进来出的是别的分类 —— 现在模糊匹配，仍无题则如实返回空。
        # v5.5：支持 sub_category 小模块细分——知识图谱按知识点而非大模块出题。
        chosen = None
        if sub_category:
            sub_like = f"%{sub_category.strip()}%"
            where = "(sub_category LIKE ? OR content LIKE ?)"
            params: tuple = (sub_like, sub_like)
            if category:
                like_cat = f"%{_category_core(category)}%"
                where = ("((sub_category LIKE ? OR content LIKE ?) AND "
                         "(category = ? OR category LIKE ?))")
                params = (sub_like, sub_like, category, like_cat)
            chosen = _pick_random(db, where=where, params=params, exclude=exclude)
            remaining = safe_call(lambda: db.query_all(
                f"SELECT COUNT(*) AS c FROM questions WHERE {where}{figure_filter_sql()}",
                params)[0]["c"], 0)
            if chosen is None:
                target = sub_category if not category else f"{category} · {sub_category}"
                return {"mode": mode, "question": None, "remaining": 0, "fallback": False,
                        "empty_reason": f"「{target}」小模块下暂时没有题目",
                        "empty_category": category or "", "empty_sub_category": sub_category}
        if chosen is None and category:
            chosen = _pick_random(db, where="category = ?", params=(category,), exclude=exclude)
        if chosen is None and category:
            like = f"%{_category_core(category)}%"
            chosen = _pick_random(
                db, where="(category LIKE ? OR sub_category LIKE ?)",
                params=(like, like), exclude=exclude)
        if category:
            remaining = safe_call(lambda: db.query_all(
                "SELECT COUNT(*) AS c FROM questions WHERE (category = ? "
                f"OR category LIKE ? OR sub_category LIKE ?){figure_filter_sql()}",
                (category, f"%{_category_core(category)}%", f"%{_category_core(category)}%"))[0]["c"], 0)
        if chosen is None:
            # 该分类确实无题：直接返回空态，不再漏到随机题冒充
            return {"mode": mode, "question": None, "remaining": 0, "fallback": False,
                    "empty_reason": f"「{category}」分类下暂时没有题目",
                    "empty_category": category or "", "empty_sub_category": sub_category or ""}
    elif mode == "vague_challenge":
        chosen = _pick_random(
            db,
            where="category IN ('函数与导数', '数列', '不等式') AND difficulty >= 0.5",
            exclude=exclude
        )
        remaining = safe_call(lambda: db.query_all(
            "SELECT COUNT(*) AS c FROM questions WHERE category IN ('函数与导数', '数列', '不等式') AND difficulty >= 0.5"
        )[0]["c"], 0)
    else:
        chosen = _pick_random(db, exclude=exclude)

    fallback = False
    if chosen is None:
        # 只在尊重 exclude 的前提下兜底随机；去掉无 exclude 的二次兜底，
        # 避免"换一题"时又抽回刚排除的题。全部排除时宁可返回空。
        chosen = _pick_random(db, exclude=exclude)
        fallback = chosen is not None

    if chosen is not None:
        chosen = resolve_to_child(db, chosen)

    question = questions_crud.get(db, chosen) if chosen is not None else None
    card = _question_card_data(question, db)
    if mode == "vague_challenge" and card:
        card["true_category"] = card["category"]
        card["true_sub_category"] = card["sub_category"]
        card["category"] = "❓ 模糊分类 (归纳共性)"
        card["sub_category"] = "跨领域挑战赛"
    return {
        "mode": mode,
        "question": card,
        "remaining": remaining,
        "fallback": fallback,
    }


def generate_counterexample(question_content: str, standard_answer: str, user_answer: str) -> dict[str, str]:
    from apex_web.core.cockpit import get_airouter
    router = get_airouter()
    prompt = f"""本题：{question_content}
标准参考答案：{standard_answer}
学生提交的错误答案：{user_answer}

请生成一个针对学生答案或其思维逻辑漏洞的数学反例（Counterexample），或者是逻辑漏洞解释。
例如，给出具体的变量取值使得该式子不成立，或者指出其忽略定义域后导出的不合理状态。
请用极其凝练的一两句话指出：
1. 学生的逻辑漏洞
2. 具体的数学反例（公式用 LaTeX $...$）

请输出 JSON 格式（不要带任何额外文字）：
{{
  "loophole": "学生可能的逻辑漏洞分析",
  "counterexample": "具体的数学反例公式和代数值"
}}
"""
    try:
        result = router.free_chat(difficulty=3, message=prompt, task_type="enrich")
        reply = result.get("reply", "")
        import json, re
        match = re.search(r"\{[\s\S]*\}", reply)
        if match:
            return json.loads(match.group(0))
    except Exception:
        pass
    return {
        "loophole": "代数推导或边界判定存在漏洞",
        "counterexample": f"请代入极端值检验，或核对标准答案 {standard_answer} 进行自查。"
    }


def get_cmo_mindmap(content: str, category: str) -> str:
    from apex_web.core.cockpit import get_airouter
    router = get_airouter()
    prompt = f"""针对以下数学题目：
{content}
所属领域：{category}

请你作为一个 CMO（中国数学奥林匹克）一等奖得主，生成一个解题元认知思维导图（Mindmap）。
该思维导图要打破机械联想，指出如何从“代数计算”跃迁到“高观点构造”（例如，利用单调性构建序结构，将数列求和转化为积分逼近，或者引入势函数判定终止）。
请用清晰的文本树状结构或 Mermaid 格式画出思维导图，并配以 100 字左右的策略分析。

请使用以下结构输出（Markdown 格式）：

### 🧠 CMO 一等奖解题策略图
树状路径：
[已知条件与核心突破口连接路径]

#### 🎯 核心元认知跃迁
[精炼的思维破局点分析，说明如何打破本题的机械联想]
"""
    try:
        result = router.free_chat(difficulty=4, message=prompt, task_type="enrich")
        return result.get("reply", "CMO思维导图生成中...")
    except Exception:
        return "CMO思维导图暂不可用。"


def _build_grade_prompt(db: Database, qid: int, user_answer: str) -> dict[str, Any]:
    """构建批改 prompt 数据（可复用于流式与非流式端点）。

    返回 dict 包含:
      - need_self_review: bool (AI 不可用时)
      - prompt, system: str (AI 可用时)
      - standard_answer, reference: str
    """
    from apex_db.crud import questions as questions_crud
    from apex_db.crud import solutions as solutions_crud

    question = questions_crud.get(db, qid)
    if question is None:
        return {"ok": False, "reason": "题目不存在", "need_self_review": False}
    user = (user_answer or "").strip()
    if not user:
        return {"ok": False, "reason": "未作答", "need_self_review": False}

    standard = (question.answer or "").strip()
    sols = safe_call(lambda: solutions_crud.list_for_question(db, qid), [])
    reference = next((s.content for s in sols if s.is_optimal), sols[0].content if sols else "")

    prompt = f"""题目：{question.content}

标准答案：{standard}
{f'参考解法：{reference}' if reference else ''}

学生解答过程：
{user[:2500]}

请按高考阅卷标准批改：核对最终答案是否正确、推理步骤是否完整严谨。
只输出一个 JSON 对象：
{{"score": 0到100的整数（答案与过程全对=100，答案对过程有瑕疵=70-90，方向对答案错=30-60，方向错=0-25）,
 "is_correct": true/false（score>=60 为 true）,
 "error_type": "概念错误|公式错误|计算错误|审题错误|步骤缺失|方法错误 之一，正确则 null",
 "steps": [{{"comment": "第X步点评（公式用 LaTeX）", "ok": true/false}}],
 "summary": "总评一两句话"}}"""

    return {
        "ok": True,
        "need_self_review": False,
        "prompt": prompt,
        "system": "你是高考数学阅卷组长，严格但公正。只输出 JSON。",
        "standard_answer": standard,
        "reference": reference,
    }


def grade_solution(db: Database, qid: int, user_answer: str) -> dict[str, Any]:
    """解答题 AI 批改（同步阻塞，调用方放线程池）。

    大厂对标：拍照批改类产品的核心能力就是模型按步骤给分。走 strong 槽
    （默认外部 API 旗舰模型，离线自动降级本地 Ollama），按参考答案逐步
    核对 → {score 0-100, verdict, steps[]}。
    全部引擎不可用时返回 need_self_review=True，前端让学生对照参考答案
    自评，绝不给出瞎猜的分数。
    """
    prompt_data = _build_grade_prompt(db, qid, user_answer)
    if not prompt_data.get("ok"):
        return prompt_data

    standard = prompt_data["standard_answer"]
    reference = prompt_data["reference"]

    from .cockpit import get_airouter
    router = get_airouter()
    decision = router.decide(4, task_type="judge")
    if not decision.usable:
        return {"ok": True, "need_self_review": True, "score": None,
                "standard_answer": standard, "reference": reference,
                "reason": "AI 引擎离线，请对照参考答案自评"}

    try:
        raw, _reasoning = router._complete(  # noqa: SLF001
            decision, prompt_data["prompt"],
            system=prompt_data["system"],
            temperature=0.2, use_cache=True,
        )
    except Exception as exc:  # noqa: BLE001
        return {"ok": True, "need_self_review": True, "score": None,
                "standard_answer": standard, "reference": reference,
                "reason": f"批改失败（{exc}），请对照参考答案自评"}

    from .cockpit import _extract_json
    parsed = _extract_json(raw) or {}
    try:
        score = max(0, min(100, int(parsed.get("score"))))
    except (TypeError, ValueError):
        return {"ok": True, "need_self_review": True, "score": None,
                "standard_answer": standard, "reference": reference,
                "reason": "AI 输出无法解析，请对照参考答案自评"}
    is_correct = bool(parsed.get("is_correct", score >= 60))
    error_type = parsed.get("error_type") or None
    steps = [s for s in (parsed.get("steps") or []) if isinstance(s, dict)]
    return {
        "ok": True, "need_self_review": False,
        "score": score, "is_correct": is_correct,
        "error_type": error_type if not is_correct else None,
        "steps": steps, "summary": str(parsed.get("summary") or "").strip(),
        "standard_answer": standard, "reference": reference,
    }


def check_answer(db: Database, qid: int, user_answer: str, *, enrich_with_ai: bool = False) -> dict[str, Any]:

    """判题（纯本地规则 + SymPy，瞬时返回）。

    AI 富化（反例 + CMO 思维导图）已从判题路径剥离：同步生成会让用户等待
    20-60 秒才看到判题结果。前端应先展示判题结果，再异步请求
    GET /api/practice/question/{qid}/enrichment 获取富化内容。
    enrich_with_ai 参数仅为兼容旧调用方保留，恒不生效。
    """
    _ = enrich_with_ai
    return _check_answer_impl(db, qid, user_answer)


def _check_answer_impl(db: Database, qid: int, user_answer: str) -> dict[str, Any]:
    from apex_db.crud import questions as questions_crud
    from apex_db.crud import solutions as solutions_crud

    result: dict[str, Any] = {
        "correct": None,
        "verdict": "无法本地判定",
        "error_type": "",
        "detail": "",
        "suggestions": [],
        "standard_answer": "",
    }
    question = questions_crud.get(db, qid)
    if question is None:
        return result

    # ── 选择题走独立判分（字母集合比较，不进代数/相似度管线）──
    if getattr(question, "question_type", "fill") in _CHOICE_TYPES:
        return _check_choice_answer(question, user_answer)

    # ── 解答题：过程题不能拿"最终答案相似度"判——那只会误判。──
    # 返回 correct=None（不立即入库），由前端调 /practice/grade-solution
    # 走本地大模型按步骤批改后再记录成绩。
    if getattr(question, "question_type", "fill") == "solution":
        result["verdict"] = "解答题已提交，正在按步骤批改…"
        result["need_ai_grading"] = True
        result["standard_answer"] = (question.answer or "").strip()
        return result

    standard = (question.answer or "").strip()
    result["standard_answer"] = standard
    user = (user_answer or "").strip()
    if not user:
        result["verdict"] = "未作答"
        return result

    # ── 0) 纯答案提取 ──
    core = _extract_core_answer(standard)

    # ── 1) 精确匹配（整串 & 核心答案）──
    if _norm_compare(user) == _norm_compare(standard):
        result["correct"] = True
        result["verdict"] = "答案正确"
        return result
    if _norm_compare(user) == _norm_compare(core):
        result["correct"] = True
        result["verdict"] = "答案正确"
        result["detail"] = f"核心答案：{core}"
        return result

    # ── 2) 集合答案 ──
    user_set = _as_set(user)
    core_set = _as_set(core)
    if user_set is not None and core_set is not None:
        result["correct"] = user_set == core_set
        result["verdict"] = "集合答案正确" if result["correct"] else "集合答案有误"
        if not result["correct"]:
            result["error_type"] = "计算错误"
        else:
            result["detail"] = f"核心答案：{core}"
        return result

    # ── 3) 代数等价 ──
    if _judgeable_algebraic(user) and _judgeable_algebraic(core) and core:
        # 方法1: apex-math 原生解析
        try:
            from apex_math import are_equivalent, parse_expression
            u = parse_expression(user)
            c = parse_expression(core)
            if bool(are_equivalent(u, c)):
                result["correct"] = True
                result["verdict"] = "等价正确"
                result["detail"] = f"核心答案：{core}"
                return result
        except Exception:  # noqa: BLE001
            pass


    # ── 5) 中文条件判断答案强制归一化 ──
    # 题型：判断 P 是 Q 的什么条件（充分/必要/充要/既不）
    # 字符集重叠对短中文误判率极高，必须精确匹配
    if _is_condition_answer(user) and _is_condition_answer(core):
        norm_user = _normalize_condition(user)
        norm_core = _normalize_condition(core)
        if norm_user == norm_core:
            result["correct"] = True
            result["verdict"] = "答案正确"
            result["detail"] = f"核心答案：{core}"
            return result
        result["correct"] = False
        result["verdict"] = "答案有误"
        result["detail"] = f"正确答案：{core}"
        return result

    # ── 6) 相似度回退（仅限纯文字型答案）──
    # 数学型答案（含数字/字母/区间/比较号）绝不允许相似度判对：
    # "[1,+∞)" vs "(1,+∞)"、"x²+1" vs "x²-1" 相似度都 >0.85，但数学上完全不同。
    # 相似度只用于中文文字表述型答案（如"单调递增"vs"在R上单调递增"）。
    if _is_textual_answer(user) and _is_textual_answer(core):
        sim = _text_similarity(user, core)
        threshold = 0.95 if max(len(user), len(core)) < 6 else 0.80
        if sim >= threshold:
            result["correct"] = True
            result["verdict"] = "表述一致"
            return result
    result["correct"] = False
    result["verdict"] = "答案有误"
    result["detail"] = f"正确答案：{core}"
    return result


_MATHY_RE = re.compile(r"[0-9=<>≤≥≠±∞√∈∪∩\[\]()（）+\-*/^\\]|[a-zA-Z]")


def _is_textual_answer(text: str) -> bool:
    """是否为纯中文文字型答案（不含任何数学符号），只有这类答案才允许相似度判定。"""
    stripped = _strip_math(text or "")
    return bool(stripped) and not _MATHY_RE.search(stripped)


def _text_similarity(a: str, b: str) -> float:
    """基于序列匹配的中文文本相似度。

    使用 difflib.SequenceMatcher 做子序列匹配，对顺序和完整性敏感。
    短文本（<10字符）额外惩罚长度差异。
    """
    import difflib
    a, b = _normalize_text(a), _normalize_text(b)
    if not a or not b:
        return 0.0
    sim = difflib.SequenceMatcher(None, a, b).ratio()
    # 短文本长度差异惩罚：差 30% 以上降权
    if max(len(a), len(b)) < 10:
        len_ratio = min(len(a), len(b)) / max(len(a), len(b))
        sim *= len_ratio
    return sim

# ── 条件判断题型匹配 ──
_CONDITION_TERMS = {"充分", "必要", "充要", "既不"}
_CONDITION_ORDER = {
    "充分不必要": "充分不必要", "充分非必要": "充分不必要",
    "必要不充分": "必要不充分", "必要非充分": "必要不充分",
    "既不充分也不必要": "既不充分也不必要", "既不充分又不必要": "既不充分也不必要",
    "既不充分也不必要条件": "既不充分也不必要", "非充分非必要": "既不充分也不必要",
    "充要": "充要", "充分必要": "充要", "充分必要条件": "充要",
    "充分必要条件。": "充要", "充要条件": "充要",
    "充分不必要条件": "充分不必要", "必要不充分条件": "必要不充分",
}

def _is_condition_answer(text: str) -> bool:
    """检查是否为条件判断型答案"""
    return any(t in text for t in _CONDITION_TERMS)

def _normalize_condition(text: str) -> str:
    """将条件型答案归一化：充分不必要条件 → 充分不必要"""
    clean = _normalize_text(text.lower())
    for alias, norm in _CONDITION_ORDER.items():
        if alias in clean:
            return norm
    return clean


def _first_step(content: str) -> str:
    content = (content or "").strip()
    for sep in ("\u3002", "\uff1b", ";", "\n"):
        if sep in content:
            head = content.split(sep, 1)[0].strip()
            if head:
                return head + "\u3002"
    return content[:60] or "把已知条件逐条转化为数学表达式。"


def hint_ladder(db: Database, qid: int) -> list[dict[str, Any]]:
    from apex_db.crud import knowledge as knowledge_crud
    from apex_db.crud import questions as questions_crud
    from apex_db.crud import solutions as solutions_crud

    question = questions_crud.get(db, qid)
    if question is None:
        return []
    sols = safe_call(lambda: solutions_crud.list_for_question(db, qid), [])
    optimal = next((s for s in sols if s.is_optimal), sols[0] if sols else None)
    names = safe_call(lambda: [k.name for k in knowledge_crud.knowledge_for_question(db, qid)], [])
    kn = "\u3001".join(names) if names else (question.sub_category or question.category or "本知识点")

    ladder = [{
        "level": 1, "kind": "方向提示",
        "text": f"本题属于「{question.category} \u00b7 {question.sub_category}」，涉及知识点：{kn}。"
                f"先理清已知条件与所求目标，从这些知识点对应的定义/公式入手。",
    }]
    if optimal is not None:
        method = optimal.method_name or optimal.method_type or "通性通法"
        extra = f"提示：{optimal.notes}" if getattr(optimal, "notes", "") else "回忆该方法的标准步骤与适用条件。"
        ladder.append({"level": 2, "kind": "方法提示", "text": f"可尝试用「{method}」。{extra}"})
        ladder.append({"level": 3, "kind": "步骤提示", "text": f"关键第一步：{_first_step(optimal.content)}"})
        ladder.append({"level": 4, "kind": "完整解答",
                       "text": f"{optimal.content}\n\n**答案**：{question.answer}\n\n"
                               "点「显示答案」可看完整解法。"})
    else:
        ladder.append({"level": 2, "kind": "方法提示",
                       "text": "回忆该知识点的通性通法，先选定切入的公式或定理。"})
        ladder.append({"level": 3, "kind": "步骤提示",
                       "text": "把已知条件逐条转化为数学表达式，再向所求目标靠拢。"})
        ladder.append({"level": 4, "kind": "完整解答", "text": f"**答案**：{question.answer}"})
    return ladder


def generate_variant(db: Database, qid: int, *, count: int = 1) -> list[dict[str, Any]]:
    """生成变式题。

    优先级：
    1. AST 数值参数变异（纯本地，瞬时，零 LLM 消耗）—— 修改题目中的数值常数
    2. 靶向错因策略 local_generate（模板库兜底）

    两级均不成功时返回空列表，上层 API 再走 AI 出题。
    """
    from apex_db.crud import knowledge as knowledge_crud
    from apex_db.crud import questions as questions_crud
    from apex_variant import analyze_error_cause, local_generate, generate_ast_variants

    question = questions_crud.get(db, qid)
    if question is None:
        return []
    names = safe_call(lambda: [k.name for k in knowledge_crud.knowledge_for_question(db, qid)], [])

    # 第一级：AST 数值变异（最优，无 LLM）
    ast_results = safe_call(
        lambda: generate_ast_variants(question.content, question.answer, count=count * 2),
        [],
    )
    if ast_results:
        return ast_results[:count]

    # 第二级：模板库兜底
    def _gen() -> list[dict[str, Any]]:
        cause = analyze_error_cause(
            question.content, correct_answer=_strip_math(question.answer or ""),
            knowledge_points=names,
        )
        return [c.to_dict() for c in local_generate(cause, question.content, count)]

    return safe_call(_gen, [])


def record_attempt(db: Database, qid: int, *, is_correct: bool,
                   mistake_type: str | None = None,
                   user_answer: str = "",
                   duration_seconds: float | None = None) -> dict[str, Any]:
    from apex_db.crud import questions as questions_crud
    from apex_db.models import Attempt

    result: dict[str, Any] = {"recorded": False, "xp": 0, "is_correct": is_correct}
    question = questions_crud.get(db, qid)
    if question is None:
        return result

    # 创建作答记录（驱动学习报告图表、FSRS 调度、自适应引擎）
    try:
        from apex_db.crud import attempts as attempts_crud
        import datetime
        attempts_crud.create(db, Attempt(
            question_id=qid,
            is_correct=int(is_correct),
            user_answer=user_answer,
            duration_seconds=int(duration_seconds or 0),
            review_type="新学",
            rating="easy" if is_correct else "again",
            thought_process=mistake_type or "",
            mistake_type=mistake_type,
            created_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),
        ))
    except Exception:  # noqa: BLE001
        pass  # 记录失败不影响核心功能

    safe_call(
        lambda: __import__("apex_mistakes").mistake_question_ids(db),
        False,
    )

    def _xp() -> int:
        from apex_xp import calculate_xp, award_xp
        from apex_db.crud import gamify
        # 读取今日已获 XP 用于软上限
        daily = safe_call(lambda: gamify.get_daily(db, datetime.date.today().isoformat()), None)
        daily_xp = daily.xp_earned if daily else 0
        amount = calculate_xp(
            is_correct=is_correct, difficulty=float(question.difficulty or 0.5),
            duration_seconds=duration_seconds, daily_xp_already_earned=daily_xp,
        )
        # 写入 daily_records 表（驱动学习报告图表 + 连胜计算）
        award_xp(db, amount, questions=1)
        return amount
    result["xp"] = safe_call(_xp, 0)

    def _memory() -> dict[str, Any] | None:
        from apex_fsrs import Rating, ReviewScheduler
        rating = Rating.EASY if is_correct else Rating.AGAIN
        r = ReviewScheduler(db).schedule_review(qid, rating)
        # 间隔透明化：把 FSRS 排程结果带回给前端（"下次复习：X 天后"）
        interval = float(r.interval_days)
        next_dt = datetime.datetime.now() + datetime.timedelta(days=interval)
        return {"interval_days": interval, "next_review": next_dt.date().isoformat()}
    result["fsrs"] = safe_call(_memory, None)

    # v5.1: 更新自适应学习引擎（IRT + BKT）
    def _adaptive() -> None:
        try:
            from apex_adaptive import AdaptiveEngine
            from apex_db.crud import knowledge as knowledge_crud
            
            engine = AdaptiveEngine(db)
            # 获取题目关联的知识点
            kps = safe_call(lambda: [k.id for k in knowledge_crud.knowledge_for_question(db, qid)], [])
            engine.record_answer(
                question_difficulty=float(question.difficulty or 0.5),
                correct=is_correct,
                knowledge_ids=kps,
            )
        except Exception:  # noqa: BLE001
            pass  # 自适应引擎失败不影响核心功能
    safe_call(_adaptive, None)

    result["recorded"] = True
    return result


def resolve_to_child(db: Database, qid: int | None, *, allow_ai_generation: bool = False) -> int | None:
    """If the question is a mother question (parent_id IS NULL), return one of its child questions.
    If the question is already a child, or if anything fails, fall back to returning qid itself.

    qid=None 直接返回 None（此前会带着 None 去查库，静默返回错误结果）。

    allow_ai_generation=True 时，母题没有子题会同步调用 LLM 现场生成 3 道变式再返回其一。
    默认关闭：这是一条隐藏在"取题"里的同步 AI 路径，批量抽题（模拟考 22 题/速练 30 题）
    或练习加载时逐题阻塞几十秒完全不可接受；需要变式请走母题系统的按需生成接口。
    """
    if qid is None:
        return None
    row = db.query_one("SELECT id, parent_id, content, answer, category, difficulty FROM questions WHERE id=?", (qid,))
    if not row:
        return qid
    if row.get("parent_id") is not None:
        # Already a child question, return as is
        return qid

    # Check if there are existing child questions
    try:
        children = db.query_all("SELECT id FROM questions WHERE parent_id=?", (qid,))
    except Exception:
        children = []

    if children:
        import random
        return int(random.choice(children)["id"])

    if not allow_ai_generation:
        return qid

    # No child questions, try to generate via AI on the fly
    try:
        from apex_web.core.cockpit import get_airouter
        airouter = get_airouter()
        # Convert difficulty back to stars (approx 1 to 5)
        stars = max(1, min(5, round((row.get("difficulty") or 0.5) * 5)))
        prompt = (
            f"你是一位数学命题专家。请根据下面的【母题】，生成 3 道【数值变换】变式题。\n"
            f"要求：\n"
            f"1. 每道变式题必须与母题考查相同知识点，但数值/条件/形式有所变化\n"
            f"2. 保持相近难度（难度等级: {stars} 星）\n"
            f"3. 严格按 JSON 数组格式输出，每个元素含 content（题目）和 answer（答案）字段\n"
            f"4. 不要有多余解释，只输出 JSON\n\n"
            f"【母题】\n题目: {row['content']}\n答案: {row['answer']}\n\n"
            f"输出示例: [{{'content':'题目1','answer':'答案1'}},...]"
        )
        decision = airouter.decide(difficulty=3, message=prompt, task_type="enrich")
        reply_tuple = airouter._complete(decision, prompt, system="你是一个高考数学命题专家。", temperature=0.3)
        reply = reply_tuple[0] if reply_tuple else ""
        
        import json, re
        variants = []
        match = re.search(r'\[.*\]', reply, re.DOTALL)
        if match:
            raw = json.loads(match.group())
            for item in raw:
                if isinstance(item, dict) and item.get("content"):
                    variants.append(item)

        saved_ids = []
        for v in variants:
            db.execute(
                "INSERT INTO questions (content, answer, category, difficulty, parent_id) VALUES (?,?,?,?,?)",
                (v["content"], v.get("answer", ""), row.get("category") or "", row.get("difficulty") or 0.5, qid)
            )
            new_row = db.query_one("SELECT last_insert_rowid() as lid", ())
            if new_row:
                saved_ids.append(new_row["lid"])

        if saved_ids:
            import random
            return int(random.choice(saved_ids))
    except Exception as e:
        import logging
        logging.getLogger("apex.web").warning("Failed to dynamically generate child questions: %s", e)

    return qid


def _difficulty_stars(difficulty: float | None) -> int:
    """题库 difficulty 字段是 0.0-1.0 连续浮点数（非 1-5 整数星级），换算成星级需按此统一换算。"""
    return max(1, min(5, round((difficulty or 0.5) * 5)))


def pick_practice_questions(
    db: Database, *, count: int,
    diff_range: tuple[int, int] | None = None,
    exclude_ids: set[int] | None = None,
    pool_limit: int = 1000,
) -> list[dict[str, Any]]:
    """随机挑选 count 道题并解析为可作答的子题数据，供速练/模拟考等批量抽题场景复用。

    diff_range 按星级（1-5）过滤，而非 questions.difficulty 原始的 0.0-1.0 浮点值——
    星级换算见 _difficulty_stars，与 resolve_to_child/_question_card_data 保持同一口径。
    exclude_ids 按"母题 id"排重（候选池本身就是 parent_id IS NULL 的母题），
    调用方做跨批次排重时应传入返回项里的 mother_id 而非 id（id 是解析后的子题 id，
    层级不同，混用会导致排重失效）。
    """
    from apex_db.crud import questions as questions_crud

    exclude_ids = exclude_ids or set()

    # 年级过滤：速练/模拟考的候选池同样不出还没学的内容
    from apex_web.core.grade import grade_filter_sql
    g_clause, g_params = grade_filter_sql()
    rows = safe_call(
        lambda: db.query_all(
            "SELECT id, content, answer, category, sub_category, difficulty, question_type, options "
            f"FROM questions WHERE parent_id IS NULL{g_clause}{figure_filter_sql()} "
            "ORDER BY RANDOM() LIMIT ?",
            (*g_params, pool_limit),
        ),
        [],
    )
    if diff_range:
        dmin, dmax = diff_range
        in_range = [r for r in rows if dmin <= _difficulty_stars(r.get("difficulty")) <= dmax]
        # 该星级区间候选不足时放宽到全部难度，保证抽题不会因区间太窄而失败
        rows = in_range if len(in_range) >= count else rows

    candidates = [r for r in rows if r["id"] not in exclude_ids]
    if len(candidates) < count:
        # 排重后数量不够，放宽为全部候选（不再按 exclude_ids 过滤）
        candidates = rows

    import random
    selected = random.sample(candidates, min(count, len(candidates)))

    picked: list[dict[str, Any]] = []
    for q in selected:
        resolved_id = resolve_to_child(db, q["id"])
        child = questions_crud.get(db, resolved_id)
        if child:
            content = child.content or ""
            answer = child.answer or ""
            category = child.category or ""
            sub_category = getattr(child, "sub_category", "") or ""
            difficulty = _difficulty_stars(getattr(child, "difficulty", None))
            question_type = getattr(child, "question_type", "fill") or "fill"
            options = parse_options(getattr(child, "options", "[]"))
        else:
            content = q["content"] or ""
            answer = q["answer"] or ""
            category = q.get("category") or ""
            sub_category = q.get("sub_category") or ""
            difficulty = _difficulty_stars(q.get("difficulty"))
            question_type = q.get("question_type") or "fill"
            options = parse_options(q.get("options"))
        picked.append({
            "id": resolved_id,
            "mother_id": q["id"],
            "content": content,
            "answer": answer,
            "category": category,
            "sub_category": sub_category,
            "difficulty": difficulty,
            "difficulty_stars": "★" * difficulty + "☆" * (5 - difficulty),
            "question_type": question_type,
            "options": options,
        })
    return picked
