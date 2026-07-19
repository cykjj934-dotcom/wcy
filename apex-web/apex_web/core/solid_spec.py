"""立体几何配图规格的**确定性**求解器。

为什么不交给大模型算坐标
------------------------
配图管线原本让模型直接输出顶点坐标，代价有三：

* **烧 token**：一次「生成配图」最坏要 4 次规格调用（外层质检重画 ×
  内层校验重算）再加视觉审图，一道题就是几千 token。
* **不准**：模型解不对约束。生产实测——「PA=PB=PC，O 为 △ABC 中心，
  求证 PO⊥平面ABC」，模型把 P 放在 A 正上方而非 O 正上方，自己声明的
  三个直角点积算出 1.75 而不是 0，被 validate_spec 正确拒收。
* **不稳定**：同一道题两次生成画风、比例、视角都可能不同。

而真题里的立体几何就那么几类。实测本题库 148 道「如图」题**全部**是
立体几何，且只有 5 种形状：三棱锥 50、正方体 46、四棱锥 27、三棱柱 22、
四棱柱 3。这些形状的顶点坐标是**闭式可解**的——用正则认出形状与顶点
命名，坐标直接算出来，零 token、零误差、瞬时完成，且同类题画风统一。

模型只在这里认不出形状时才兜底（见 figure_spec.generate_figure_spec）。

坐标约定
--------
统一右手系，底面在 z=0，高度朝 +z。棱长取 1 的量级——spec_plot 只做
正交投影与等比缩放，绝对尺度不影响成图，比例关系才重要。
"""

from __future__ import annotations

import math
import re
from typing import Any

__all__ = ["solve_solid_spec"]

# 教材标准视角（elev, azim）。真题里的立体图几乎都是"略高于水平、向右后方
# 退"的同一种画法，同类题保持一致的视角本身就降低学生的读图成本。
_VIEW_BOX = {"elev": 22.0, "azim": -58.0}      # 正方体 / 长方体 / 四棱柱
_VIEW_PRISM = {"elev": 18.0, "azim": -62.0}    # 三棱柱
_VIEW_PYRAMID = {"elev": 16.0, "azim": -66.0}  # 三棱锥 / 四棱锥

# ── 顶点名提取 ────────────────────────────────────────────────────
# 题面里的记号形态很杂：$ABCD-A_1B_1C_1D_1$、ABCD-A₁B₁C₁D₁、P-ABC、
# P—ABC（破折号）。先把 LaTeX 与 Unicode 下标归一成朴素 ASCII 再匹配。
_SUB_DIGITS = str.maketrans("₀₁₂₃₄₅₆₇₈₉", "0123456789")


def _normalize(text: str) -> str:
    t = text.translate(_SUB_DIGITS)
    t = re.sub(r"\\[a-zA-Z]+", " ", t)          # \triangle \perp 等命令
    t = t.replace("$", " ").replace("{", "").replace("}", "")
    t = re.sub(r"_\s*(\d)", r"\1", t)            # A_1 → A1
    t = t.replace("－", "-").replace("—", "-").replace("–", "-")
    return t


def _letters(token: str) -> list[str]:
    """把 'A1B1C1D1' / 'ABCD' 拆成顶点名列表。"""
    return re.findall(r"[A-Z]\d?", token)


# ── 各形状的标准坐标 ──────────────────────────────────────────────

def _regular_polygon(n: int, r: float = 1.0, rot: float = 0.0) -> list[tuple[float, float]]:
    return [(r * math.cos(rot + 2 * math.pi * i / n),
             r * math.sin(rot + 2 * math.pi * i / n)) for i in range(n)]


def _cuboid(bottom: list[str], top: list[str], h: float = 1.0) -> dict[str, Any]:
    """正方体 / 长方体 / 四棱柱：底面 ABCD 逆时针，顶面同序。"""
    base = [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]
    pts: dict[str, list[float]] = {}
    for name, (x, y) in zip(bottom, base):
        pts[name] = [x, y, 0.0]
    for name, (x, y) in zip(top, base):
        pts[name] = [x, y, h]
    edges = ([[bottom[i], bottom[(i + 1) % 4]] for i in range(4)]
             + [[top[i], top[(i + 1) % 4]] for i in range(4)]
             + [[bottom[i], top[i]] for i in range(4)])
    faces = [list(bottom), list(top)] + [
        [bottom[i], bottom[(i + 1) % 4], top[(i + 1) % 4], top[i]] for i in range(4)
    ]
    return {"points": pts, "edges": edges, "faces": faces}


