#!/usr/bin/env python3
"""AI 供应商健康探针（挂 cron，建议每 5 分钟一次）。

用法：
    */5 * * * * cd /path/to/apex && .venv/bin/python scripts/ai_health_check.py --quiet

产出 .apex-data/ai_health.json，主应用与设置页可直接读取。

与常见方案的差异（有意为之）：
    · **不硬编码供应商清单**——直接复用 AIRouter 的注册表与密钥解析，
      否则新增/删除供应商时探针清单必然与实现脱节（本项目已吃过多次亏）。
    · **探针只打已配置密钥的供应商**，避免对没配 Key 的家不断打无效请求。
    · 探测用最省的一次调用（十几个 token），成本可忽略；免费档更是零成本。
    · 连续失败达阈值才判定 down（防抖），避免一次网络抖动就告警。
"""
from __future__ import annotations

import argparse
import datetime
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

DATA = Path(os.environ["APEX_DATA_DIR"])
STATE = DATA / "ai_health.json"
PROBE_PROMPT = "1+1=?只回答数字。"
TIMEOUT = 20
FAIL_THRESHOLD = 3       # 连续失败几次才判 down（防抖）
SLOW_LATENCY = 8.0       # 超过多少秒算"慢"


def _load_state() -> dict:
    if STATE.exists():
        try:
            return json.loads(STATE.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            pass
    return {}


def probe_provider(router, provider: str, model: str) -> dict:
    """对单个供应商发一次最小请求。"""
    import httpx
    key = router._provider_key(provider)          # noqa: SLF001
    base = router._provider_base_url(provider)    # noqa: SLF001
    if not key or not base:
        return {"status": "unconfigured"}
    t0 = time.time()
    try:
        r = httpx.post(
            f"{base.rstrip('/')}/chat/completions",
            headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
            json={"model": model, "messages": [{"role": "user", "content": PROBE_PROMPT}],
                  "max_tokens": 8, "temperature": 0},
            timeout=TIMEOUT, trust_env=False)
        latency = round(time.time() - t0, 2)
        if r.status_code == 200:
            return {"status": "healthy", "latency": latency}
        if r.status_code == 429:
            return {"status": "rate_limited", "latency": latency, "code": 429}
        return {"status": "degraded", "latency": latency, "code": r.status_code,
                "detail": r.text[:120]}
    except Exception as exc:  # noqa: BLE001
        return {"status": "down", "latency": round(time.time() - t0, 2),
                "error": type(exc).__name__ + ": " + str(exc)[:100]}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args()

    from apex_web.core.cockpit import AIRouter, get_airouter
    router = get_airouter()
    prev = _load_state()
    prev_fails = (prev.get("consecutive_failures") or {})

    results: dict[str, dict] = {}
    fails: dict[str, int] = {}
    # 供应商清单直接来自注册表——绝不在本文件里另存一份
    for provider, preset in AIRouter._API_PRESET_MODELS.items():  # noqa: SLF001
        model = preset.get("fast") or preset.get("strong")
        if not model:
            continue
        res = probe_provider(router, provider, model)
        if res["status"] == "unconfigured":
            continue
        results[provider] = res
        bad = res["status"] in ("down", "degraded")
        fails[provider] = (prev_fails.get(provider, 0) + 1) if bad else 0
        res["consecutive_failures"] = fails[provider]
        res["alarm"] = fails[provider] >= FAIL_THRESHOLD
        if res["status"] == "healthy" and res.get("latency", 0) > SLOW_LATENCY:
            res["slow"] = True

    usable = [p for p, r in results.items()
              if r["status"] in ("healthy", "rate_limited")]
    state = {
        "checked_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "providers": results,
        "consecutive_failures": fails,
        "usable_providers": usable,
        # 全挂 = 系统必须降级（判题走规则引擎 / 解答题转学生自评）
        "all_down": bool(results) and not usable,
    }
    DATA.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")

    if not args.quiet:
        print(f"探测时间：{state['checked_at']}")
        for p, r in results.items():
            extra = ""
            if r.get("latency") is not None:
                extra += f" {r['latency']}s"
            if r.get("code"):
                extra += f" HTTP{r['code']}"
            if r.get("alarm"):
                extra += "  ⚠️连续失败达阈值"
            if r.get("slow"):
                extra += "  ⚠️响应偏慢"
            print(f"  {p:10s} {r['status']:14s}{extra}")
        if not results:
            print("  （没有已配置密钥的供应商）")
        elif state["all_down"]:
            print("\n🚨 所有 AI 供应商不可用——系统应降级为规则判题 / 学生自评")
    return 2 if state["all_down"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
