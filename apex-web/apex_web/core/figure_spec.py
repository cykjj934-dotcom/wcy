"""真题级配图：让强模型把题目条件算成结构化坐标规格，交给确定性渲染器绘制。

为什么不让模型直接写 matplotlib 代码（旧 _generate_figure_via_ai 的做法）：那要求模型
同时做「读懂几何 + 算坐标 + 写对绘图代码」，弱模型几乎必然出烂图（点错位、丢条件、
乱画通用示意图）。这里把任务缩小为**只算坐标**——模型输出一份 FigureSpec（具名点的
真实坐标 + 棱/面/直角标记），由 apex_graphics.spec_plot 忠实绘制。质量由渲染器保证。

产出规格见 apex_graphics.spec_plot.plot_spec 的文档。本模块负责：构造提示词、调用模型、
宽容解析 JSON、**严格校验**（点坐标有限、棱引用真实点、维数一致），坏规格一律丢弃返回
None（宁可无图走占位，也不出错图）。
"""

from __future__ import annotations

import math
import re
from typing import Any

from apex_logger import get_logger

_logger = get_logger("apex.figure_spec")

# 少样本示范：一道典型立体几何题 → 规格。示范"如何选坐标系让条件自然成立"。
# 规格生成的最大尝试次数。第 2 次会带上首次的拒收理由重算（见 generate_figure_spec）。
# 不宜再多：免费档限流紧张，每多一次都是一次完整的大模型往返。
_SPEC_MAX_ATTEMPTS = 2

_EXAMPLE = (
    '题目：如图，在三棱锥 P-ABC 中，PA⊥底面 ABC，AB=AC=2，∠BAC=60°，D 为 BC 中点。\n'
    '规格：{"kind":"solid",'
    '"points":{"A":[0,0,0],"B":[2,0,0],"C":[1,1.732,0],"P":[0,0,2],"D":[1.5,0.866,0]},'
    '"edges":[["P","A"],["P","B"],["P","C"],["A","B"],["A","C"],["B","C"],["P","D"],["A","D"]],'
    '"faces":[["A","B","C"],["P","A","B"],["P","A","C"],["P","B","C"]],'
    '"right_angles":[{"at":"A","a":"P","b":"B"},{"at":"D","a":"A","b":"B"}],'
    '"title":"三棱锥 P-ABC"}'
)

_PROMPT = """你是高考数学作图助手。把下面的题目转成【结构化配图规格 JSON】，供程序精确绘制真题级配图。

规则：
1. 为每个字母顶点计算满足题目**所有**条件的坐标（立体用三维、平面用二维；右手系，底面尽量放在 z=0）。
   题中出现的中点、垂足等额外点也要算出坐标并命名。
2. 巧选坐标系让条件自然成立：如"PA⊥底面"就把 A 放原点、P 放 A 正上方 (0,0,h)；
   给定角与边长就用它们算另一顶点坐标。数值可保留 3 位小数（如 √3≈1.732）。
3. 字段：points(必填,名→坐标)、edges(要连的棱)、faces(立体的面,用于遮挡判定)、
   right_angles(直角标记,{{"at":顶点,"a":一端,"b":另一端}})、dashed(辅助虚线)、
   equal_marks(平面等长线段分组)、title。
   **棱/面要列全**：棱柱要连上下底所有对应竖棱（如 A-A1、B-B1、C-C1）与上下底各边；
   棱锥要连顶点到底面每个顶点、以及底面各边。faces 覆盖每个侧面与底面。
4. **只输出一个 JSON 对象**，不要 ```、不要任何解释文字。若题目没有可画的确定几何图形（纯代数/纯文字），输出 {{"points":{{}}}}。

示范：
{example}

题目：{content}
规格："""


def _tolerant_json(s: str) -> Any:
    """宽容解析：先原样，失败则把 LaTeX 式非法转义补成双反斜杠。"""
    import json
    try:
        return json.loads(s)
    except Exception:  # noqa: BLE001
        fixed = re.sub(
            r'\\\\|\\(?!["/bfnrt]|u[0-9a-fA-F]{4})',
            lambda m: m.group(0) if m.group(0) == "\\\\" else "\\\\", s,
        )
        return json.loads(fixed)


def _extract_spec(reply: str) -> dict[str, Any] | None:
    text = (reply or "").strip()
    candidates = [text]
    m = re.search(r"```(?:json)?\s*([\s\S]*?)```", text)
    if m:
        candidates.append(m.group(1).strip())
    m = re.search(r"\{[\s\S]*\}", text)
    if m:
        candidates.append(m.group(0))
    for cand in candidates:
        try:
            obj = _tolerant_json(cand)
        except Exception:  # noqa: BLE001
            continue
        if isinstance(obj, dict):
            return obj
    return None


