"""练习核心逻辑（从 apex-ui Streamlit 解耦）。

v5.1 集成 apex-math-formula：所有 LaTeX 公式先经过标准化和验证，
确保格式统一，避免渲染乱码。
"""

from __future__ import annotations

import logging
import random
import re
from typing import Any

import sympy as sp

from apex_db import Database

logger = logging.getLogger("apex.web.practice")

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
        logger.warning("公式标准化失败，回退原文：%r", text)
        return text or ""


def _validate_formula(text: str) -> bool:
    """验证 LaTeX 公式是否合法。"""
    try:
        from apex_math_formula import validate_latex
        return bool(validate_latex(text or ""))
    except Exception:  # noqa: BLE001
        logger.warning("公式验证失败，默认通过以免误判：%r", text)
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


# ── 数学答案规范化（填空判题的地基）────────────────────────────────
# 生产实测的根本矛盾：**标准答案是 LaTeX，学生打的是纯文本**。
#   标准 `$e=\dfrac{4}{5}$`  学生打 `4/5`   → 曾判错
#   标准 `$(1,+\infty)$`     学生打 `x>1`   → 曾判错
#   标准 `$a\le 0$`          学生打 `a<=0`  → 曾判错
#   标准 `$y=\pm\dfrac{4}{3}x$` 学生打 `y=±4x/3` → 曾判错
# 实测 10 个真实学生写法有 7 个被误判为错——学生做对了却被判错，
# 这是最伤产品信任的一类 bug。下面把三种表示法（LaTeX / Unicode / ASCII）
# 统一映射到同一套 ASCII 记法后再比较。
_LATEX_TO_ASCII: tuple[tuple[str, str], ...] = (
    (r"\dfrac", r"\frac"), (r"\tfrac", r"\frac"),
    (r"\leqslant", "<="), (r"\geqslant", ">="),
    (r"\leq", "<="), (r"\geq", ">="), (r"\le", "<="), (r"\ge", ">="),
    (r"\neq", "!="), (r"\ne", "!="), (r"\approx", "="),
    (r"\infty", "oo"), (r"\pm", "+-"), (r"\mp", "-+"),
    (r"\cdot", "*"), (r"\times", "*"), (r"\div", "/"),
    (r"\left", ""), (r"\right", ""), (r"\!", ""), (r"\,", ""), (r"\;", ""),
    (r"\ ", " "),
)
# 只放 1:1 的字符映射——多字符的（≤→<=、∞→oo、±→+-）必须走 replace，
# 放进 maketrans 会被截成单字符（曾把 `a≤0` 变成 `a<0`，语义直接改掉）。
_UNICODE_TO_ASCII = str.maketrans({
    "×": "*", "÷": "/", "−": "-", "－": "-", "＋": "+", "／": "/", "·": "*",
})
_FRAC_RE = re.compile(r"\\frac\s*\{([^{}]+)\}\s*\{([^{}]+)\}")
_SQRT_RE = re.compile(r"\\sqrt\s*\{([^{}]+)\}")
# 形如 `名称 = 值`：e=4/5、E(X)=4、S_n=n^2。学生通常只写值。
_NAMED_VALUE_RE = re.compile(r"^\s*([a-zA-Z][a-zA-Z0-9_]{0,6}(?:\([^)]{1,6}\))?|[a-zA-Z]_\{?\w{1,3}\}?)\s*=\s*(.+)$")


def canon_math(text: str) -> str:
    """把一个数学答案规范化成统一的 ASCII 记法（LaTeX/Unicode/纯文本同形）。

    只做**表示法**归一，绝不做数学化简——化简交给 SymPy，这里保证的是
    "同一个数学对象的三种写法长得一样"。
    """
    s = (text or "").strip()
    s = s.replace("$", " ")
    for a, b in _LATEX_TO_ASCII:
        s = s.replace(a, b)
    # \frac{a}{b} → (a)/(b)，\sqrt{x} → sqrt(x)；嵌套分数最多展开三层
    for _ in range(3):
        new = _FRAC_RE.sub(r"((\1)/(\2))", s)
        if new == s:
            break
        s = new
    s = _SQRT_RE.sub(r"sqrt(\1)", s)
    s = s.translate(_UNICODE_TO_ASCII).translate(_FULLWIDTH)
    # 多字符替换必须在 translate 之外做（见 _UNICODE_TO_ASCII 注释）
    s = (s.replace("≤", "<=").replace("≥", ">=").replace("≠", "!=")
          .replace("∞", "oo").replace("±", "+-")
          .replace("→", r"\to").replace("⇒", r"\Rightarrow")
          .replace("∈", r"\in").replace("∪", r"\cup").replace("∩", r"\cap"))
    s = re.sub(r"\s+", "", s)
    return s


