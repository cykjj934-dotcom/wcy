"""家长/学员周报（打印页）。

B 端核心场景：机构把带自己品牌的学情周报发给家长（续费的效果证明）。
纯统计（无 AI、无外部依赖），HTML 自包含可离线打印/存 PDF。

两条数据路径共用同一套 SQL 模板（``{U}`` 为用户表前缀）：
  * 学生自查：当前会话库（个人库已 ATTACH 主库，未限定表名自动解析），U=""
  * 管理员看指定学生：主库连接 ATTACH 学生库，U="u{id}."（questions 在主库）
"""

from __future__ import annotations

import datetime as _dt
import html as _html
from typing import Any, Callable

QueryFn = Callable[[str, tuple], list[dict]]


def collect_weekly(query: QueryFn, table_prefix: str = "") -> dict[str, Any]:
    """收集近 7 天学情数据。query(sql, params) -> list[dict]。"""
    U = table_prefix
    today = _dt.date.today()
    d7 = (today - _dt.timedelta(days=6)).isoformat()          # 含今天共 7 天
    d14 = (today - _dt.timedelta(days=13)).isoformat()
    now_iso = _dt.datetime.now().isoformat()

    def _one(sql: str, params: tuple = ()) -> dict:
        rows = query(sql, params)
        return rows[0] if rows else {}

    week = _one(f"SELECT COUNT(*) AS c, COALESCE(SUM(is_correct),0) AS k "
                f"FROM {U}attempts WHERE created_at >= ?", (d7,))
    prev = _one(f"SELECT COUNT(*) AS c, COALESCE(SUM(is_correct),0) AS k "
                f"FROM {U}attempts WHERE created_at >= ? AND created_at < ?", (d14, d7))

    daily_rows = query(
        f"SELECT substr(created_at,1,10) AS d, COUNT(*) AS c, "
        f"COALESCE(SUM(is_correct),0) AS k "
        f"FROM {U}attempts WHERE created_at >= ? GROUP BY d", (d7,))
    daily_map = {r["d"]: r for r in daily_rows}
    daily = []
    for i in range(7):
        day = today - _dt.timedelta(days=6 - i)
        r = daily_map.get(day.isoformat(), {})
        daily.append({
            "date": day.isoformat(),
            "label": f"{day.month}/{day.day}",
            "count": int(r.get("c", 0) or 0),
            "correct": int(r.get("k", 0) or 0),
        })

    categories = query(
        f"SELECT q.category AS cat, COUNT(*) AS c, "
        f"COALESCE(SUM(a.is_correct),0) AS k "
        f"FROM {U}attempts a JOIN questions q ON q.id = a.question_id "
        f"WHERE a.created_at >= ? AND q.category IS NOT NULL AND q.category != '' "
        f"GROUP BY q.category HAVING COUNT(*) >= 2 "
        f"ORDER BY CAST(COALESCE(SUM(a.is_correct),0) AS REAL)/COUNT(*) ASC LIMIT 8",
        (d7,))

    due = _one(f"SELECT COUNT(*) AS c FROM {U}memory_states "
               f"WHERE is_due = 1 AND next_review <= ?", (now_iso,))
    streak_row = _one(f"SELECT current_streak AS s FROM {U}user_stats LIMIT 1")

    total = int(week.get("c", 0) or 0)
    correct = int(week.get("k", 0) or 0)
    prev_total = int(prev.get("c", 0) or 0)
    return {
        "period": f"{d7} ~ {today.isoformat()}",
        "total": total,
        "correct": correct,
        "accuracy": (correct / total) if total else 0.0,
        "prev_total": prev_total,
        "delta": total - prev_total,
        "daily": daily,
        "categories": [
            {"name": r["cat"], "count": int(r["c"]), "correct": int(r["k"]),
             "accuracy": (int(r["k"]) / int(r["c"])) if int(r["c"]) else 0.0}
            for r in categories
        ],
        "due_reviews": int(due.get("c", 0) or 0),
        "streak": int(streak_row.get("s", 0) or 0),
    }


def _summary_line(data: dict[str, Any]) -> str:
    """纯规则的一句话总结——诚实陈述，不吹不黑。"""
    total, acc, delta = data["total"], data["accuracy"], data["delta"]
    if total == 0:
        return "本周没有练习记录，建议每天安排 20 分钟保持手感。"
    parts = [f"本周共完成 {total} 题，正确率 {acc:.0%}"]
    if delta > 0:
        parts.append(f"较上周多做 {delta} 题，练习量在上升")
    elif delta < 0:
        parts.append(f"较上周少做 {abs(delta)} 题，注意保持节奏")
    if data["categories"]:
        weakest = data["categories"][0]
        if weakest["accuracy"] < 0.6:
            parts.append(f"「{weakest['name']}」正确率 {weakest['accuracy']:.0%}，是当前最需要补强的模块")
    if data["due_reviews"] > 10:
        parts.append(f"有 {data['due_reviews']} 道错题到了复习时间，建议本周优先清掉")
    return "；".join(parts) + "。"