def validate_spec(spec: Any, *, reasons: list[str] | None = None) -> dict[str, Any] | None:
    """校验并规整规格；不合格返回 None。

    要求：≥3 个具名点、坐标为 2/3 维有限数、维数一致、edges/faces 只引用已存在的点。
    这是防止"错图/半成品图"落库的最后一道闸。

    reasons：可选的收集器，装人话版拒收理由。弱模型（免费档只剩最老的一档时）
    经常"结构对、坐标错"，把理由回喂给模型重算一版的命中率远高于裸重试——
    见 :func:`generate_figure_spec` 的重试闭环。
    """
    def _fail(msg: str) -> None:
        if reasons is not None:
            reasons.append(msg)
        return None

    if not isinstance(spec, dict):
        return _fail("规格不是 JSON 对象")
    raw_pts = spec.get("points")
    if not isinstance(raw_pts, dict) or len(raw_pts) < 3:
        return _fail("points 至少要有 3 个具名点")
    points: dict[str, list[float]] = {}
    dims: set[int] = set()
    for name, coord in raw_pts.items():
        if not isinstance(coord, (list, tuple)) or len(coord) not in (2, 3):
            return None
        try:
            vec = [float(c) for c in coord]
        except (TypeError, ValueError):
            return None
        if not all(math.isfinite(c) for c in vec):
            return None
        points[str(name)] = vec
        dims.add(len(vec))
    if len(dims) != 1:  # 维数必须一致（不能混 2D/3D）
        return None
    names = set(points)

    def _clean_edges(key: str) -> list[list[str]]:
        out = []
        for e in spec.get(key) or []:
            if isinstance(e, (list, tuple)) and len(e) == 2 and e[0] in names and e[1] in names:
                out.append([str(e[0]), str(e[1])])
        return out

    faces = [
        [str(n) for n in f]
        for f in (spec.get("faces") or [])
        if isinstance(f, (list, tuple)) and len(f) >= 3 and all(n in names for n in f)
    ]
    right = [
        {"at": str(r["at"]), "a": str(r["a"]), "b": str(r["b"])}
        for r in (spec.get("right_angles") or [])
        if isinstance(r, dict) and {"at", "a", "b"} <= set(r) and all(r[k] in names for k in ("at", "a", "b"))
    ]
    # 坐标约束校验：声明的直角必须与坐标一致（cos∠ ≈ 0）。模型标了"PA⊥AB"但
    # 算出的坐标点积不为零 → 坐标没解对题目条件，整份规格不可信，拒收。
    for r in right:
        v_at = points[r["at"]]
        u = [points[r["a"]][i] - v_at[i] for i in range(len(v_at))]
        w = [points[r["b"]][i] - v_at[i] for i in range(len(v_at))]
        nu = math.sqrt(sum(c * c for c in u))
        nw = math.sqrt(sum(c * c for c in w))
        if nu < 1e-9 or nw < 1e-9:
            return _fail(f"直角 ∠{r['a']}{r['at']}{r['b']} 的顶点与端点重合（退化）")
        cos_ang = abs(sum(a * b for a, b in zip(u, w)) / (nu * nw))
        if cos_ang > 0.06:  # 偏离 90° 超过 ~3.5°
            ang = math.degrees(math.acos(max(-1.0, min(1.0, cos_ang))))
            return _fail(
                f"你声明 ∠{r['a']}{r['at']}{r['b']} 是直角，但按你给的坐标算出来是 "
                f"{90 - ang:.1f}°（点积不为零）——坐标没有满足题目条件，请重新解算"
            )
    equal = [
        [[str(s[0]), str(s[1])] for s in g if isinstance(s, (list, tuple)) and len(s) == 2 and s[0] in names and s[1] in names]
        for g in (spec.get("equal_marks") or [])
        if isinstance(g, (list, tuple))
    ]
    edges = _clean_edges("edges")
    if not edges and not faces:  # 没有任何棱/面 → 画不出图形
        return _fail("edges 与 faces 都为空，画不出图形")

    # 退化检测：两个具名点落在同一坐标 → 标签叠印、二者之间的棱长度为零不可见。
    # 生产实例：某三棱锥题的 PA=PB=PC 与底面边长恰好使顶点高为 0，模型算出
    # P 与中心 O 同点——数学上没错，但画出来是一张废图，应当拒收而非落库。
    names_list = list(points)
    for i, n1 in enumerate(names_list):
        for n2 in names_list[i + 1:]:
            if all(abs(a - b) < 1e-6 for a, b in zip(points[n1], points[n2])):
                return _fail(
                    f"点 {n1} 与 {n2} 坐标重合，图形退化（标签会叠印、二者之间的棱不可见）；"
                    "若题面条件确实导致二者重合，请改用不引入重合点的画法"
                )
    dim = dims.pop()
    # view 是可选的视角指定（确定性求解器会给标准视角）；只在两个键都是
    # 有限数时透传，模型乱填不影响——缺省仍走渲染器的视角搜索。
    view = spec.get("view")
    view_out: dict[str, float] | None = None
    if isinstance(view, dict):
        try:
            e, a = float(view["elev"]), float(view["azim"])
            if math.isfinite(e) and math.isfinite(a):
                view_out = {"elev": e, "azim": a}
        except (KeyError, TypeError, ValueError):
            view_out = None
    return {
        "kind": spec.get("kind") or ("solid" if dim == 3 else "plane"),
        "points": points,
        **({"view": view_out} if view_out else {}),
        "edges": edges,
        "faces": faces,
        "dashed": _clean_edges("dashed"),
        "right_angles": right,
        "equal_marks": [g for g in equal if g],
        "title": str(spec.get("title") or ""),
    }


