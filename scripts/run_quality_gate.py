#!/usr/bin/env python3
"""质量门禁：全量测试 + 判题准确率评测，结果落盘供审计文档读取。

用法：
    .venv/bin/python scripts/run_quality_gate.py            # 跑全部
    .venv/bin/python scripts/run_quality_gate.py --judge    # 只跑判题评测

产出 reports/quality.json，字段：
    tests_total / tests_passed / tests_failed / pass_rate
    judge_total / judge_accuracy / judge_false_negative / judge_false_positive
    generated_at

判题评测采用"黄金集"思路，但**黄金集从真实题库自动构造**而不是人工维护 50 道：
  · 正样本：原样输入标准答案 → 必须判对（自洽性）
  · 负样本：输入另一道题的答案 → 必须判错（不能放水）
这两类样本的正确判定是无争议的，无需任何人工确认，且随题库自动扩容。
误杀率（把对的判错）与漏放率（把错的判对）分别对应两类样本的失败率。
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
import random
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for pkg in ROOT.glob("apex-*"):
    if pkg.is_dir():
        sys.path.insert(0, str(pkg))
os.environ.setdefault("APEX_DATA_DIR", str(ROOT / ".apex-data"))

REPORTS = ROOT / "reports"
OUT = REPORTS / "quality.json"

# 门禁阈值
MIN_ACCURACY = 0.95        # 判题准确率下限
MAX_FALSE_NEGATIVE = 0.02  # 误杀率上限（把学生做对的判错——最伤信任）


def run_tests() -> dict[str, object]:
    """跑全量测试并解析 junit XML。

    不解析 pytest 的文字摘要——实测非 TTY 环境下 "N passed" 这行不进
    捕获到的 stdout（此前据此解析，审计文档里的测试数恒为 0）。
    junit XML 是结构化产物，与终端渲染无关，稳定可靠。
    """
    import xml.etree.ElementTree as ET

    print("[1/2] 运行全量测试…")
    REPORTS.mkdir(exist_ok=True)
    xml_path = REPORTS / "test_results.xml"
    subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider",
         f"--junitxml={xml_path}"],
        cwd=ROOT, capture_output=True, text=True, timeout=1800)
    if not xml_path.exists():
        print("      未产出 junit 报告")
        return {"tests_total": 0, "tests_passed": 0, "tests_failed": 0, "pass_rate": 0.0}
    root = ET.parse(xml_path).getroot()
    suite = root.find("testsuite") if root.tag == "testsuites" else root
    total = int(suite.get("tests", 0))
    failed = int(suite.get("failures", 0)) + int(suite.get("errors", 0))
    skipped = int(suite.get("skipped", 0))
    passed = total - failed - skipped
    print(f"      通过 {passed} / 失败 {failed} / 跳过 {skipped}（共 {total}）")
    return {"tests_total": total, "tests_passed": passed, "tests_failed": failed,
            "tests_skipped": skipped,
            "pass_rate": round(passed / (total - skipped), 4) if total - skipped else 0.0}


def run_judge_eval(sample: int = 120) -> dict[str, object]:
    """判题准确率评测（自洽正样本 + 串答案负样本）。"""
    print("[2/2] 判题准确率评测…")
    from apex_db import Database
    from apex_web.core.practice import check_answer

    db = Database(str(ROOT / ".apex-data" / "knowledge.db"))
    rows = db.query_all(
        "SELECT id, answer FROM questions "
        "WHERE question_type IN ('fill','single_choice','multi_choice') "
        "AND TRIM(COALESCE(answer,'')) != ''")
    if not rows:
        return {}
    rows = list(rows)[:sample]
    rnd = random.Random(20260720)

    pos_ok = pos_n = neg_ok = neg_n = 0
    for r in rows:
        std = (r["answer"] or "").strip()
        # 正样本：标准答案原样输入必须判对
        pos_n += 1
        try:
            if check_answer(db, r["id"], std, allow_ai=False).get("correct") is True:
                pos_ok += 1
        except Exception:  # noqa: BLE001
            pass
        # 负样本：别的题的答案必须判错
        other = rnd.choice(rows)
        alt = (other["answer"] or "").strip()
        if other["id"] == r["id"] or alt == std:
            continue
        neg_n += 1
        try:
            if check_answer(db, r["id"], alt, allow_ai=False).get("correct") is not True:
                neg_ok += 1
        except Exception:  # noqa: BLE001
            pass

    total = pos_n + neg_n
    acc = (pos_ok + neg_ok) / total if total else 0.0
    fn = 1 - (pos_ok / pos_n) if pos_n else 0.0     # 误杀：对的判错
    fp = 1 - (neg_ok / neg_n) if neg_n else 0.0     # 漏放：错的判对
    print(f"      准确率 {acc:.1%}｜误杀率 {fn:.1%}｜漏放率 {fp:.1%}")
    return {"judge_total": total, "judge_accuracy": round(acc, 4),
            "judge_false_negative": round(fn, 4), "judge_false_positive": round(fp, 4)}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--judge", action="store_true", help="只跑判题评测")
    ap.add_argument("--no-gate", action="store_true", help="不因未达标返回非零码")
    args = ap.parse_args()

    data: dict[str, object] = {}
    if not args.judge:
        data.update(run_tests())
    data.update(run_judge_eval())
    data["generated_at"] = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")

    REPORTS.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n已写入 {OUT.relative_to(ROOT)}")

    failures = []
    if data.get("tests_failed"):
        failures.append(f"测试未全绿（失败 {data['tests_failed']} 个）")
    if (acc := data.get("judge_accuracy")) is not None and acc < MIN_ACCURACY:
        failures.append(f"判题准确率 {acc:.1%} < 门禁 {MIN_ACCURACY:.0%}")
    if (fn := data.get("judge_false_negative")) is not None and fn > MAX_FALSE_NEGATIVE:
        failures.append(f"误杀率 {fn:.1%} > 门禁 {MAX_FALSE_NEGATIVE:.0%}")
    if failures:
        print("\n⚠️ 门禁未通过：")
        for f in failures:
            print("   -", f)
        return 0 if args.no_gate else 1
    print("\n✅ 门禁通过")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
