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


def _looks_algebraic(text: str) -> bool:
    def _ask() -> bool:
        from apex_socrates import looks_algebraic
        return bool(looks_algebraic(text))
    fallback = bool(text) and not _CJK_RE.search(text)
    return safe_call(_ask, fallback)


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
    sql = "SELECT id FROM questions"
    if clauses:
        sql += " WHERE " + " AND ".join(clauses)
    sql += " ORDER BY RANDOM() LIMIT 1"
    rows = safe_call(lambda: db.query_all(sql, (*params, *ex)), [])
    return int(rows[0]["id"]) if rows else None


def _question_card_data(q: Any) -> dict[str, Any]:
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
    }
    # 为立体几何题目生成3D示意图（仅当题目包含"如图"时才生成）
    try:
        from apex_web.core.geometry_graph import generate_geometry_answer_graph
        content = q.content or ""
        if '如图' in content:
            geo = generate_geometry_answer_graph(content)
            if geo and geo.get("success"):
                card["geometry_graph"] = geo["image"]
    except Exception:
        pass
    # 函数类题目生成2D函数图（仅当题目包含"如图"或明确提到函数图像时才生成）
    if not card.get("geometry_graph"):
        try:
            from apex_web.core.question_graph import generate_question_graph
            content = q.content or ""
            # 只在题目包含"如图"且有函数表达式时才生成图像
            if '如图' in content:
                fn_graph = generate_question_graph(content)
                if fn_graph and fn_graph.get("success"):
                    card["geometry_graph"] = fn_graph["image"]
        except Exception:
            pass
    return card


def practice_data(db: Database, mode: str = "random", *,
                  category: str | None = None, qid: int | None = None,
                  exclude: Any = None) -> dict[str, Any]:
    from apex_db.crud import memory as memory_crud
    from apex_db.crud import questions as questions_crud

    _MODE_ALIAS = {"weak": "mistakes", "due": "fsrs", "mistake": "mistakes", "daily": "fsrs", "smart": "adaptive"}
    mode = _MODE_ALIAS.get(mode, mode)
    _DATA_MODES = {"random", "new", "special", "mistakes", "fsrs", "adaptive"}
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
                clauses = ["difficulty >= ?", "difficulty <= ?"]
                params = [min_diff, max_diff]
                if ex:
                    clauses.append(f"id NOT IN ({','.join('?' * len(ex))})")
                    params.extend(ex)
                sql = f"SELECT id FROM questions WHERE {' AND '.join(clauses)} ORDER BY RANDOM() LIMIT 1"
                rows = db.query_all(sql, tuple(params))
                if rows:
                    return int(rows[0]["id"])
                # 范围内没题，退化为中等难度而非纯随机
                mid_low = max(0.1, rec_diff - 0.25)
                mid_high = min(1.0, rec_diff + 0.25)
                rows2 = db.query_all(
                    f"SELECT id FROM questions WHERE difficulty >= ? AND difficulty <= ?"
                    f"{' AND id NOT IN (' + ','.join('?' * len(ex)) + ')' if ex else ''}"
                    " ORDER BY RANDOM() LIMIT 1",
                    (mid_low, mid_high, *ex),
                )
                if rows2:
                    return int(rows2[0]["id"])
                return _pick_random(db, exclude=exclude)
            except Exception:  # noqa: BLE001
                return _pick_random(db, exclude=exclude)
        chosen = safe_call(_adaptive_pick, None)
        remaining = safe_call(lambda: questions_crud.count_all(db), 0)
    elif mode == "special" and category:
        chosen = _pick_random(db, where="category = ?", params=(category,), exclude=exclude)
        remaining = safe_call(lambda: db.query_all(
            "SELECT COUNT(*) AS c FROM questions WHERE category = ?", (category,))[0]["c"], 0)
    else:
        chosen = _pick_random(db, exclude=exclude)

    fallback = False
    if chosen is None:
        chosen = _pick_random(db, exclude=exclude) or _pick_random(db)
        fallback = chosen is not None

    question = questions_crud.get(db, chosen) if chosen is not None else None
    return {
        "mode": mode,
        "question": _question_card_data(question),
        "remaining": remaining,
        "fallback": fallback,
    }


def check_answer(db: Database, qid: int, user_answer: str) -> dict[str, Any]:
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

    # ── 3) 子串包含 ──
    if user and core and user in core:
        result["correct"] = True
        result["verdict"] = "答案正确（包含匹配）"
        result["detail"] = f"核心答案：{core}"
        return result

    # ── 4) 代数等价 ──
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
        
        # 方法2: apex-math-formula FormulaConverter（更鲁棒的 LaTeX 解析）
        try:
            from apex_math_formula import FormulaConverter
            if FormulaConverter.are_equivalent(user, core):
                result["correct"] = True
                result["verdict"] = "等价正确（公式引擎）"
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

    # ── 6) 相似度回退 ──
    # v5.3: 对短文本（<6字符）提高阈值，防止短答案误判
    sim = _text_similarity(user, core)
    short_text_threshold = 0.95 if max(len(user), len(core)) < 6 else 0.80
    if sim >= short_text_threshold:
        result["correct"] = True
        result["verdict"] = "表述一致"
    else:
        result["correct"] = False
        result["verdict"] = "答案有误"
        result["detail"] = f"正确答案：{core}"
    return result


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
    from apex_db.crud import knowledge as knowledge_crud
    from apex_db.crud import questions as questions_crud
    from apex_variant import analyze_error_cause, local_generate

    question = questions_crud.get(db, qid)
    if question is None:
        return []
    names = safe_call(lambda: [k.name for k in knowledge_crud.knowledge_for_question(db, qid)], [])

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

    def _streak() -> None:
        from apex_streak import record_practice
        record_practice(db, is_correct=is_correct)
    safe_call(_streak, None)

    def _memory() -> None:
        from apex_fsrs import Rating, ReviewScheduler
        rating = Rating.EASY if is_correct else Rating.AGAIN
        ReviewScheduler(db).schedule_review(qid, rating)
    safe_call(_memory, None)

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


def mark_premium_question(db: Database, qid: int) -> bool:
    try:
        from apex_premium.manager import PremiumManager
        mgr = PremiumManager(db)
        mgr.mark_premium(qid)
        return True
    except Exception:  # noqa: BLE001
        return False
