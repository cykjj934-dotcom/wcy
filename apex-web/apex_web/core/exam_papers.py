"""真题档案与考卷核心逻辑。

产品定位（v5.4 新增）：
  * 历年高考真题是中国高中生最核心的练习材料——本模块提供「真题档案」的
    数据底座：整卷实体（exam_papers）+ 卷内题目（exam_paper_questions）。
  * 真题内容由管理员导入（JSON 粘贴/组卷），系统绝不伪造"真题"——
    自动生成的卷子一律标记为「模拟」。
  * 模拟组卷结构对齐 2024 起新高考卷：8 单选 + 3 多选 + 3 填空 + 5 解答 = 150 分。

数据路由（多用户）：
  * exam_papers / exam_paper_questions 是共享内容表——写操作必须走 get_main_db()。
  * 考试会话与成绩历史是个人数据——存各自库的 system_config（get_db()）。
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from apex_db import Database

from .util import safe_call

# 新高考数学卷结构（2024 起新课标卷）。sections 内 scores 给出解答题的逐题分值。
GAOKAO_STRUCTURE: list[dict[str, Any]] = [
    {"section": "单选题", "qtype": "single_choice", "count": 8, "score_each": 5,
     "diff_range": (1, 4)},
    {"section": "多选题", "qtype": "multi_choice", "count": 3, "score_each": 6,
     "diff_range": (2, 5)},
    {"section": "填空题", "qtype": "fill", "count": 3, "score_each": 5,
     "diff_range": (2, 5)},
    {"section": "解答题", "qtype": "solution", "count": 5, "score_each": 0,
     "scores": [13, 15, 15, 17, 17], "diff_range": (3, 5)},
]

GAOKAO_TOTAL_SCORE = 150
GAOKAO_DURATION_MINUTES = 120

_HISTORY_KEY = "exam_history"
_HISTORY_LIMIT = 50


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


# ── 试卷 CRUD（内容库）───────────────────────────────────────────


def create_paper(
    main_db: Database, *, title: str, year: int = 0, region: str = "",
    paper_type: str = "真题", duration_minutes: int = 120, note: str = "",
    items: list[dict[str, Any]],
) -> int:
    """建卷并挂题。items: [{question_id, section, score, seq?}]，按传入顺序编号。

    只校验题目存在；分节名与分值完全尊重管理员输入（真题结构逐年有差异，不强套模板）。
    """
    if not title.strip():
        raise ValueError("试卷标题不能为空")
    if not items:
        raise ValueError("试卷至少要挂 1 道题")
    qids = [int(it["question_id"]) for it in items]
    placeholders = ",".join("?" * len(qids))
    found = {
        r["id"] for r in main_db.query_all(
            f"SELECT id FROM questions WHERE id IN ({placeholders})", tuple(qids))
    }
    missing = [q for q in qids if q not in found]
    if missing:
        raise ValueError(f"题目不存在：{missing}")
    if len(set(qids)) != len(qids):
        raise ValueError("试卷内存在重复题目")

    with main_db.transaction() as conn:
        cur = conn.execute(
            "INSERT INTO exam_papers (title, year, region, paper_type, duration_minutes, note, created_at) "
            "VALUES (?,?,?,?,?,?,?)",
            (title.strip(), int(year or 0), region.strip(), paper_type.strip() or "真题",
             max(30, min(240, int(duration_minutes or 120))), note.strip(), _now_iso()),
        )
        paper_id = int(cur.lastrowid)
        for seq, it in enumerate(items, start=1):
            conn.execute(
                "INSERT INTO exam_paper_questions (paper_id, question_id, section, seq, score) "
                "VALUES (?,?,?,?,?)",
                (paper_id, int(it["question_id"]), str(it.get("section") or ""),
                 int(it.get("seq") or seq), float(it.get("score") or 5)),
            )
    return paper_id


def import_paper(
    main_db: Database, *, title: str, year: int = 0, region: str = "",
    paper_type: str = "真题", duration_minutes: int = 120, note: str = "",
    questions: list[dict[str, Any]],
) -> dict[str, Any]:
    """从 JSON 导入整卷：先建题（source='exam_import'），再组卷。

    题目字段：content/answer 必填；question_type/options/category/sub_category/
    difficulty/section/score 可选。选择题校验选项与答案字母合法性，坏行整卷拒绝
    （避免导入半张卷子）。
    """
    from apex_db.crud import questions as questions_crud
    from apex_db.models import Question

    if not questions:
        raise ValueError("questions 不能为空")

    specs: list[dict[str, Any]] = []
    for i, q in enumerate(questions, start=1):
        content = str(q.get("content") or "").strip()
        answer = str(q.get("answer") or "").strip()
        if not content or not answer:
            raise ValueError(f"第 {i} 题缺少 content 或 answer")
        # 实测抓到过两道题干是字面量"填空题题干"/"题干（支持 $LaTeX$）"的占位符
        # 混进了真实题库（source=exam_import，零学生作答但挂着真实分类展示给
        # 所有人）——原校验只查非空，5 个字的占位符轻松通过。真实高中数学题
        # 干不可能短于 10 字符，这里拦住这类显然不是真题的内容。
        if len(content) < 10:
            raise ValueError(f"第 {i} 题题干过短（{content!r}），疑似占位符文本，请检查")
        qtype = str(q.get("question_type") or "fill").strip()
        if qtype not in ("fill", "single_choice", "multi_choice", "solution"):
            raise ValueError(f"第 {i} 题题型非法：{qtype}")
        options = q.get("options") or []
        if qtype in ("single_choice", "multi_choice"):
            if not isinstance(options, list) or len(options) < 2:
                raise ValueError(f"第 {i} 题是选择题但缺少选项")
            keys = set()
            norm_opts = []
            for j, opt in enumerate(options):
                if isinstance(opt, str):
                    key, text = chr(ord("A") + j), opt
                else:
                    key = str(opt.get("key") or chr(ord("A") + j)).strip().upper()[:1]
                    text = str(opt.get("text") or "").strip()
                if not text:
                    raise ValueError(f"第 {i} 题第 {j + 1} 个选项为空")
                keys.add(key)
                norm_opts.append({"key": key, "text": text})
            ans_letters = set(c for c in answer.upper() if c.isalpha())
            if not ans_letters or not ans_letters <= keys:
                raise ValueError(f"第 {i} 题答案 {answer!r} 与选项 {sorted(keys)} 不匹配")
            options = norm_opts
        else:
            options = []
        specs.append({
            "content": content, "answer": answer, "qtype": qtype, "options": options,
            "category": str(q.get("category") or "").strip(),
            "sub_category": str(q.get("sub_category") or "").strip(),
            "difficulty": min(1.0, max(0.0, float(q.get("difficulty") or 0.5))),
            "section": str(q.get("section") or ""),
            "score": float(q.get("score") or 5),
        })

    items: list[dict[str, Any]] = []
    for spec in specs:
        qid = questions_crud.create(main_db, Question(
            content=spec["content"], answer=spec["answer"],
            category=spec["category"], sub_category=spec["sub_category"],
            difficulty=spec["difficulty"], source="exam_import",
            question_type=spec["qtype"], options=json.dumps(spec["options"], ensure_ascii=False),
        ))
        items.append({"question_id": qid, "section": spec["section"], "score": spec["score"]})

    paper_id = create_paper(
        main_db, title=title, year=year, region=region, paper_type=paper_type,
        duration_minutes=duration_minutes, note=note, items=items,
    )
    return {"paper_id": paper_id, "question_count": len(items)}


def delete_paper(main_db: Database, paper_id: int, *, delete_questions: bool = False) -> bool:
    """删卷。delete_questions=True 时连带删除本卷导入且未被其它卷引用的题目。"""
    row = main_db.query_one("SELECT id FROM exam_papers WHERE id=?", (paper_id,))
    if not row:
        return False
    qids = [r["question_id"] for r in main_db.query_all(
        "SELECT question_id FROM exam_paper_questions WHERE paper_id=?", (paper_id,))]
    with main_db.transaction() as conn:
        conn.execute("DELETE FROM exam_paper_questions WHERE paper_id=?", (paper_id,))
        conn.execute("DELETE FROM exam_papers WHERE id=?", (paper_id,))
    if delete_questions and qids:
        for qid in qids:
            still_used = main_db.query_one(
                "SELECT paper_id FROM exam_paper_questions WHERE question_id=? LIMIT 1", (qid,))
            src = main_db.query_one("SELECT source FROM questions WHERE id=?", (qid,))
            if not still_used and src and src.get("source") == "exam_import":
                safe_call(lambda q=qid: main_db.execute("DELETE FROM questions WHERE id=?", (q,)), None)
    return True


def list_papers(db: Database) -> list[dict[str, Any]]:
    """试卷列表（含题数与总分），新→旧。学生连接经 ATTACH 共享库同样可读。"""
    rows = safe_call(lambda: db.query_all(
        "SELECT p.id, p.title, p.year, p.region, p.paper_type, p.duration_minutes, p.note, "
        "COUNT(pq.question_id) AS question_count, COALESCE(SUM(pq.score), 0) AS total_score "
        "FROM exam_papers p LEFT JOIN exam_paper_questions pq ON pq.paper_id = p.id "
        "GROUP BY p.id ORDER BY p.year DESC, p.id DESC"), [])
    return [dict(r) for r in rows]


def paper_questions(db: Database, paper_id: int) -> list[dict[str, Any]]:
    """卷内题目（含题面与判分要素），按 seq 排序。"""
    from .practice import attach_figure_fields

    rows = safe_call(lambda: db.query_all(
        "SELECT pq.section, pq.seq, pq.score, q.id, q.content, q.answer, q.category, "
        "q.sub_category, q.difficulty, q.question_type, q.options "
        "FROM exam_paper_questions pq JOIN questions q ON q.id = pq.question_id "
        "WHERE pq.paper_id = ? ORDER BY pq.seq", (paper_id,)), [])
    return attach_figure_fields(db, [dict(r) for r in rows])


# ── 组卷（模拟卷按新高考结构；真题卷按原卷结构）───────────────────


def _sim_pick(db: Database, spec: dict[str, Any], exclude: set[int]) -> list[dict[str, Any]]:
    """按题型抽题；该题型题量不足时用填空题补齐（section 标签保留，题型按题目实际下发）。"""
    from .practice import parse_options
    from apex_web.core.grade import grade_filter_sql

    g_clause, g_params = grade_filter_sql()
    dmin, dmax = spec["diff_range"]
    lo, hi = (dmin - 0.5) / 5.0, (dmax + 0.49) / 5.0

    def _query(qtype: str | None, relax_diff: bool = False) -> list[dict[str, Any]]:
        from .practice import figure_filter_sql

        clauses = ["parent_id IS NULL"]
        params: list[Any] = []
        if qtype:
            clauses.append("question_type = ?")
            params.append(qtype)
        if not relax_diff:
            clauses.append("difficulty >= ? AND difficulty <= ?")
            params.extend([lo, hi])
        if exclude:
            clauses.append(f"id NOT IN ({','.join('?' * len(exclude))})")
            params.extend(exclude)
        sql = ("SELECT id, content, answer, category, sub_category, difficulty, question_type, options "
               f"FROM questions WHERE {' AND '.join(clauses)}{g_clause}{figure_filter_sql()} "
               "ORDER BY RANDOM() LIMIT ?")
        return safe_call(lambda: db.query_all(sql, (*params, *g_params, spec["count"] * 3)), [])

    picked: list[dict[str, Any]] = []
    seen: set[int] = set()
    # 三级回退：本题型+难度窗 → 本题型全难度 → 填空题兜底
    for rows in (_query(spec["qtype"]), _query(spec["qtype"], relax_diff=True),
                 _query("fill"), _query(None, relax_diff=True)):
        for r in rows:
            if len(picked) >= spec["count"]:
                break
            if r["id"] in seen or r["id"] in exclude:
                continue
            seen.add(r["id"])
            picked.append(r)
        if len(picked) >= spec["count"]:
            break

    out = []
    for r in picked:
        out.append({
            "id": r["id"], "content": r["content"], "answer": r["answer"],
            "category": r.get("category") or "", "sub_category": r.get("sub_category") or "",
            "difficulty": max(1, min(5, round((r.get("difficulty") or 0.5) * 5))),
            "question_type": r.get("question_type") or "fill",
            "options": parse_options(r.get("options")),
        })
    from .practice import attach_figure_fields
    return attach_figure_fields(db, out)


def build_sim_exam(db: Database) -> dict[str, Any]:
    """按新高考结构组模拟卷。返回 {sections, graded_questions, total_score, duration_minutes}。"""
    sections: list[dict[str, Any]] = []
    graded: list[dict[str, Any]] = []
    used: set[int] = set()

    for spec in GAOKAO_STRUCTURE:
        picked = _sim_pick(db, spec, used)
        used.update(p["id"] for p in picked)
        per_scores = spec.get("scores") or [spec["score_each"]] * len(picked)
        section_questions = []
        for i, q in enumerate(picked):
            score = float(per_scores[i] if i < len(per_scores) else (per_scores[-1] if per_scores else 5))
            graded.append({
                "id": q["id"], "answer": q["answer"], "score": score,
                "section": spec["section"], "question_type": q["question_type"],
            })
            section_questions.append({
                "id": q["id"], "content": q["content"], "category": q["category"],
                "difficulty": q["difficulty"],
                "difficulty_stars": "★" * q["difficulty"] + "☆" * (5 - q["difficulty"]),
                "score": score, "question_type": q["question_type"], "options": q["options"],
            })
        sections.append({
            "section": spec["section"], "type": spec["qtype"],
            "score_each": spec["score_each"] or None,
            "questions": section_questions,
        })

    return {
        "sections": sections,
        "graded_questions": graded,
        "total_score": sum(g["score"] for g in graded),
        "duration_minutes": GAOKAO_DURATION_MINUTES,
    }


def build_paper_exam(db: Database, paper_id: int) -> dict[str, Any] | None:
    """把档案卷展开成考试会话结构（按原卷分节与分值）。"""
    from .practice import parse_options

    meta = safe_call(lambda: db.query_one(
        "SELECT id, title, year, region, paper_type, duration_minutes, note "
        "FROM exam_papers WHERE id=?", (paper_id,)), None)
    if not meta:
        return None
    rows = paper_questions(db, paper_id)
    if not rows:
        return None

    sections: list[dict[str, Any]] = []
    graded: list[dict[str, Any]] = []
    by_section: dict[str, list[dict[str, Any]]] = {}
    order: list[str] = []
    for r in rows:
        sec = r["section"] or "试题"
        if sec not in by_section:
            by_section[sec] = []
            order.append(sec)
        by_section[sec].append(r)

    for sec in order:
        qs = []
        for r in by_section[sec]:
            stars = max(1, min(5, round((r.get("difficulty") or 0.5) * 5)))
            graded.append({
                "id": r["id"], "answer": r["answer"], "score": float(r["score"]),
                "section": sec, "question_type": r.get("question_type") or "fill",
            })
            qs.append({
                "id": r["id"], "content": r["content"], "category": r.get("category") or "",
                "difficulty": stars, "difficulty_stars": "★" * stars + "☆" * (5 - stars),
                "score": float(r["score"]),
                "question_type": r.get("question_type") or "fill",
                "options": parse_options(r.get("options")),
            })
        sections.append({"section": sec, "type": "paper", "score_each": None, "questions": qs})

    return {
        "paper": dict(meta),
        "sections": sections,
        "graded_questions": graded,
        "total_score": sum(g["score"] for g in graded),
        "duration_minutes": int(meta.get("duration_minutes") or GAOKAO_DURATION_MINUTES),
    }


# ── 个人考试历史（存各自库 system_config）────────────────────────


def record_exam_history(user_db: Database, entry: dict[str, Any]) -> None:
    from apex_db.crud.reviews import get_config, set_config

    def _do() -> None:
        raw = get_config(user_db, _HISTORY_KEY, "[]")
        try:
            history = json.loads(raw or "[]")
        except Exception:  # noqa: BLE001
            history = []
        history.insert(0, entry)
        set_config(user_db, _HISTORY_KEY, json.dumps(history[:_HISTORY_LIMIT], ensure_ascii=False))

    safe_call(_do, None)


def get_exam_history(user_db: Database, limit: int = 20) -> list[dict[str, Any]]:
    from apex_db.crud.reviews import get_config

    def _do() -> list[dict[str, Any]]:
        raw = get_config(user_db, _HISTORY_KEY, "[]")
        data = json.loads(raw or "[]")
        return data[:limit] if isinstance(data, list) else []

    return safe_call(_do, [])