def _strip_named_value(core: str, user: str) -> str:
    """标准答案是 `名称=值` 而学生只写了值时，剥掉名称前缀再比。

    典型：标准 `e=4/5`（e 是题目问的离心率），学生直接写 `4/5`——
    数学上完全正确，此前因为多了 `e=` 判错。学生自己写了 `=` 就不剥
    （那种情况要整体比，如方程解 `x=2`）。
    """
    if "=" in user:
        return core
    m = _NAMED_VALUE_RE.match(core)
    return m.group(2).strip() if m else core


# 区间 ↔ 不等式：`(1,+oo)` ≡ `x>1`、`[1,+oo)` ≡ `x>=1`、`(-oo,0]` ≡ `x<=0`
_INTERVAL_RE = re.compile(r"^([\[(])([^,]+),([^,]+)([\])])$")
_INEQ_RE = re.compile(r"^([a-zA-Z])(<=|>=|<|>)([^<>=]+)$")


def _interval_bounds(s: str) -> tuple[str, str, bool, bool] | None:
    """把区间串解析成 (下界, 上界, 下界闭, 上界闭)；不是区间返回 None。"""
    m = _INTERVAL_RE.match(s)
    if not m:
        return None
    lb, lo, hi, rb = m.group(1), m.group(2), m.group(3), m.group(4)
    return lo.strip(), hi.strip(), lb == "[", rb == "]"


def _as_interval(s: str) -> tuple[str, str, bool, bool] | None:
    """区间或单变量不等式 → 统一的区间四元组，便于互认。"""
    iv = _interval_bounds(s)
    if iv is not None:
        return iv
    m = _INEQ_RE.match(s)
    if not m:
        return None
    op, val = m.group(2), m.group(3).strip()
    if op in ("<", "<="):
        return ("-oo", val, False, op == "<=")
    return (val, "+oo", op == ">=", False)


def _interval_equal(a: str, b: str) -> bool | None:
    """两个"区间/不等式"是否表示同一集合。任一侧不是区间形态返回 None。"""
    ia, ib = _as_interval(a), _as_interval(b)
    if ia is None or ib is None:
        return None

    def _num(x: str) -> str:
        x = x.replace("+oo", "oo").replace("-oo", "-oo")
        return x.lstrip("+")
    return (_num(ia[0]) == _num(ib[0]) and _num(ia[1]) == _num(ib[1])
            and ia[2] == ib[2] and ia[3] == ib[3])


def _canon_algebraic_equal(user_c: str, core_c: str) -> bool | None:
    """规范化后的两串是否代数等价。判不了返回 None（绝不返回 False 硬判错）。

    `±` 按双分支处理：`y=±(4/3)x` 与 `y=±4x/3` 要求 + 分支与 - 分支都等价。
    """
    if not user_c or not core_c:
        return None
    if "+-" in user_c or "+-" in core_c:
        if ("+-" in user_c) != ("+-" in core_c):
            return None
        for sign in ("+", "-"):
            branch = _canon_algebraic_equal(user_c.replace("+-", sign),
                                            core_c.replace("+-", sign))
            if branch is not True:
                return branch
        return True
    # 关系式两侧分别比（`y=2x` vs `y=2*x`）；无关系符则整体比
    if user_c.count("=") == 1 and core_c.count("=") == 1:
        ul, ur = user_c.split("=")
        cl, cr = core_c.split("=")
        left = _canon_algebraic_equal(ul, cl)
        if left is not True:
            return left
        return _canon_algebraic_equal(ur, cr)
    if any(op in user_c + core_c for op in ("<", ">", "=", "!")):
        return None
    try:
        from apex_math import are_equivalent, parse_expression
        return bool(are_equivalent(parse_expression(user_c), parse_expression(core_c)))
    except Exception:  # noqa: BLE001
        return None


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
            logger.warning("数学元素解析失败，回退文本：%r", raw)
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
# 考试候选池整体排除（配图上传或自动生成后自动回归）。
# 优化：已有配图（question_figures 表有记录）的题目不应被过滤，只有真正缺图的才排除。
_FIGURE_KEYWORDS = ("如图", "如右图", "如下图", "如上图", "见图", "图中", "如图所示")


def needs_figure(content: str) -> bool:
    """题干是否引用了一幅（应当存在的）配图。

    与 figure_filter_sql 共用同一套关键词，让"排除缺图题"与"自动生成配图"对齐：
    只有说了"如图/见图/图中"的题才真正需要图——其余题目不必配图
    （用户明确要求：不是所有题都要给图像，省下免费 API 的宝贵并发额度）。
    """
    t = content or ""
    return any(kw in t for kw in _FIGURE_KEYWORDS)