# ── 语义约束校验（v7.1）────────────────────────────────────────────
# validate_spec 只查"结构合法"（点有限/棱引用真实点/直角点积）；它挡不住
# "题面说 D 为 AC 中点、模型把 D 放到 BC 上"这类**语义违约**——生产库
# 已实锤（q431）。这里从题面确定性抽取几何约束并数值核对：
#   * 中点约束 → 可修复：直接把点钉回 (A+C)/2；
#   * 线⊥面 / 线⊥线 / ∠=90° / 等长 → 不可修复：坐标没解对条件，整份拒收
#     （违约清单拼进重试 critique，让模型带着反馈重算）。

_SEM_MID_RE = re.compile(r"([A-Z]1?)\s*(?:为|是)\s*(?:线段|棱|边)?\s*([A-Z]1?)([A-Z]1?)\s*的?\s*中点")
_SEM_PERP_PLANE_RE = re.compile(r"([A-Z]1?)([A-Z]1?)\s*⊥\s*(?:底面|平面)\s*([A-Z]{3,6})")
_SEM_PERP_LINE_RE = re.compile(r"([A-Z]1?)([A-Z]1?)\s*⊥\s*([A-Z]1?)([A-Z]1?)(?![A-Z0-9])")
_SEM_ANGLE90_RE = re.compile(r"[∠]\s*([A-Z]1?)([A-Z]1?)([A-Z]1?)\s*=\s*90")
_SEM_EQLEN_RE = re.compile(r"([A-Z]1?)([A-Z]1?)\s*=\s*([A-Z]1?)([A-Z]1?)(?![A-Z0-9])")


def _sem_normalize(content: str) -> str:
    """题面归一：剥 $ 定界符/LaTeX 命令噪声，A_1→A1，\\perp→⊥。"""
    s = content or ""
    s = s.replace("\\perp", "⊥").replace("\\angle", "∠")
    s = re.sub(r"[${}]", "", s)
    s = re.sub(r"\\[a-zA-Z]+", " ", s)
    s = s.replace("_", "")
    return s


