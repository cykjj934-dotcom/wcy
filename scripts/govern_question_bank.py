#!/usr/bin/env python3
"""题库治理批处理脚本（v7.0）。

对存量题库批量执行：知识点标注 / 分类归一（12 大模块）/ 难度 / 题型 /
解答题 Rubric 生成。**消耗 API 额度**，请在配好 API Key 后由管理员运行。

用法：
    # 先干跑（只统计不写库，估算规模与命中率）
    uv run python scripts/govern_question_bank.py --dry-run
    # 正式治理缺分类的题（增量，省额度）
    uv run python scripts/govern_question_bank.py --limit 400
    # 全量重标（含已分类的题）
    uv run python scripts/govern_question_bank.py --all --limit 1000

依赖运行环境已配置 API Key（环境变量 APEX_API_KEY 或设置页已存）。
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path


def main() -> int:
    ap = argparse.ArgumentParser(description="题库治理批处理")
    ap.add_argument("--dry-run", action="store_true", help="只统计不写库")
    ap.add_argument("--all", action="store_true", help="处理全部题（默认仅缺分类的题）")
    ap.add_argument("--limit", type=int, default=500, help="本次最多处理题数")
    ap.add_argument("--no-rubric", action="store_true", help="跳过解答题 Rubric 生成")
    ap.add_argument("--data-dir", default="", help="数据目录（默认取 .apex-data / 环境变量）")
    args = ap.parse_args()

    if args.data_dir:
        import os
        os.environ["APEX_DATA_DIR"] = args.data_dir

    # 主库连接
    from apex_web.api.context import get_main_db, set_app
    from apex_main import ApexApp
    from apex_web.core.cockpit import get_airouter
    from apex_web.core.content_tagger import run_batch

    app = ApexApp()
    app.initialize()
    set_app(app)
    db = get_main_db()
    router = get_airouter()

    if not router.api_ready:
        print("✗ API 未就绪：请先在设置页填入 API Key（智谱 GLM 免费）或设 APEX_API_KEY", file=sys.stderr)
        return 2

    def progress(done: int, total: int) -> None:
        if done % 10 == 0 or done == total:
            print(f"  进度 {done}/{total}", flush=True)

    print(f"开始题库治理（dry_run={args.dry_run}, all={args.all}, limit={args.limit}）…")
    stats = run_batch(
        db, router,
        limit=args.limit,
        only_missing=not args.all,
        do_rubric=not args.no_rubric,
        dry_run=args.dry_run,
        progress=progress,
    )
    print("\n=== 治理结果 ===")
    print(f"  扫描题目 : {stats['total']}")
    print(f"  成功标注 : {stats['tagged']}")
    print(f"  生成 Rubric: {stats['rubrics']}")
    print(f"  跳过     : {stats['skipped']}")
    if args.dry_run:
        print("  （dry-run 未写库；去掉 --dry-run 正式执行）")
    return 0


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "apex-web"))
    raise SystemExit(main())