def figure_filter_sql(alias: str = "") -> str:
    """出题池资格门禁 AND 子句：排除学生当下没法做的题。

    两类排除（补齐即自动回归，无需任何手工操作）：
      1. 题干说"如图/见图/图中"却没有配图的题——学生没图根本没法做；
      2. 没有标准答案的题（v8.1 纯题目导入后等待 AI 补答案）——判题、
         自评、错题本全依赖答案，无答案的题出给学生只会白做。

    alias 为 questions 表别名（如 "q."），无别名传空串。
    question_figures 在主库；学生连接经 ATTACH 未限定名解析可达。
    """
    col = f"{alias}content"
    like = " OR ".join(f"{col} LIKE '%{kw}%'" for kw in _FIGURE_KEYWORDS)
    return (f" AND NOT (({like}) AND {alias}id NOT IN "
            f"(SELECT question_id FROM question_figures))"
            f" AND TRIM(COALESCE({alias}answer, '')) != ''")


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
            logger.warning("选项 JSON 解析失败，返回空列表：%r", raw)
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


def attach_figure_fields(db: Database, items: list[dict[str, Any]], *,
                         parent_key: str | None = None) -> list[dict[str, Any]]:
    """批量给题目 dict 补配图字段：has_figure / figure_qid / figure_json。原地修改。

    - has_figure/figure_qid：一次 IN 查询 question_figures；**子题无图回落母题图**
      （变式子题共享母题配图，figure_qid 指向真正有图的那道题，前端据此取图）。
    - figure_json：恒为 None。前端交互引擎 apex-plot.js 已随 v7.0 移除且源码
      遗失，此前每次取题仍在跑正则+SymPy 识别产出无人消费的 JSON（纯白算）。
      字段保留是为了 API 形状兼容；若未来重建交互引擎再恢复识别。

    速练/模考/错题/复习等批量场景此前漏掉 has_figure，配图整体不显示——这是
    所有批量取题路径的统一出口。
    """
    if not items:
        return items
    ids: set[int] = set()
    for it in items:
        if it.get("id"):
            ids.add(int(it["id"]))
        if parent_key and it.get(parent_key):
            ids.add(int(it[parent_key]))
    have: set[int] = set()
    if ids:
        marks = ",".join("?" * len(ids))
        rows = safe_call(
            lambda: db.query_all(
                f"SELECT question_id FROM question_figures WHERE question_id IN ({marks})",
                tuple(ids),
            ),
            [],
        )
        have = {int(r["question_id"]) for r in rows}
    for it in items:
        qid = int(it.get("id") or 0)
        parent = int(it.get(parent_key) or 0) if parent_key else 0
        fig_qid = qid if qid in have else (parent if parent and parent in have else None)
        it["has_figure"] = fig_qid is not None
        it["figure_qid"] = fig_qid if fig_qid is not None else qid
        it["figure_json"] = None
    return items


