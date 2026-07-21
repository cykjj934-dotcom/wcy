#!/usr/bin/env python3
"""存量题目知识点标注（一次性补齐；之后新题入库自动触发）。

用法：
    .venv/bin/python scripts/backfill_knowledge_points.py [--limit N] [--dry-run]
"""
from __future__ import annotations

import argparse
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
from apex_web.core import kp_tagger  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0, help="只处理前 N 题（0=全部）")
    ap.add_argument("--dry-run", action="store_true", help="只标注不写库")
    args = ap.parse_args()

    db = Database(str(ROOT / ".apex-data" / "knowledge.db"))
    kps, cats = kp_tagger.load_taxonomy(db)
    items = kp_tagger.untagged_questions(db)
    if args.limit:
        items = items[: args.limit]
    print(f"知识点树 {len(kps)} 个 / 规范分类 {len(cats)} 个 / 待标注 {len(items)} 题")
    if not items:
        return 0

    t0 = time.time()
    ok = conflict = fail = 0
    for i, it in enumerate(items, 1):
        try:
            tagging = kp_tagger.tag_question(it["content"], it["answer"], kps, cats)
        except Exception as exc:  # noqa: BLE001
            print(f"  [{i}/{len(items)}] #{it['id']} 异常：{exc}")
            fail += 1
            continue
        if not tagging:
            fail += 1
            continue
        if tagging.get("verified") == "conflict":
            conflict += 1
        elif not args.dry_run and kp_tagger.apply_tagging(db, it["id"], tagging):
            ok += 1
        elif args.dry_run:
            ok += 1
        if i % 20 == 0 or i == len(items):
            el = time.time() - t0
            print(f"  [{i}/{len(items)}] 成功 {ok} 冲突 {conflict} 失败 {fail} "
                  f"| 已用 {el/60:.1f} 分钟，预计剩余 {(el/i)*(len(items)-i)/60:.1f} 分钟")
    print(f"\n完成：成功 {ok}，冲突待确认 {conflict}，失败 {fail}，"
          f"耗时 {(time.time()-t0)/60:.1f} 分钟")
    print(f"剩余未标注：{kp_tagger.untagged_count(db)} 题")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
