"""Mistakes API：错题本与好题典藏。"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from .context import get_db, get_main_db

router = APIRouter(prefix="/mistakes", tags=["mistakes"])


class ManualMistakeRequest(BaseModel):
    content: str
    answer: str = ""
    my_answer: str = ""     # 我当时写的错误答案（可空）
    category: str = ""
    sub_category: str = ""


@router.post("/manual")
def add_manual_mistake(req: ManualMistakeRequest) -> dict[str, Any]:
    """手动录入错题：作业纸/试卷上的题也能进错题本 + FSRS 重练排程。

    题目内容进共享题库（source='manual_mistake'，按题干查重复用已有题），
    错误记录写当前用户自己的库——错题本、复习队列、今日计划全线生效。
    """
    from apex_db.crud import questions as questions_crud
    from apex_db.models import Question
    from apex_web.core.practice import record_attempt

    content = req.content.strip()
    if len(content) < 5:
        raise HTTPException(422, "题干太短")
    # 质量门禁：手动录题是唯一没有解析/查重把关的入库口，历史上被调试残留
    # 灌进 13 条"测试完整修复最终版"之类的垃圾题，还混进了学生出题池。
    # 判据：太短又没有任何数学符号的，基本不可能是真题。
    from apex_web.core.practice import _MATHY_RE
    if len(content) < 12 and not _MATHY_RE.search(content):
        raise HTTPException(422, "题干不像一道题（太短且不含任何数学符号），请补全题面")
    if content.startswith(("测试", "test", "Test", "TEST")):
        raise HTTPException(422, "题干以「测试」开头，疑似调试内容，已拒绝入库")

    main_db = get_main_db()
    # 已有同题就直接挂错误记录，不重复建题
    row = main_db.query_one("SELECT id FROM questions WHERE content = ? LIMIT 1", (content,))
    if row:
        qid = int(row["id"])
    else:
        qid = questions_crud.create(main_db, Question(
            content=content, answer=req.answer.strip(),
            category=req.category.strip(), sub_category=req.sub_category.strip(),
            difficulty=0.5, source="manual_mistake",
        ))

    db = get_db()   # 当前用户库：错误记录/FSRS 都是个人数据
    # 兜底迁移：老用户库的 attempts/memory_states 等表对主库的 questions/solutions
    # 有 FK 引用，但用户库本身没建这些表——手动录入会因 FK 检查失败整事务回滚、
    # attempt 记录被静默丢弃。补空壳表 + 把题目行插进去，让 FK 有指向。
    import datetime as _dt
    _now = _dt.datetime.now(_dt.timezone.utc).isoformat()
    for stub_sql in (
        "CREATE TABLE IF NOT EXISTS questions ("
        "id INTEGER PRIMARY KEY, content TEXT NOT NULL DEFAULT '',"
        "answer TEXT NOT NULL DEFAULT '', category TEXT NOT NULL DEFAULT '',"
        "sub_category TEXT NOT NULL DEFAULT '', difficulty REAL NOT NULL DEFAULT 0.5,"
        "question_type TEXT NOT NULL DEFAULT 'fill', source TEXT NOT NULL DEFAULT '',"
        "created_at TEXT NOT NULL DEFAULT '', updated_at TEXT NOT NULL DEFAULT '')",
        "CREATE TABLE IF NOT EXISTS solutions ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT,"
        "question_id INTEGER NOT NULL,"
        "content TEXT NOT NULL DEFAULT '',"
        "type TEXT NOT NULL DEFAULT 'standard',"
        "is_optimal INTEGER NOT NULL DEFAULT 0,"
        "method_name TEXT NOT NULL DEFAULT '',"
        "steps_json TEXT NOT NULL DEFAULT '[]',"
        "key_steps_json TEXT NOT NULL DEFAULT '[]',"
        "score REAL NOT NULL DEFAULT 0,"
        "order_index INTEGER NOT NULL DEFAULT 0,"
        "created_at TEXT NOT NULL DEFAULT '')",
        "CREATE TABLE IF NOT EXISTS knowledge_points ("
        "id INTEGER PRIMARY KEY, name TEXT NOT NULL DEFAULT '')",
        "CREATE TABLE IF NOT EXISTS tags ("
        "id INTEGER PRIMARY KEY, name TEXT NOT NULL DEFAULT '',"
        "color TEXT NOT NULL DEFAULT '#888888',"
        "question_count INTEGER NOT NULL DEFAULT 0)",
    ):
        try:
            db.execute(stub_sql)
        except Exception:  # noqa: BLE001
            pass
    # 把题目行插进用户库的 stub questions 表，满足 attempts.question_id 的 FK
    try:
        db.execute(
            "INSERT OR IGNORE INTO questions "
            "(id, content, answer, category, sub_category, difficulty, source, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (qid, content, req.answer.strip(),
             req.category.strip(), req.sub_category.strip(), 0.5,
             "manual_mistake", _now, _now),
        )
    except Exception:  # noqa: BLE001
        pass
    record_attempt(db, qid, is_correct=False, mistake_type="线下作业错题",
                   user_answer=req.my_answer.strip())
    return {"ok": True, "question_id": qid}


# 拍照 OCR 录题已随 v7.0 精简移除——改为「手动录错题」（按题干搜索/去重后加入错题本）。
# 视觉模型仍用于配图质检与扫描版 PDF 导入（core/figure_spec、core/doc_import）。


@router.get("/")
def list_mistakes() -> dict[str, Any]:
    import datetime as _dt

    from apex_db.crud import questions as questions_crud
    from apex_db.crud import solutions as solutions_crud
    from apex_web.core.mistakes import mistakes_data, priority_mistakes
    import apex_mistakes as m

    db = get_db()
    data = mistakes_data(db)
    qids = m.mistake_question_ids(db)[:50]

    # 错题的 FSRS 排程状态（一把查全，避免 N+1）：到期的排前面 = 主动补救回路
    schedule: dict[int, dict[str, Any]] = {}
    if qids:
        placeholders = ",".join("?" * len(qids))
        rows = db.query_all(
            f"SELECT question_id, next_review, last_review FROM memory_states "
            f"WHERE question_id IN ({placeholders})", tuple(qids))
        now = _dt.datetime.now()
        for r in rows:
            due_days = None
            is_due = False
            if r.get("next_review"):
                try:
                    nxt = _dt.datetime.fromisoformat(r["next_review"])
                    due_days = (nxt - now).days
                    is_due = nxt <= now
                except ValueError:
                    pass
            schedule[int(r["question_id"])] = {
                "is_due": is_due,
                "due_in_days": due_days,
                "next_review": (r.get("next_review") or "")[:10] or None,
            }

    # 每题最近一次错误作答（供前端把学生答案交给 AI 错因讲解）
    last_wrong: dict[int, str] = {}
    if qids:
        placeholders = ",".join("?" * len(qids))
        for r in db.query_all(
            f"SELECT question_id, user_answer FROM attempts "
            f"WHERE question_id IN ({placeholders}) AND is_correct = 0 AND user_answer != '' "
            f"ORDER BY created_at ASC", tuple(qids)):
            last_wrong[int(r["question_id"])] = r.get("user_answer") or ""

    items = []
    for qid in qids:
        q = questions_crud.get(db, qid)
        if q is None:
            continue

        # Get optimal solution or first solution as hint
        optimal = solutions_crud.get_optimal(db, qid)
        if not optimal:
            sols = solutions_crud.list_for_question(db, qid)
            optimal = sols[0] if sols else None
        hint = optimal.content if optimal else ""

        try:
            wc = m.wrong_count(db, qid)
            err_types_list = m.error_types(db, qid)
            error_type = ", ".join(t.value for t in err_types_list) if err_types_list else ""
            last_review = m.last_wrong_at(db, qid)
        except Exception:
            wc = 1
            error_type = ""
            last_review = None

        sched = schedule.get(qid, {})
        items.append({
            "id": q.id,
            "content": q.content,
            "category": q.category,
            "difficulty_stars": "★" * max(1, min(5, round((q.difficulty or 0.5) * 5))),
            "error_count": wc,
            "error_type": error_type,
            "last_review": last_review,
            "hint": hint,
            "is_due": bool(sched.get("is_due")),
            "due_in_days": sched.get("due_in_days"),
            "next_review": sched.get("next_review"),
            "last_wrong_answer": last_wrong.get(qid, ""),
            "_parent": getattr(q, "parent_id", None),
        })

    from ..core.practice import attach_figure_fields
    attach_figure_fields(db, items, parent_key="_parent")
    for it in items:
        it.pop("_parent", None)

    # 到期的排前面（补救回路），其余保持原有顺序
    items.sort(key=lambda x: (not x["is_due"],))
    due_count = sum(1 for x in items if x["is_due"])

    # 先修推荐：薄弱模块 → 找掌握不牢的前置（治本策略）
    try:
        from ..core.prereq import prerequisite_map
        prereq = prerequisite_map(db)
        recommendations = prereq.get("recommendations", [])
    except Exception:  # noqa: BLE001
        recommendations = []

    return {
        "count": data["count"],
        "due_count": due_count,
        "by_error_type": data["by_error_type"],
        "weak_points": data["weak_points"],
        "recommendations": recommendations,
        "items": items,
        "priority": priority_mistakes(db, data)[:10],
    }



@router.get("/export")
def export_mistakes():
    """错题本打印页：独立 HTML（KaTeX 渲染 + 打印样式），题目在前、答案附录在后。

    前端 window.open 本端点后直接 Ctrl+P 即可打印/存 PDF，离线复习用。
    """
    import datetime as _dt
    import html as _html

    from fastapi.responses import HTMLResponse

    from apex_db.crud import questions as questions_crud
    from apex_db.crud import solutions as solutions_crud
    import apex_mistakes as m

    db = get_db()
    qids = m.mistake_question_ids(db)[:100]

    cards = []
    answers = []
    for i, qid in enumerate(qids, start=1):
        q = questions_crud.get(db, qid)
        if q is None:
            continue
        try:
            wc = m.wrong_count(db, qid)
        except Exception:
            wc = 1
        stars = "★" * max(1, min(5, round((q.difficulty or 0.5) * 5)))
        cards.append(
            f'<div class="q"><div class="qh">第 {i} 题 · {_html.escape(q.category or "")} · {stars}'
            f' · 错 {wc} 次</div><div class="qc">{_html.escape(q.content or "")}</div>'
            f'<div class="blank"></div></div>'
        )
        optimal = solutions_crud.get_optimal(db, qid)
        if not optimal:
            sols = solutions_crud.list_for_question(db, qid)
            optimal = sols[0] if sols else None
        sol_html = (f'<div class="sol">{_html.escape(optimal.content)}</div>'
                    if optimal and optimal.content else "")
        answers.append(
            f'<div class="a"><b>第 {i} 题</b>：{_html.escape(q.answer or "")}{sol_html}</div>'
        )

    today = _dt.date.today().isoformat()
    page = f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<title>错题本 · {today}</title>
<link rel="stylesheet" href="/static/vendor/katex.min.css">
<script src="/static/vendor/katex.min.js"></script>
<style>
body{{font-family:-apple-system,"PingFang SC","Noto Sans SC",sans-serif;max-width:800px;margin:2rem auto;padding:0 1.5rem;color:#111;line-height:1.8}}
h1{{font-size:1.3rem}} .meta{{color:#666;font-size:.85rem;margin-bottom:1.5rem}}
.q{{border:1px solid #ccc;border-radius:8px;padding:1rem 1.25rem;margin-bottom:1rem;page-break-inside:avoid}}
.qh{{font-size:.75rem;color:#666;margin-bottom:.5rem}}
.qc{{font-size:.95rem}}
.blank{{height:72px;border-bottom:1px dashed #bbb;margin-top:.75rem}}
.answers{{page-break-before:always;border-top:2px solid #333;margin-top:2rem;padding-top:1rem}}
.a{{font-size:.9rem;margin-bottom:.9rem;page-break-inside:avoid}}
.sol{{color:#444;font-size:.82rem;margin-top:.25rem;padding-left:1rem;border-left:2px solid #ddd}}
.toolbar{{position:fixed;top:12px;right:12px}}
@media print{{.toolbar{{display:none}} body{{margin:0}}}}
</style></head><body>
<div class="toolbar"><button onclick="window.print()" style="padding:.5rem 1.25rem;font-size:.9rem;cursor:pointer">打印 / 存 PDF</button></div>
<div id="mathwarn" style="display:none;background:#fef3c7;color:#92400e;padding:.6rem .9rem;border-radius:6px;font-size:.85rem;margin-bottom:1rem">公式引擎未能加载，公式以 LaTeX 原文显示。</div>
<h1>错题本</h1>
<div class="meta">导出时间：{today} · 共 {len(cards)} 题 · 先做题，答案在最后一页</div>
{"".join(cards) or "<p>暂无错题。</p>"}
<div class="answers"><h1>参考答案</h1>{"".join(answers)}</div>
<script src="/static/vendor/auto-render.min.js"></script>
<script>
// 渲染 $...$ 公式：改用官方 auto-render 自动扫描整页，覆盖行间 $$...$$ 与行内 $...$，
// 不再依赖手写正则与固定 class，公式出现在题干/答案/解析任意位置都能渲染。
// 离线打开（KaTeX 未加载）时公式以 LaTeX 原文显示，不影响阅读。
function renderAll() {{
  if (typeof katex === 'undefined') {{
    document.getElementById('mathwarn').style.display = 'block';
    return;
  }}
  if (typeof renderMathInElement === 'undefined') {{
    document.getElementById('mathwarn').textContent = '公式渲染脚本未能加载，公式以 LaTeX 原文显示。';
    document.getElementById('mathwarn').style.display = 'block';
    return;
  }}
  try {{
    renderMathInElement(document.body, {{
      delimiters: [
        {{left: '$$', right: '$$', display: true}},
        {{left: '$', right: '$', display: false}}
      ],
      ignoredTags: ['script', 'noscript', 'style', 'textarea', 'pre', 'code'],
      throwOnError: false
    }});
  }} catch (e) {{
    document.getElementById('mathwarn').style.display = 'block';
  }}
}}
window.addEventListener('load', renderAll);
</script></body></html>"""
    return HTMLResponse(page)