def _prism3(bottom: list[str], top: list[str], h: float = 1.2) -> dict[str, Any]:
    """三棱柱：底面正三角形。"""
    base = _regular_polygon(3, 1.0, math.pi / 2)
    pts: dict[str, list[float]] = {}
    for name, (x, y) in zip(bottom, base):
        pts[name] = [x, y, 0.0]
    for name, (x, y) in zip(top, base):
        pts[name] = [x, y, h]
    edges = ([[bottom[i], bottom[(i + 1) % 3]] for i in range(3)]
             + [[top[i], top[(i + 1) % 3]] for i in range(3)]
             + [[bottom[i], top[i]] for i in range(3)])
    faces = [list(bottom), list(top)] + [
        [bottom[i], bottom[(i + 1) % 3], top[(i + 1) % 3], top[i]] for i in range(3)
    ]
    return {"points": pts, "edges": edges, "faces": faces}


def _pyramid(base_names: list[str], apex: str, *, apex_over: str | None,
             h: float = 1.3) -> dict[str, Any]:
    """棱锥。apex_over=None 表示顶点在底面中心正上方（正棱锥）；
    否则在该顶点正上方（题面出现「PA⊥底面」这类条件）。"""
    n = len(base_names)
    base = ([(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)] if n == 4
            else _regular_polygon(3, 1.0, math.pi / 2))
    pts: dict[str, list[float]] = {}
    for name, (x, y) in zip(base_names, base):
        pts[name] = [x, y, 0.0]
    if apex_over and apex_over in pts:
        ax, ay = pts[apex_over][0], pts[apex_over][1]
    else:
        ax = sum(p[0] for p in pts.values()) / n
        ay = sum(p[1] for p in pts.values()) / n
    pts[apex] = [ax, ay, h]
    edges = [[base_names[i], base_names[(i + 1) % n]] for i in range(n)]
    edges += [[apex, b] for b in base_names]
    faces = [list(base_names)] + [
        [apex, base_names[i], base_names[(i + 1) % n]] for i in range(n)
    ]
    return {"points": pts, "edges": edges, "faces": faces}


# ── 题面附加条件 ──────────────────────────────────────────────────

_MID_RE = re.compile(
    r"([A-Z]\d?)\s*(?:是|为|,|，)?\s*(?:线段|棱|边)?\s*([A-Z]\d?)\s*([A-Z]\d?)\s*的?\s*中点")
_CENTER_RE = re.compile(
    r"([A-Z]\d?)\s*(?:是|为)\s*(?:底面\s*)?[^,，。；]{0,12}?(?:的\s*)?(?:中心|重心|外心)")
_PERP_PLANE_RE = re.compile(
    r"([A-Z]\d?)([A-Z]\d?)\s*(?:⊥|垂直于)\s*(?:平面|底面)")


def _add_midpoints(text: str, pts: dict[str, list[float]],
                   edges: list[list[str]]) -> None:
    """把「M 为 AB 中点」这类点钉到精确中点。模型最常在这里出错。"""
    for name, a, b in _MID_RE.findall(text):
        if a in pts and b in pts and name not in pts:
            pts[name] = [(pts[a][i] + pts[b][i]) / 2 for i in range(3)]


def _add_centers(text: str, pts: dict[str, list[float]],
                 base_names: list[str]) -> None:
    for (name,) in ((m,) for m in _CENTER_RE.findall(text)):
        if name in pts or not base_names:
            continue
        pts[name] = [sum(pts[b][i] for b in base_names) / len(base_names)
                     for i in range(3)]


def _is_right(pts: dict[str, list[float]], at: str, a: str, b: str) -> bool:
    """在**实际构造出的坐标**里核验这个角是否真是直角。"""
    o, p, q = pts[at], pts[a], pts[b]
    u = [p[i] - o[i] for i in range(3)]
    w = [q[i] - o[i] for i in range(3)]
    nu = math.sqrt(sum(c * c for c in u))
    nw = math.sqrt(sum(c * c for c in w))
    if nu < 1e-9 or nw < 1e-9:
        return False
    return abs(sum(x * y for x, y in zip(u, w)) / (nu * nw)) < 1e-6