def _question_card_data(q: Any, db: Database | None = None) -> dict[str, Any]:
    """题卡数据。

    配图三来源，前端按优先级展示：figure_json（交互式，题面显式方程确定性识别）
    → 静态配图文件（question_figures 表：管理员上传/auto_plot/AI 规格管线）→ 占位。
    子题无图自动回落母题配图（figure_qid 指向真正有图的那道题）。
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
        "_parent": getattr(q, "parent_id", None),
    }
    if db is not None:
        attach_figure_fields(db, [card], parent_key="_parent")
    card.pop("_parent", None)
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


# ── 专项训练：薄弱点记忆 ──────────────────────────────────────────
# "训练要记住薄弱点"：学生选大模块专项练时，不再模块内纯随机，而是按
# 小模块近期正确率加权，优先出薄弱小模块的题。纯统计口径（不动模型）：
# 数据来自学生自己的 attempts；HO-DINA 的知识点掌握度仍由 record_attempt
# 全量更新，供图谱/报告页使用——这里刻意用同一份作答事实的轻量视图，
# 避免"图谱知识点名 ↔ 题库分类名"不同源的匹配坑。

_WEAK_THRESHOLD = 0.75   # Laplace 平滑正确率低于此视为"薄弱"
_WEAK_FOCUS_PROB = 0.7   # 七成概率优先补弱，三成全模块随机保持覆盖面


def _weak_sub_stats(db: Database, category: str) -> list[dict[str, Any]]:
    """所选大模块内各小模块的近 90 天作答统计（Laplace 平滑正确率）。

    样本 < 3 次的小模块不参与判弱——一两道题定不了"薄弱"。
    """
    like = f"%{_category_core(category)}%"
    rows = safe_call(lambda: db.query_all(
        "SELECT q.sub_category AS sub, COUNT(*) AS n, SUM(a.is_correct) AS c "
        "FROM attempts a JOIN questions q ON q.id = a.question_id "
        "WHERE (q.category = ? OR q.category LIKE ?) AND q.sub_category != '' "
        "AND a.created_at >= datetime('now', '-90 days') "
        "GROUP BY q.sub_category HAVING COUNT(*) >= 3",
        (category, like)), [])
    out: list[dict[str, Any]] = []
    for r in rows:
        n, c = int(r["n"]), int(r["c"] or 0)
        out.append({"sub_category": r["sub"], "attempts": n,
                    "accuracy": round(c / n, 3),
                    "smoothed": (c + 1) / (n + 2)})
    return out


def _pick_weak_sub(db: Database, category: str, rng: Any = None) -> dict[str, Any] | None:
    """按薄弱程度加权抽一个薄弱小模块；无薄弱数据或走随机探索分支时返回 None。"""
    rng = rng or random.random
    weak = [s for s in _weak_sub_stats(db, category) if s["smoothed"] < _WEAK_THRESHOLD]
    if not weak or rng() > _WEAK_FOCUS_PROB:
        return None
    total = sum(1 - s["smoothed"] for s in weak)
    r = rng() * total
    for s in weak:
        r -= 1 - s["smoothed"]
        if r <= 0:
            return s
    return weak[-1]


def practice_modules(db: Database) -> dict[str, Any]:
    """专项训练模块清单：题库大模块 + 小模块 + 学生自己的正确率画像。

    直接从题库 questions.category/sub_category 聚合，而非知识图谱的知识点表——
    保证"列出来的模块一定有题可练"，绕开图谱与题库分类名不同源的历史坑。
    计数用出题池口径（缺图/缺答案/超纲题不计入），学生看到多少就真能练多少。
    """
    from apex_web.core.grade import grade_filter_sql

    gate = figure_filter_sql()
    g_clause, g_params = safe_call(grade_filter_sql, ("", ()))
    cats = safe_call(lambda: db.query_all(
        f"SELECT category, COUNT(*) AS total FROM questions "
        f"WHERE category != ''{g_clause}{gate} GROUP BY category ORDER BY total DESC",
        tuple(g_params)), [])
    stats = {r["category"]: (int(r["n"]), int(r["c"] or 0)) for r in safe_call(
        lambda: db.query_all(
            "SELECT q.category AS category, COUNT(*) AS n, SUM(a.is_correct) AS c "
            "FROM attempts a JOIN questions q ON q.id = a.question_id "
            "WHERE q.category != '' AND a.created_at >= datetime('now', '-90 days') "
            "GROUP BY q.category"), [])}
    modules: list[dict[str, Any]] = []
    for r in cats:
        cat = r["category"]
        subs = safe_call(lambda c=cat: db.query_all(
            f"SELECT sub_category, COUNT(*) AS total FROM questions "
            f"WHERE category = ? AND sub_category != ''{g_clause}{gate} "
            "GROUP BY sub_category ORDER BY total DESC LIMIT 40",
            (c, *g_params)), [])
        weak_map = {s["sub_category"]: s for s in _weak_sub_stats(db, cat)}
        sub_items = []
        for s in subs:
            w = weak_map.get(s["sub_category"])
            sub_items.append({
                "name": s["sub_category"], "total": int(s["total"]),
                "attempts": int(w["attempts"]) if w else 0,
                "accuracy": w["accuracy"] if w else None,
                "weak": bool(w and w["smoothed"] < _WEAK_THRESHOLD),
            })
        n, c = stats.get(cat, (0, 0))
        modules.append({
            "category": cat, "total": int(r["total"]),
            "attempts": n,
            "accuracy": round(c / n, 3) if n else None,
            "weak_subs": [x["name"] for x in sub_items if x["weak"]][:3],
            "subs": sub_items,
        })
    return {"modules": modules}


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
    weak_focus: dict[str, Any] | None = None   # 专项模式"薄弱点优先"命中信息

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
                logger.warning("自适应选题失败，回退随机选题")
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
        if chosen is None and category and not sub_category:
            # 记住薄弱点：整模块专项时优先出近期正确率低的小模块（70%），
            # 三成保持全模块随机——既补弱又不把学生锁死在一个小模块里
            weak = _pick_weak_sub(db, category)
            if weak:
                like_cat = f"%{_category_core(category)}%"
                chosen = _pick_random(
                    db, where="(category = ? OR category LIKE ?) AND sub_category LIKE ?",
                    params=(category, like_cat, f"%{weak['sub_category']}%"), exclude=exclude)
                if chosen is not None:
                    weak_focus = {"sub_category": weak["sub_category"],
                                  "accuracy": weak["accuracy"],
                                  "attempts": weak["attempts"]}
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
        "weak_focus": weak_focus,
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
        logger.warning("薄弱点生成失败，使用默认提示")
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
        logger.warning("CMO 思维导图生成失败")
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

    # 填空/选择走"最终答案等价判定"口径（本地 SymPy 判不了才会到这里）；
    # 解答题走"分步阅卷"口径。两者共用同一 JSON schema，前端零适配。
    is_fill = getattr(question, "question_type", "fill") != "solution"
    grading_rule = (
        "这是一道填空题，学生只需给出最终答案。请先独立解出本题，再判断学生答案"
        "与正确答案是否数学等价——等价形式一律算对（如 [1,+∞) 与 x≥1、"
        "{2,3} 与 x=2 或 x=3、√2/2 与 1/√2）。等价则 score=100，否则 score=0。"
        if is_fill else
        "请按高考阅卷标准批改：核对最终答案是否正确、推理步骤是否完整严谨。"
    )

    prompt = f"""题目：{question.content}