def verify_spec_semantics(content: str, spec: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
    """按题面约束核对坐标。返回（修复后的规格或 None, 违约描述清单）。"""
    pts = {k: list(map(float, v)) for k, v in spec.get("points", {}).items()}
    if not pts:
        return spec, []
    dim = len(next(iter(pts.values())))
    s = _sem_normalize(content)
    problems: list[str] = []

    def _v(name: str) -> list[float] | None:
        return pts.get(name)

    def _sub(a: list[float], b: list[float]) -> list[float]:
        return [x - y for x, y in zip(a, b)]

    def _norm(v: list[float]) -> float:
        return math.sqrt(sum(c * c for c in v))

    scale = max(
        (_norm(_sub(p, q)) for p in pts.values() for q in pts.values()), default=1.0,
    ) or 1.0

    # 1) 中点（可修复）
    for d, a, c in _SEM_MID_RE.findall(s):
        pd, pa, pc = _v(d), _v(a), _v(c)
        if pd is None or pa is None or pc is None or d in (a, c):
            continue
        mid = [(x + y) / 2 for x, y in zip(pa, pc)]
        if _norm(_sub(pd, mid)) > 0.04 * max(_norm(_sub(pa, pc)), 1e-9):
            pts[d] = mid
            problems.append(f"{d} 不在 {a}{c} 中点（已自动修复为中点坐标）")

    fatal: list[str] = []

    # 2) 线 ⊥ 底面/平面
    for p, a, plane in _SEM_PERP_PLANE_RE.findall(s):
        pp, pa = _v(p), _v(a)
        plane_pts = [_v(ch) for ch in re.findall(r"[A-Z]1?", plane)]
        plane_pts = [q for q in plane_pts if q is not None]
        if pp is None or pa is None or len(plane_pts) < 3 or dim != 3:
            continue
        n = _cross3(_sub(plane_pts[1], plane_pts[0]), _sub(plane_pts[2], plane_pts[0]))
        v = _sub(pp, pa)
        nn, nv = _norm(n), _norm(v)
        if nn < 1e-9 or nv < 1e-9:
            continue
        cos = abs(sum(x * y for x, y in zip(n, v)) / (nn * nv))
        if cos < 0.995:
            fatal.append(f"{p}{a} 与面 {plane} 不垂直（cos={cos:.2f}）")

    # 3) 线 ⊥ 线（跳过 ⊥面 已消费的位置：正则不重叠，简单双跑可接受）
    for a1, a2, b1, b2 in _SEM_PERP_LINE_RE.findall(s):
        u1, u2, w1, w2 = _v(a1), _v(a2), _v(b1), _v(b2)
        if None in (u1, u2, w1, w2):
            continue
        u, w = _sub(u2, u1), _sub(w2, w1)
        nu, nw = _norm(u), _norm(w)
        if nu < 1e-9 or nw < 1e-9:
            continue
        cos = abs(sum(x * y for x, y in zip(u, w)) / (nu * nw))
        if cos > 0.06:
            fatal.append(f"{a1}{a2} 与 {b1}{b2} 不垂直（cos={cos:.2f}）")

    # 4) ∠ABC=90°
    for a, at, b in _SEM_ANGLE90_RE.findall(s):
        pa_, pat, pb = _v(a), _v(at), _v(b)
        if None in (pa_, pat, pb):
            continue
        u, w = _sub(pa_, pat), _sub(pb, pat)
        nu, nw = _norm(u), _norm(w)
        if nu < 1e-9 or nw < 1e-9:
            continue
        cos = abs(sum(x * y for x, y in zip(u, w)) / (nu * nw))
        if cos > 0.06:
            fatal.append(f"∠{a}{at}{b} 应为 90°（cos={cos:.2f}）")

    # 5) 等长 AB=CD（仅当四个点都在图上；比值偏差 >6% 判违约）
    for a1, a2, b1, b2 in _SEM_EQLEN_RE.findall(s):
        u1, u2, w1, w2 = _v(a1), _v(a2), _v(b1), _v(b2)
        if None in (u1, u2, w1, w2) or {a1, a2} == {b1, b2}:
            continue
        lu, lw = _norm(_sub(u2, u1)), _norm(_sub(w2, w1))
        if lu < 1e-9 * scale or lw < 1e-9 * scale:
            continue
        if abs(lu - lw) / max(lu, lw) > 0.06:
            fatal.append(f"{a1}{a2}={b1}{b2} 未成立（{lu:.2f} vs {lw:.2f}）")

    if fatal:
        return None, problems + fatal
    out = dict(spec)
    out["points"] = pts
    return out, problems


def _cross3(a: list[float], b: list[float]) -> list[float]:
    return [a[1] * b[2] - a[2] * b[1],
            a[2] * b[0] - a[0] * b[2],
            a[0] * b[1] - a[1] * b[0]]


def generate_figure_spec(content: str, *, timeout: int = 90,
                         critique: str | None = None) -> dict[str, Any] | None:
    """调模型把题目算成配图规格；失败/不可画返回 None。

    critique：上一版配图经视觉质检发现的问题清单（见 :func:`review_figure`），
    拼进提示词让模型带着反馈重算坐标——闭环修正比裸重试命中率高得多。
    """
    try:
        from apex_web.core.cockpit import get_airouter
        router = get_airouter()
        decision = router.decide(3, task_type="generate")
        if not decision.usable:
            _logger.info("配图规格：无可用模型，跳过（%s）", decision.reason)
            return None
        prompt = _PROMPT.format(example=_EXAMPLE, content=content.strip())
        if critique:
            prompt += (
                f"\n注意：上一版规格画出的图经审校发现问题：{critique}。"
                "请修正相关坐标/标记后重新输出**完整**规格 JSON。"
            )
        # 校验失败带着理由重算一版。弱模型（免费档被限流后往往只剩最老的一档）
        # 最典型的错法是"结构完整但坐标没解对题目条件"——例如题目要求 PO⊥平面ABC，
        # 却把 P 放在 A 的正上方，自己声明的直角点积算出来根本不为零。裸重试改不掉
        # 这类系统性错误，把点积偏差回喂过去才有效。
        spec = None
        base_prompt = prompt
        for attempt in range(_SPEC_MAX_ATTEMPTS):
            reasons: list[str] = []
            reply, _reasoning = router._complete(  # noqa: SLF001
                decision, prompt,
                system="你只输出结构化 JSON 配图规格，不写任何解释或代码。",
                temperature=0.1, timeout=timeout, use_cache=False,
            )
            spec = validate_spec(_extract_spec(reply), reasons=reasons)
            if spec is not None:
                break
            if attempt + 1 >= _SPEC_MAX_ATTEMPTS:
                break
            why = "；".join(reasons) or "规格结构不完整"
            _logger.info("配图规格校验未过（%s），带反馈重算第 %d 版", why, attempt + 2)
            prompt = base_prompt + (
                f"\n\n上一版规格被自动校验拒收，原因：{why}。"
                "请重新解算满足题面全部条件的坐标后输出**完整**规格 JSON，"
                "务必确保所有声明为直角的角其两向量点积为 0。"
            )
        if spec is None:
            _logger.info("配图规格无效或题目无确定几何图形，跳过配图")
            return None
        # 语义约束校验：中点违约自动修复；垂直/直角/等长违约整份拒收
        # （生产实锤 q431："D 为 AC 中点"被画到 BC 上，结构校验挡不住）。
        spec, sem_problems = verify_spec_semantics(content, spec)
        if spec is None:
            _logger.warning("配图规格违反题面几何约束，拒收：%s", "；".join(sem_problems))
            return None
        if sem_problems:
            _logger.info("配图规格已自动修复：%s", "；".join(sem_problems))
        return spec
    except Exception as exc:  # noqa: BLE001
        _logger.warning("配图规格生成失败：%s", exc)
        return None


# ── 视觉质检（渲染后审图）──────────────────────────────────────

_QA_PROMPT = """你是高考数学配图审校员。图片是为下面这道题自动生成的配图。逐项核对：
1. 图形种类与题意一致（三棱柱≠正方体≠四棱锥）；
2. 题面出现的点都已画出并标注，中点/垂足等构造点位置正确；
3. 直角/垂直标记画在正确的顶点与边上；
4. 无明显会误导解题的比例或位置错误；
5. 立体图未退化（不存在多个顶点几乎重合、立体被"拍扁"成平面的情况）。
只输出 JSON：{{"pass": true/false, "problems": ["问题描述", ...]}}。
无问题时 problems 为空数组；不确定的审美瑕疵不算问题，只报会误导解题的错误。

题目：{content}"""


def review_figure(content: str, png_bytes: bytes, *,
                  timeout: int = 60) -> dict[str, Any] | None:
    """视觉模型审图：返回 ``{"pass": bool, "problems": [str, ...]}``。

    返回 None 表示**本次跳过质检**（视觉模型未配置、环境变量关闭、网络失败）——
    调用方应视为通过，保证质检通道故障时不比没有质检更差。
    环境变量 ``APEX_FIGURE_QA=0`` 可整体关闭。
    """
    import base64
    import os

    if os.environ.get("APEX_FIGURE_QA", "1") == "0":
        return None
    try:
        from apex_web.core.cockpit import get_airouter
        router = get_airouter()
        if not router.vision_ready:
            return None
        reply = router.complete_vision(
            base64.b64encode(png_bytes).decode("ascii"),
            _QA_PROMPT.format(content=content.strip()[:1500]),
            mime="image/png", temperature=0.0, timeout=timeout,
        )
        obj = _extract_spec(reply)
        if not isinstance(obj, dict) or "pass" not in obj:
            return None
        problems = obj.get("problems")
        return {
            "pass": bool(obj["pass"]),
            "problems": [str(p) for p in problems][:6] if isinstance(problems, list) else [],
        }
    except Exception as exc:  # noqa: BLE001
        _logger.info("配图视觉质检不可用，跳过：%s", exc)
        return None
