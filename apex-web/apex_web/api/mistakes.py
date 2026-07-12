"""Mistakes API：错题本与好题典藏。"""

from __future__ import annotations

import asyncio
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
async def add_manual_mistake(req: ManualMistakeRequest) -> dict[str, Any]:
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
    record_attempt(db, qid, is_correct=False, mistake_type="线下作业错题",
                   user_answer=req.my_answer.strip())
    return {"ok": True, "question_id": qid}


@router.get("/")
async def list_mistakes() -> dict[str, Any]:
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
        })

    # 到期的排前面（补救回路），其余保持原有顺序
    items.sort(key=lambda x: (not x["is_due"],))
    due_count = sum(1 for x in items if x["is_due"])

    return {
        "count": data["count"],
        "due_count": due_count,
        "by_error_type": data["by_error_type"],
        "weak_points": data["weak_points"],
        "items": items,
        "priority": priority_mistakes(db, data)[:10],
    }



@router.get("/export")
async def export_mistakes():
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
<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/katex@0.16.10/dist/katex.min.css">
<script src="https://cdn.jsdelivr.net/npm/katex@0.16.10/dist/katex.min.js"></script>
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
<div class="toolbar"><button onclick="window.print()" style="padding:.5rem 1.25rem;font-size:.9rem;cursor:pointer">🖨 打印 / 存 PDF</button></div>
<h1>📕 错题本</h1>
<div class="meta">导出时间：{today} · 共 {len(cards)} 题 · 先做题，答案在最后一页</div>
{"".join(cards) or "<p>暂无错题。</p>"}
<div class="answers"><h1>✅ 参考答案</h1>{"".join(answers)}</div>
<script>
// 渲染 $...$ 公式（与主站同一 KaTeX 版本；离线打开时公式以原文显示，不影响阅读）
function renderAll() {{
  if (typeof katex === 'undefined') return;
  document.querySelectorAll('.qc, .a, .sol').forEach(el => {{
    el.innerHTML = el.innerHTML.replace(/\\$([^$]+)\\$/g, (mm, tex) => {{
      try {{ return katex.renderToString(tex.replace(/&amp;/g,'&').replace(/&lt;/g,'<').replace(/&gt;/g,'>'), {{throwOnError:false}}); }}
      catch(e) {{ return mm; }}
    }});
  }});
}}
window.addEventListener('load', renderAll);
</script></body></html>"""
    return HTMLResponse(page)