标准答案：{standard}
{f'参考解法：{reference}' if reference else ''}

学生解答过程：
{user[:2500]}

{grading_rule}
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


def _sympy_verify_steps(user_answer: str) -> dict[str, Any] | None:
    """用 SymPy 本地校验学生解题步骤——反 LLM 幻觉的硬裁决。

    返回 None 表示学生答案不是「可解析的代数步骤链」（含文字描述、几何语言
    等无法符号化的内容），调用方应回退到纯 LLM 判分。
    返回 dict 表示 SymPy 能判定，包含：
      - sympy_verifiable: True
      - sympy_all_correct: bool    全部步骤等价/同解
      - sympy_steps: list          每步 {ok, detail}
      - sympy_first_error_idx: int|None  首个错步索引（前端可定位）

    这是反幻觉的关键：LLM 可能因为「看起来流畅」给出 90 分，但 SymPy 发现
    第 2 步方程变形就丢了解，必须强制判错。
    """
    # 拆行：兼容 \\n / \\n / 中文分号 / "∵∴⇒" 等常见分隔
    raw_lines = []
    for chunk in (user_answer or "").replace("\\r\\n", "\n").replace("\\n", "\n").split("\n"):
        for sub in chunk.split("；"):
            sub = sub.strip()
            if sub:
                raw_lines.append(sub)
    if len(raw_lines) < 2:
        # 单步或空答案：SymPy 无链可校，交给 LLM
        return None

    try:
        from apex_math.step_checker import check_steps, StepStatus
    except ImportError:
        return None

    try:
        report = check_steps(raw_lines)
    except Exception:  # noqa: BLE001
        # 解析炸了说明混了大量非代数内容，不是 SymPy 能管的
        return None

    # 如果所有步骤都 NEEDS_AI，说明根本没有可解析的代数式 → 交给 LLM
    if all(r.status is StepStatus.NEEDS_AI for r in report.steps):
        return None

    steps_out = []
    first_error = None
    for r in report.steps:
        ok = r.status in (StepStatus.CORRECT, StepStatus.NEEDS_AI)
        if not ok and first_error is None:
            first_error = r.index
        steps_out.append({
            "comment": r.message,
            "ok": ok,
            "sympy_verified": r.status is StepStatus.CORRECT,
        })

    return {
        "sympy_verifiable": True,
        "sympy_all_correct": report.all_correct,
        "sympy_steps": steps_out,
        "sympy_first_error_idx": first_error,
        "sympy_summary": report.summary,
    }


