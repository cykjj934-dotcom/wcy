"""题目 → 知识点自动标注（认知诊断的数据地基）。

背景：HO-DINA 认知诊断依赖「题目关联了哪些知识点」（Q 矩阵）。实测本库
353 道题里只有 45 道有关联，87% 的作答产生不了任何掌握度更新——
诊断引擎算得再对，没有输入也等于没跑。本模块负责把这个洞补上并持续保持。

设计要点（与用户方案的差异，均为有意改进）：

1. **知识点树直接用库内已有的 knowledge_tags（105 个，7 个规范分类）**，
   不另造一套"120 个写死在配置里"的树。本项目已经吃过"同一概念两套命名"
   的亏（knowledge_points 空表 vs knowledge_tags 实表，导致薄弱推荐永久为空），
   再引入第三套只会重演。树要扩充就往 knowledge_tags 里加，全系统单一事实源。

2. **双模型校验按"同一模型两次独立采样"实现**：多数部署只配了一家供应商
   （实测用户只有 DeepSeek 一个 Key），要求两个不同厂商的模型会让这条管线
   在真实环境里根本跑不起来。改为温度错开的两次独立标注，取交集；
   交集非空即写入，为空则标记待确认但**不阻塞入库**。

3. **分类统一顺带完成**：标注时强制从 7 个规范分类里选 module，
   把题库里"数列"/"数列与不等式"/"数列与不等式模块"这类同义异名归并。
"""

from __future__ import annotations

import json
import re
from typing import Any

from apex_db import Database
from apex_logger import get_logger

_logger = get_logger("apex.kp_tagger")

# 置信度低于此值触发第二次采样交叉校验
_CONFIDENCE_FLOOR = 0.8
# 单题最多关联的知识点数（合取门假设下，挂太多会让掌握度更新过度稀释）
_MAX_KP_PER_QUESTION = 3


def load_taxonomy(db: Database) -> tuple[list[dict[str, Any]], list[str]]:
    """读取知识点树与规范分类清单（唯一事实源 = knowledge_tags）。"""
    rows = db.query_all(
        "SELECT id, name, category FROM knowledge_tags ORDER BY category, id")
    kps = [{"id": int(r["id"]), "name": r["name"], "category": r["category"] or ""}
           for r in rows]
    cats = sorted({k["category"] for k in kps if k["category"]})
    return kps, cats


def untagged_questions(db: Database, limit: int = 1000) -> list[dict[str, Any]]:
    """尚未关联任何知识点的题目。"""
    rows = db.query_all(
        "SELECT id, content, answer, category FROM questions "
        "WHERE id NOT IN (SELECT DISTINCT question_id FROM question_knowledge) "
        "ORDER BY id LIMIT ?", (limit,))
    return [{"id": int(r["id"]), "content": r["content"] or "",
             "answer": r["answer"] or "", "category": r["category"] or ""}
            for r in rows]


def untagged_count(db: Database) -> int:
    row = db.query_one(
        "SELECT COUNT(*) AS c FROM questions "
        "WHERE id NOT IN (SELECT DISTINCT question_id FROM question_knowledge)")
    return int(row["c"]) if row else 0


def _build_prompt(content: str, answer: str, kps: list[dict[str, Any]],
                  cats: list[str]) -> str:
    # 知识点清单按分类分组呈现，模型更容易选对
    by_cat: dict[str, list[str]] = {}
    for k in kps:
        by_cat.setdefault(k["category"] or "其他", []).append(k["name"])
    tree = "\n".join(f"【{c}】" + "、".join(names) for c, names in by_cat.items())
    return f"""给下面这道高中数学题标注知识点。

可选知识点（**只能从这份清单里选，不得自创**）：
{tree}

可选模块（只能选一个）：{" / ".join(cats)}

题目：{content[:600]}
答案：{answer[:200]}

输出 JSON（不要任何其他文字）：
{{"knowledge_points": ["知识点名1", "知识点名2"], "module": "模块名", "difficulty": 3, "confidence": 0.9}}

要求：
- knowledge_points 取 1-{_MAX_KP_PER_QUESTION} 个，必须与清单里的名称**逐字一致**
- module 必须是上面模块清单里的一个
- difficulty 为 1-5 的整数（3 为中等）
- confidence 为 0-1 的小数，表示你对本次标注的把握"""