def render_weekly_html(data: dict[str, Any], branding: dict[str, str],
                       display_name: str) -> str:
    """渲染打印友好的周报 HTML（自包含、零外部资源）。"""
    esc = _html.escape
    brand_name = esc(branding.get("name") or "Apex")
    tagline = esc(branding.get("tagline") or "")

    max_daily = max((d["count"] for d in data["daily"]), default=0) or 1
    bars = "".join(
        f'<div class="bar-col"><div class="bar-wrap">'
        f'<div class="bar" style="height:{max(4, round(d["count"] / max_daily * 72))}px" '
        f'title="{d["count"]} 题"></div></div>'
        f'<div class="bar-num">{d["count"] or ""}</div>'
        f'<div class="bar-label">{d["label"]}</div></div>'
        for d in data["daily"]
    )

    if data["categories"]:
        cat_rows = "".join(
            f'<tr><td>{esc(c["name"])}</td><td>{c["count"]}</td>'
            f'<td>{c["correct"]}</td><td class="{ "weak" if c["accuracy"] < 0.6 else "" }">'
            f'{c["accuracy"]:.0%}</td></tr>'
            for c in data["categories"]
        )
        cat_table = (f'<table><thead><tr><th>模块</th><th>做题</th><th>答对</th>'
                     f'<th>正确率</th></tr></thead><tbody>{cat_rows}</tbody></table>')
    else:
        cat_table = '<p class="muted">本周单模块练习量不足，暂无分模块统计。</p>'

    return f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{brand_name} · 学情周报 · {esc(display_name)}</title>
<style>
body{{font-family:-apple-system,"PingFang SC","Noto Sans SC",sans-serif;max-width:760px;
  margin:2rem auto;padding:0 1.5rem;color:#111;line-height:1.7}}
.head{{display:flex;justify-content:space-between;align-items:baseline;
  border-bottom:3px solid #111;padding-bottom:.6rem}}
.brand{{font-size:1.4rem;font-weight:700}}
.brand small{{font-weight:400;color:#666;margin-left:.5rem;font-size:.85rem}}
h1{{font-size:1.15rem;margin:1.2rem 0 .2rem}}
.meta{{color:#666;font-size:.9rem}}
.stats{{display:flex;gap:1rem;margin:1.2rem 0}}
.stat{{flex:1;border:1px solid #ddd;border-radius:8px;padding:.7rem .9rem}}
.stat b{{display:block;font-size:1.5rem}}
.stat span{{color:#666;font-size:.82rem}}
.chart{{display:flex;gap:.5rem;align-items:flex-end;margin:.8rem 0 1.4rem}}
.bar-col{{flex:1;text-align:center}}
.bar-wrap{{height:76px;display:flex;align-items:flex-end;justify-content:center}}
.bar{{width:60%;background:#4a6cf7;border-radius:3px 3px 0 0;min-height:4px}}
.bar-num{{font-size:.75rem;color:#444;margin-top:2px}}
.bar-label{{font-size:.75rem;color:#888}}
table{{width:100%;border-collapse:collapse;margin:.6rem 0 1.2rem;font-size:.92rem}}
th,td{{border:1px solid #ddd;padding:.4rem .6rem;text-align:left}}
th{{background:#f5f6fa}}
.weak{{color:#c0392b;font-weight:600}}
.summary{{background:#f5f6fa;border-left:4px solid #4a6cf7;padding:.8rem 1rem;
  border-radius:0 8px 8px 0;margin:1.2rem 0}}
.muted{{color:#888}}
.foot{{margin-top:2rem;padding-top:.6rem;border-top:1px solid #ddd;color:#999;
  font-size:.8rem;display:flex;justify-content:space-between}}
@media print{{body{{margin:0 auto}}.no-print{{display:none}}}}
</style></head><body>
<div class="head"><div class="brand">{brand_name}<small>{tagline}</small></div>
<div class="meta">学情周报 · {esc(data["period"])}</div></div>
<h1>学员：{esc(display_name)}</h1>
<div class="stats">
<div class="stat"><b>{data["total"]}</b><span>本周做题（上周 {data["prev_total"]}）</span></div>
<div class="stat"><b>{data["accuracy"]:.0%}</b><span>本周正确率</span></div>
<div class="stat"><b>{data["streak"]}</b><span>连续学习天数</span></div>
<div class="stat"><b>{data["due_reviews"]}</b><span>待复习错题</span></div>
</div>
<h1>每日练习量</h1>
<div class="chart">{bars}</div>
<h1>分模块正确率（正确率低→高）</h1>
{cat_table}
<div class="summary"><b>本周小结</b><br>{esc(_summary_line(data))}</div>
<div class="foot"><span>{brand_name} 学情系统自动生成</span>
<span>打印或右键另存为 PDF 发送家长</span></div>
<script>/* 打印按钮场景下自动聚焦 */</script>
</body></html>"""