def grade_solution(db: Database, qid: int, user_answer: str) -> dict[str, Any]:
    """解答题 AI 批改（同步阻塞，调用方放线程池）。

    判分架构（双层裁决，反幻觉）::

        Layer 1  SymPy 本地校验   — 等式同解 / 表达式等价，确定性，0 成本
                 ↓ 不可解析则跳过
        Layer 2  LLM 阅卷          — 讲评语、给过程分、识别错因，但被 SymPy 约束

    SymPy 优先裁决：如果 SymPy 能校验步骤链并发现错步，LLM 即使给 100 分
    也强制改判为错，并把首个错步位置返回给前端——这是反 LLM 幻觉的硬保险。

    走 strong 槽（默认云端 API，离线降级瀑布链）。
    全部引擎不可用时返回 need_self_review=True，前端让学生对照参考答案自评，
    绝不给出瞎猜的分数。
    """
    prompt_data = _build_grade_prompt(db, qid, user_answer)
    if not prompt_data.get("ok"):
        return prompt_data

    standard = prompt_data["standard_answer"]
    reference = prompt_data["reference"]

    # ── Layer 1: SymPy 本地校验（确定性，先于 LLM 跑）─────────
    sympy_result = _sympy_verify_steps(user_answer)

    # SymPy 已能判定为「全错」的（错步明确），直接快速返回，不必调 LLM——
    # 这是「免模型快路径」：高中代数题大半是这种，省 token 又快又准。
    if sympy_result and not sympy_result["sympy_all_correct"]:
        err_idx = sympy_result["sympy_first_error_idx"]
        return {
            "ok": True, "need_self_review": False,
            "score": 30, "is_correct": False,
            "error_type": "计算错误",
            "steps": sympy_result["sympy_steps"],
            "summary": f"SymPy 在第 {err_idx + 1} 步发现推导错误：{sympy_result['sympy_summary']}",
            "standard_answer": standard, "reference": reference,
            "engine": "sympy_fast_path",   # 前端可显示「本地精确判定」
        }

    # ── Layer 2: LLM 阅卷（带 SymPy 上下文，给评语和过程分）─────
    from .cockpit import get_airouter
    router = get_airouter()
    decision = router.decide(4, task_type="judge")

    # 把 SymPy 结论塞进 prompt，让 LLM 知道边界在哪——不许推翻 SymPy 的错判
    augmented_prompt = prompt_data["prompt"]
    if sympy_result and sympy_result["sympy_all_correct"]:
        augmented_prompt += (
            "\n\n【系统本地校验】SymPy 已确认学生每一步等式变形都保持同解，"
            "推导过程正确。请据此给过程分（通常 90-100），只点评书写规范。"
        )

    if not decision.usable:
        # AI 不可用但 SymPy 已判全对 → 直接给满分，不让学生干等
        if sympy_result and sympy_result["sympy_all_correct"]:
            return {
                "ok": True, "need_self_review": False,
                "score": 95, "is_correct": True,
                "steps": sympy_result["sympy_steps"],
                "summary": "AI 离线，SymPy 本地校验全步骤正确，已自动判对。",
                "standard_answer": standard, "reference": reference,
                "engine": "sympy_offline",
            }
        return {"ok": True, "need_self_review": True, "score": None,
                "standard_answer": standard, "reference": reference,
                "reason": "AI 引擎离线，请对照参考答案自评"}

    try:
        raw, _reasoning = router._complete(  # noqa: SLF001
            decision, augmented_prompt,
            system=prompt_data["system"],
            temperature=0.2, use_cache=True,
        )
    except Exception as exc:  # noqa: BLE001
        if sympy_result and sympy_result["sympy_all_correct"]:
            return {
                "ok": True, "need_self_review": False,
                "score": 95, "is_correct": True,
                "steps": sympy_result["sympy_steps"],
                "summary": f"AI 调用失败（{exc}），SymPy 判定全步骤正确，已自动判对。",
                "standard_answer": standard, "reference": reference,
                "engine": "sympy_fallback",
            }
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

    # SymPy 已判全对但 LLM 给低分 → 信任 SymPy，强制至少 85 分
    # （LLM 偶尔会因「格式不漂亮」「缺一步」扣到 50 分，SymPy 给正名）
    if sympy_result and sympy_result["sympy_all_correct"] and score < 85:
        score = max(score, 85)
        is_correct = True
        error_type = None

    return {
        "ok": True, "need_self_review": False,
        "score": score, "is_correct": is_correct,
        "error_type": error_type if not is_correct else None,
        "steps": steps, "summary": str(parsed.get("summary") or "").strip(),
        "standard_answer": standard, "reference": reference,
        "engine": "llm_with_sympy" if sympy_result else "llm_only",
    }


def check_answer(db: Database, qid: int, user_answer: str, *,
                 enrich_with_ai: bool = False, allow_ai: bool = False) -> dict[str, Any]:

    """判题（纯本地规则 + SymPy，瞬时返回）。

    AI 富化（反例 + CMO 思维导图）已从判题路径剥离：同步生成会让用户等待
    20-60 秒才看到判题结果。前端应先展示判题结果，再异步请求
    GET /api/practice/question/{qid}/enrichment 获取富化内容。
    enrich_with_ai 参数仅为兼容旧调用方保留，恒不生效。

    allow_ai=True（练习页单题场景）：本地全部判据都无法**积极**判定时
    （如 "[1,+∞)" vs "x≥1"、中文表述差异大），返回 correct=None +
    need_ai_grading=True 交前端自动转 AI 判定，而不是硬判错。
    模考/速练/课程等批量或即时场景保持 False——判题必须瞬时且确定。
    """
    _ = enrich_with_ai
    return _check_answer_impl(db, qid, user_answer, allow_ai=allow_ai)