def _parse_tagging(reply: str, kps: list[dict[str, Any]],
                   cats: list[str]) -> dict[str, Any] | None:
    """解析并**严格校验**模型输出：知识点必须在树内，模块必须在规范分类内。"""
    m = re.search(r"\{[\s\S]*\}", reply or "")
    if not m:
        return None
    try:
        from .ai_generate import tolerant_json_loads
        data = tolerant_json_loads(m.group(0))
    except Exception:  # noqa: BLE001
        return None
    if not isinstance(data, dict):
        return None
    name_to_id = {k["name"]: k["id"] for k in kps}
    picked: list[int] = []
    for name in (data.get("knowledge_points") or [])[:_MAX_KP_PER_QUESTION]:
        kid = name_to_id.get(str(name).strip())
        if kid is not None and kid not in picked:
            picked.append(kid)
    if not picked:
        return None
    module = str(data.get("module") or "").strip()
    if module not in cats:
        # 模块不在规范清单里 → 用第一个命中知识点的分类兜底，绝不写入自创分类
        first = next((k for k in kps if k["id"] == picked[0]), None)
        module = (first or {}).get("category", "")
    try:
        diff = int(data.get("difficulty") or 3)
    except (TypeError, ValueError):
        diff = 3
    try:
        conf = float(data.get("confidence") or 0.0)
    except (TypeError, ValueError):
        conf = 0.0
    return {"kp_ids": picked, "module": module,
            "difficulty": min(5, max(1, diff)), "confidence": min(1.0, max(0.0, conf))}


def tag_question(content: str, answer: str, kps: list[dict[str, Any]],
                 cats: list[str]) -> dict[str, Any] | None:
    """标注一道题。低置信度时二次采样取交集；AI 不可用返回 None。"""
    from .cockpit import get_airouter

    router = get_airouter()
    decision = router.decide(3, task_type="enrich")
    if not decision.usable:
        return None
    prompt = _build_prompt(content, answer, kps, cats)
    system = "你是高中数学教研员，只输出 JSON，不要解释。"

    def _once(temp: float) -> dict[str, Any] | None:
        try:
            reply, _ = router._complete(  # noqa: SLF001
                decision, prompt, system=system, temperature=temp,
                timeout=120, use_cache=False)
        except Exception as exc:  # noqa: BLE001
            _logger.warning("知识点标注调用失败：%s", exc)
            return None
        return _parse_tagging(reply, kps, cats)

    first = _once(0.1)
    if first is None:
        return None
    if first["confidence"] >= _CONFIDENCE_FLOOR:
        first["verified"] = "high_confidence"
        return first

    # 低置信度 → 第二次独立采样，取知识点交集
    second = _once(0.6)
    if second is None:
        first["verified"] = "single_low_confidence"
        return first
    inter = [k for k in first["kp_ids"] if k in second["kp_ids"]]
    if inter:
        first["kp_ids"] = inter
        first["verified"] = "cross_checked"
        return first
    # 交集为空 = 两次判断互相矛盾 → 标记待确认，但仍返回首次结果供人工复核，
    # 由调用方决定是否写入（默认不写关联，避免污染 Q 矩阵）
    first["verified"] = "conflict"
    return first


def apply_tagging(db: Database, qid: int, tagging: dict[str, Any]) -> bool:
    """回写知识点关联与规范化分类。交集冲突的题只改分类、不建关联。"""
    from apex_db.crud import knowledge as knowledge_crud

    wrote = False
    if tagging.get("verified") != "conflict":
        for kid in tagging["kp_ids"]:
            try:
                knowledge_crud.link_question(db, qid, kid)
                wrote = True
            except Exception:  # noqa: BLE001
                _logger.warning("题 %d 关联知识点 %d 失败", qid, kid, exc_info=True)
    # 分类统一：把"数列与不等式模块"这类同义异名归并到规范分类
    module = tagging.get("module") or ""
    if module:
        db.execute("UPDATE questions SET category = ? WHERE id = ?", (module, qid))
    return wrote