def _right_angles_from_perp(text: str, pts: dict[str, list[float]],
                            base_names: list[str]) -> list[dict[str, str]]:
    """「PA⊥平面ABCD」→ 在 A 处标一个直角。

    每个候选都必须经 :func:`_is_right` 在真实坐标上验过才输出。题面里的
    垂直关系不止「顶点向底面作垂线」一种——「BC⊥平面PAC」这类**棱垂直于
    某侧面**的条件，本模块的标准坐标并不满足；若照抄题面去标直角，画出来
    的直角记号与图形自相矛盾，也会被 validate_spec 的点积校验整份拒收。
    宁可少标一个记号，不可标一个假的。
    """
    out: list[dict[str, str]] = []
    seen: set[tuple[str, str, str]] = set()
    for top, foot in _PERP_PLANE_RE.findall(text):
        if foot not in pts or top not in pts:
            continue
        for nb in (b for b in base_names if b != foot):
            key = (foot, top, nb)
            if key in seen or not _is_right(pts, foot, top, nb):
                continue
            seen.add(key)
            out.append({"at": foot, "a": top, "b": nb})
            break          # 每组垂直关系标一个足够，标多了图面很乱
    return out


# ── 形状识别与总入口 ──────────────────────────────────────────────

_VERT = r"(?:[A-Z]\d?)"          # 单个顶点名：A / A1
_CUBE_RE = re.compile(rf"(?:正方体|长方体|正四棱柱|直四棱柱|四棱柱)\s*({_VERT}{{3,8}})\s*-\s*({_VERT}{{3,8}})")
_PRISM3_RE = re.compile(rf"(?:正三棱柱|直三棱柱|三棱柱)\s*({_VERT}{{2,6}})\s*-\s*({_VERT}{{2,6}})")
_PYRAMID_RE = re.compile(rf"(?:正三棱锥|三棱锥|正四棱锥|四棱锥|四面体)\s*({_VERT})\s*-\s*({_VERT}{{2,8}})")


def solve_solid_spec(content: str) -> dict[str, Any] | None:
    """从题面确定性地解出立体几何配图规格；认不出形状返回 ``None``。

    返回值与 :func:`figure_spec.validate_spec` 的契约一致，可直接送去渲染。
    """
    t = _normalize(content)

    # ── 棱柱 / 正方体（底-顶两组顶点） ──
    for regex, builder, title in (
        (_CUBE_RE, _cuboid, "正方体"),
        (_PRISM3_RE, _prism3, "三棱柱"),
    ):
        m = regex.search(t)
        if not m:
            continue
        bottom, top = _letters(m.group(1)), _letters(m.group(2))
        need = 4 if builder is _cuboid else 3
        if len(bottom) < need or len(top) < need:
            continue
        bottom, top = bottom[:need], top[:need]
        geo = builder(bottom, top)
        pts, edges = geo["points"], geo["edges"]
        _add_midpoints(t, pts, edges)
        _add_centers(t, pts, bottom)
        kind_title = "长方体" if "长方体" in t else title
        return {
            "kind": "solid", "points": pts, "edges": edges, "faces": geo["faces"],
            "dashed": [], "right_angles": [], "equal_marks": [],
            "view": dict(_VIEW_BOX if builder is _cuboid else _VIEW_PRISM),
            "title": f"{kind_title} {m.group(1)}-{m.group(2)}",
        }

    # ── 棱锥（顶点-底面） ──
    m = _PYRAMID_RE.search(t)
    if m:
        apex = m.group(1)
        base_names = _letters(m.group(2))
        if len(base_names) in (3, 4):
            # 「PA⊥平面ABC」→ 顶点落在 A 正上方；否则视为正棱锥（中心正上方）
            apex_over = None
            for top, foot in _PERP_PLANE_RE.findall(t):
                if top == apex and foot in base_names:
                    apex_over = foot
                    break
            geo = _pyramid(base_names, apex, apex_over=apex_over)
            pts, edges = geo["points"], geo["edges"]
            _add_centers(t, pts, base_names)
            _add_midpoints(t, pts, edges)
            ra = _right_angles_from_perp(t, pts, base_names)
            return {
                "kind": "solid", "points": pts, "edges": edges, "faces": geo["faces"],
                "dashed": [], "right_angles": ra, "equal_marks": [],
                "view": dict(_VIEW_PYRAMID),
                "title": f"{'三棱锥' if len(base_names) == 3 else '四棱锥'} {apex}-{m.group(2)}",
            }

    return None