def _check_answer_impl(db: Database, qid: int, user_answer: str, *,
                       allow_ai: bool = False) -> dict[str, Any]:
    from apex_db.crud import questions as questions_crud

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

    # ── 1b) 规范化比较：LaTeX / Unicode / 纯文本三种写法归一后再比 ──
    # 学生几乎不会打 LaTeX，标准答案几乎全是 LaTeX。不做这一步，
    # `4/5` vs `$\dfrac{4}{5}$`、`a<=0` vs `$a\le 0$` 全都会被判错。
    core_cmp = _strip_named_value(canon_math(core), user)
    user_cmp = canon_math(user)
    if core_cmp and user_cmp == core_cmp:
        result["correct"] = True
        result["verdict"] = "答案正确"
        result["detail"] = f"核心答案：{core}"
        return result

    # ── 1c) 区间 ↔ 不等式互认（(1,+∞) ≡ x>1）──
    iv = _interval_equal(user_cmp, core_cmp)
    if iv is not None:
        result["correct"] = iv
        result["verdict"] = "答案正确" if iv else "范围有误"
        result["detail"] = f"核心答案：{core}"
        if not iv:
            result["error_type"] = "范围错误"
        return result

    # ── 1d) 规范化后的代数等价（`4/5` ≡ `\dfrac{4}{5}`、`±` 双分支）──
    # 直接拿原始串喂 SymPy 是解析不了 LaTeX 的；必须用 canon 后的 ASCII 形态。
    eq = _canon_algebraic_equal(user_cmp, core_cmp)
    if eq is True:
        result["correct"] = True
        result["verdict"] = "等价正确"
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
        # 方法1: apex-math 原生解析。两式都解析成功时 SymPy 的结论是终局的：
        # 等价→判对；不等价→判错（此前不等价会一路落到兜底"判错"，与这里
        # 合并语义一致，但显式返回可避免后续 AI 兜底把确证的错答案送去 AI）。
        try:
            from apex_math import are_equivalent, parse_expression
            u = parse_expression(user)
            c = parse_expression(core)
            if bool(are_equivalent(u, c)):
                result["correct"] = True
                result["verdict"] = "等价正确"
                result["detail"] = f"核心答案：{core}"
                return result
            # 两侧都是纯表达式（无关系符）且解析成功 → SymPy 不等价即终局判错；
            # 含 =/< /> 的留给 3b 解集比较（"x=2" vs "2" 这类要按解集判）。
            if not any(ch in user + core for ch in "=<>"):
                result["correct"] = False
                result["verdict"] = "答案有误"
                result["error_type"] = "计算错误"
                result["detail"] = f"正确答案：{core}"
                return result
        except Exception:  # noqa: BLE001
            pass

    # ── 3b) 解集等价（免模型快路径增强） ──────────────────────
    # 解方程/不等式题型：标准答案常写成 "x=2 或 x=3" 或 "{2,3}" 或 "x₁=2,x₂=3"
    # 学生可能写成 "{2,3}"、"x=2,x=3"、"2 或 3"。这些都该判对，但纯字符串比对
    # 必然误判。SymPy 提取两侧实数解集做精确比较——0 token、0 延迟、100% 精确。
    sol_match = _solution_set_match(user, core)
    if sol_match is not None:
        result["correct"] = sol_match
        result["verdict"] = "解集正确" if sol_match else "解集有误"
        result["detail"] = f"核心答案：{core}"
        if not sol_match:
            result["error_type"] = "计算错误"
        return result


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

    # ── 7) 兜底 ──
    # 走到这里 = 没有任何一条判据**积极**成立（不是"确证为错"，而是"判不了"）。
    # 练习页（allow_ai=True）转 AI 自动判定，杜绝 "[1,+∞)" vs "x≥1" 这类
    # 等价答案被硬判错；即时场景维持判错兜底（宁严不慢）。
    if allow_ai:
        result["correct"] = None
        result["need_ai_grading"] = True
        result["verdict"] = "本地无法精确判定，已转 AI 判定…"
        return result
    result["correct"] = False
    result["verdict"] = "答案有误"
    result["detail"] = f"正确答案：{core}"
    return result


_MATHY_RE = re.compile(r"[0-9=<>≤≥≠±∞√∈∪∩\[\]()（）+\-*/^\\]|[a-zA-Z]")


# ── 解集等价（解方程/不等式题型的免模型快路径）─────────────────
# 标准答案与学生答案的常见形式：
#   "x=2 或 x=3" / "{2,3}" / "x₁=2,x₂=3" / "x=2,3" / "2,3"
# 用 SymPy 把两侧都规整成"实数解的有限集合"做精确比较。
_SOL_SEP_RE = re.compile(r"\s*(?:或|和|,|，|;|；|/|\\|\s)\s*")
# 去掉 "x=" / "x₁=" / "x₂=" 前缀（支持 Unicode 下标 ₀-₉）
_EQ_PREFIX_RE = re.compile(r"^[a-zA-Z\u2080-\u2089]+\s*[=＝]\s*")


