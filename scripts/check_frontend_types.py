#!/usr/bin/env python3
"""前端类型检查门禁（棘轮式：只许减少，不许增加）。

用法：
    .venv/bin/python scripts/check_frontend_types.py            # 检查
    .venv/bin/python scripts/check_frontend_types.py --accept   # 把当前数量设为新基线

为什么不是"有错就拦"：
    本项目前端是 15000 行无构建步骤的原生 JS，开启 checkJs 后存量报错 280+，
    其中绝大多数是 DOM 类型收窄噪声（querySelector 返回 Element 而代码用了
    .value/.dataset）而非真缺陷。若按"有错即拦"设门禁，第一天就会被关掉，
    等于没有检查。棘轮门禁保证**新代码不引入新类型错误**，存量可以慢慢降，
    这是给遗留代码引入静态检查的标准做法。
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BASELINE = ROOT / "reports" / "ts_baseline.json"
TSC = ROOT / "node_modules" / ".bin" / "tsc"


def run_tsc() -> tuple[int, Counter]:
    if not TSC.exists():
        print("未安装 typescript（npm install --no-save typescript@5），跳过检查")
        return -1, Counter()
    r = subprocess.run([str(TSC), "--project", "jsconfig.json", "--noEmit"],
                       cwd=ROOT, capture_output=True, text=True, timeout=900)
    lines = [ln for ln in (r.stdout or "").splitlines() if "error TS" in ln]
    per_file = Counter()
    for ln in lines:
        m = re.match(r"^([^(]+)\(", ln)
        if m:
            per_file[m.group(1)] += 1
    return len(lines), per_file


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--accept", action="store_true", help="把当前错误数设为新基线")
    args = ap.parse_args()

    total, per_file = run_tsc()
    if total < 0:
        return 0

    BASELINE.parent.mkdir(exist_ok=True)
    old = {}
    if BASELINE.exists():
        try:
            old = json.loads(BASELINE.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            old = {}
    baseline = int(old.get("total", -1))

    print(f"类型错误总数：{total}（基线 {baseline if baseline >= 0 else '未设置'}）")
    for f, n in per_file.most_common(8):
        print(f"   {n:4d}  {f}")

    if args.accept or baseline < 0:
        BASELINE.write_text(json.dumps(
            {"total": total, "per_file": dict(per_file)},
            ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"\n已将基线设为 {total}")
        return 0

    if total > baseline:
        print(f"\n❌ 类型错误增加了 {total - baseline} 个——新代码引入了新的类型问题")
        old_pf = old.get("per_file", {})
        for f, n in per_file.most_common():
            if n > old_pf.get(f, 0):
                print(f"   ↑ {f}: {old_pf.get(f, 0)} → {n}")
        return 1
    if total < baseline:
        print(f"\n✅ 类型错误减少了 {baseline - total} 个，更新基线")
        BASELINE.write_text(json.dumps(
            {"total": total, "per_file": dict(per_file)},
            ensure_ascii=False, indent=2), encoding="utf-8")
        return 0
    print("\n✅ 与基线持平")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
