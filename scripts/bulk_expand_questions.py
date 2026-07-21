#!/usr/bin/env python3
"""批量扩充选择题/填空题/解答题——覆盖题量不足的知识点。

背景：105 个规范知识点里 35 个零题、33 个≤2题，选择题全库仅 14 道
（模考新高考结构 8单选+3多选填不满）。本脚本对每个题量不足的知识点调用
`ai_generate.generate_for_topic`（已有自洽校验：独立复解一遍，声称答案与
复解不一致就整批弃掉，不入库）批量补题。

**性能提醒（2026-07 实测 Agnes API）**：单次生成调用 10~46 秒不等（免费层
排队，波动大），每个知识点一次 generate_for_topic 内部是生成+自洽校验两次
调用，实测单次完整流程可达 130+ 秒。68 个目标知识点预计耗时 1.5~3 小时。
这是真实网络调用的诚实预估，不是"应该很快"的乐观猜测。

可断点续跑：已达到 MIN_PER_TARGET 题量的知识点会被跳过，中断后重新运行
会自动跳过已完成的、继续未完成的。

用法：
    .venv/bin/python scripts/bulk_expand_questions.py [--min N] [--limit N] [--dry-run]
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for pkg in ROOT.glob("apex-*"):
    if pkg.is_dir():
        sys.path.insert(0, str(pkg))
os.environ.setdefault("APEX_DATA_DIR", str(ROOT / ".apex-data"))

from apex_db import Database  # noqa: E402
from apex_web.core import ai_generate  # noqa: E402

PROGRESS_FILE = ROOT / "reports" / "bulk_expand_progress.json"
MIN_PER_TARGET_DEFAULT = 4     # 每个知识点扩到至少几题
COUNT_PER_CALL = 3             # 每次 API 调用要求生成几道（分摊自洽校验成本）


def targets(db: Database, min_per_target: int) -> list[dict]:
    """题量不足的知识点，按当前题量升序（最缺的先补）。

    排除"伞节点"（name == category 的顶层分类占位符，如「基础工具」自身）——
    对着一个笼统的伞节点出题，提示词目标模糊，产出质量差；真正该补的是
    它下面的叶子知识点。
    """
    rows = db.query_all("""
        SELECT kt.id, kt.name, kt.category, COUNT(DISTINCT qk.question_id) c
        FROM knowledge_tags kt
        LEFT JOIN question_knowledge qk ON qk.knowledge_id = kt.id
        WHERE kt.name != kt.category
        GROUP BY kt.id
        HAVING c < ?
        ORDER BY c ASC, kt.id ASC
    """, (min_per_target,))
    return [{"id": int(r["id"]), "name": r["name"], "category": r["category"],
             "current": int(r["c"])} for r in rows]


def _write_progress(state: dict) -> None:
    PROGRESS_FILE.parent.mkdir(exist_ok=True)
    PROGRESS_FILE.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--min", type=int, default=MIN_PER_TARGET_DEFAULT,
                    help=f"每个知识点扩到至少几题（默认 {MIN_PER_TARGET_DEFAULT}）")
    ap.add_argument("--limit", type=int, default=0, help="只处理前 N 个目标（0=全部）")
    ap.add_argument("--dry-run", action="store_true", help="只打印目标列表，不真的调用 AI")
    args = ap.parse_args()

    db = Database(str(ROOT / ".apex-data" / "knowledge.db"))
    todo = targets(db, args.min)
    if args.limit:
        todo = todo[: args.limit]

    print(f"目标知识点：{len(todo)} 个（每个扩到 ≥{args.min} 题，单批 {COUNT_PER_CALL} 道）")
    if args.dry_run:
        for t in todo:
            print(f"  [{t['category']}] {t['name']}: 当前 {t['current']} 题")
        return 0
    if not todo:
        print("没有需要扩充的知识点")
        return 0

    state = {"total": len(todo), "done": 0, "created_total": 0, "failed": 0,
             "started_at": time.strftime("%Y-%m-%d %H:%M:%S"), "current": None,
             "results": []}
    _write_progress(state)

    t0 = time.time()
    for i, t in enumerate(todo, 1):
        state["current"] = f"[{t['category']}] {t['name']}"
        _write_progress(state)
        need = args.min - t["current"]
        try:
            result = ai_generate.generate_for_topic(
                db, category=t["category"], sub_category=t["name"],
                count=min(COUNT_PER_CALL, max(1, need)),
                use_web=False,       # 跳过联网检索——纯增益素材，省一轮网络延迟
                skip_cooldown=True,  # 脚本顺序调用，不受前端防抖限制
            )
        except Exception as exc:  # noqa: BLE001
            result = {"ok": False, "created": 0, "reason": f"异常：{exc}"}

        created = result.get("created", 0)
        state["done"] += 1
        state["created_total"] += created
        if not result.get("ok"):
            state["failed"] += 1
        state["results"].append({
            "name": t["name"], "category": t["category"],
            "created": created, "reason": result.get("reason", ""),
        })
        _write_progress(state)

        elapsed = time.time() - t0
        eta_min = (elapsed / i) * (len(todo) - i) / 60
        status = f"+{created}题" if result.get("ok") else f"跳过（{result.get('reason', '')[:40]}）"
        print(f"  [{i}/{len(todo)}] {t['category']}·{t['name']}: {status} "
              f"| 累计新增 {state['created_total']} 题 | 已用 {elapsed/60:.1f}分 "
              f"预计剩余 {eta_min:.1f}分")

    state["current"] = None
    state["finished_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
    _write_progress(state)
    print(f"\n完成：处理 {state['done']} 个知识点，新增 {state['created_total']} 题，"
          f"失败/跳过 {state['failed']} 个，耗时 {(time.time()-t0)/60:.1f} 分钟")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