def _extract_solution_set(text: str) -> set[sp.Expr] | None:
    """从字符串里抽取解集（数值解，不含参数解）。

    返回 None 表示无法解析（交给后续管线）。
    返回空集合 {} 表示识别为"无解"。
    返回 set 表示有限实数解集。
    """
    if not text:
        return None
    cleaned = text.strip().strip("。.").strip()
    # "无解" / "∅" 等空解情况
    if cleaned in ("无解", "无实数解", "∅", "空集", "no solution"):
        return set()

    # 去掉大括号集合外壳 {2,3} → 2,3
    if cleaned.startswith("{") and cleaned.endswith("}"):
        cleaned = cleaned[1:-1].strip()
    # 去掉 [] 区间记号外壳（高中常写 [2,3] 表示集合，需配合上下文）
    # 这里保守：只在两边都是数字符号时剥，否则可能误吃区间答案
    if cleaned.startswith("[") and cleaned.endswith("]"):
        inner = cleaned[1:-1].strip()
        if _MATHY_RE.search(inner.replace(",", "")) and "=" not in inner:
            cleaned = inner

    parts = _SOL_SEP_RE.split(cleaned)
    out: set[sp.Expr] = set()
    for p in parts:
        p = p.strip()
        if not p:
            continue
        # 去掉 "x=" / "x₁=" 前缀
        p = _EQ_PREFIX_RE.sub("", p)
        if not p:
            continue
        try:
            expr = sp.parse_expr(p, transformations="all")
        except Exception:  # noqa: BLE001
            return None
        # 只接受数值解（不接 sin(x)=0 这种参数解）
        if not getattr(expr, "is_number", False) or not expr.is_real:
            return None
        # simplify 必须兜异常：SymPy 内部（collect_abs 等）对某些表达式会抛
        # TypeError 而非返回原式——生产实测某些含绝对值的答案让判题整个崩掉，
        # 学生点"提交"直接 500。化简失败时退回未化简的表达式继续比较。
        try:
            out.add(sp.simplify(expr))
        except Exception:  # noqa: BLE001
            out.add(expr)
    return out if out else None


def _solution_set_match(user: str, standard: str) -> bool | None:
    """判断学生答案与标准答案的解集是否等价。

    返回 None 表示两侧都不可解析为解集（应回退到其他判定）。
    返回 True/False 表示两侧都能解析且（不）相等。
    """
    u_set = _extract_solution_set(user)
    s_set = _extract_solution_set(standard)
    if u_set is None or s_set is None:
        return None
    # 两侧都识别为解集了——做精确集合比较
    return u_set == s_set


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
            correct_answer=_strip_math(question.answer or ""),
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
    # 题目可能在主库（手动录入）或用户库（练习流程），不做存在性预检——
    # 外键约束会兜底；预检反而会让手动录入因"用户库查不到题目"静默失败。
    question = safe_call(lambda: questions_crud.get(db, qid), None)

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
        result["recorded"] = True
    except Exception as e:  # noqa: BLE001
        import logging
        logging.getLogger("apex.web.practice").warning("记录作答失败: %s", e)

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
        # 手动录入时题目在主库，question 可能为 None，用默认难度
        diff = float(getattr(question, "difficulty", None) or 0.5) if question else 0.5
        amount = calculate_xp(
            is_correct=is_correct, difficulty=diff,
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
            # 手动录入时 question 可能为 None（题目在主库），用默认属性兜底
            diff = float(getattr(question, "difficulty", None) or 0.5) if question else 0.5
            qtype = getattr(question, "question_type", "fill") if question else "fill"
            engine.record_answer(
                question_difficulty=diff,
                correct=is_correct,
                knowledge_ids=kps,
                question_type=qtype or "fill",
            )
        except Exception:  # noqa: BLE001
            # 自适应引擎失败不影响核心判题，但必须留痕——曾有引擎崩溃被
            # 静默吞掉数月、BKT 全程未更新的教训。
            from apex_logger import get_logger
            get_logger("apex.practice").warning("自适应引擎更新失败(qid=%s)", qid, exc_info=True)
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

    import random
    fresh = [r for r in rows if r["id"] not in exclude_ids]
    if len(fresh) >= count:
        selected = random.sample(fresh, count)
    else:
        # 新题不足：先把没做过的全部收下，缺口再从已做过的题里随机补齐——
        # 而不是整体放宽重抽（那样会白白丢掉一部分新题、多出重复题）
        repeat_pool = [r for r in rows if r["id"] in exclude_ids]
        selected = fresh + random.sample(
            repeat_pool, min(count - len(fresh), len(repeat_pool))
        )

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
    # 配图字段：resolve_to_child 后子题多半没有自己的配图，回落母题图（figure_qid）
    return attach_figure_fields(db, picked, parent_key="mother_id")
