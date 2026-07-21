"""AI 现场出题：小模块/分类没题时，本地 Ollama 即时命题并入库。

产品语义（用户明确要求）：
  * 知识图谱/练习按小模块出题时，就算题库没题也要能练——AI 现场出。
  * 每道 AI 题都永久入库（source='ai_generated'，题库管理可筛可删），
    有据可查；同一模块再次生成时把已有题干喂给模型要求避开，入库前
    再做一次规范化查重——不出重复题。
  * 联网参考（core/websearch，best-effort）：抓到的摘要只作命题素材，
    抓不到照常出题。

判分兼容：生成的填空题答案要求是纯数学表达式（进 SymPy 判分管线）；
选择题答案是选项字母。解析失败/校验不过的题直接丢弃，宁缺毋滥。
"""

from __future__ import annotations

import json
import re
import threading
import time
from typing import Any

from apex_db import Database
from apex_logger import get_logger

from .util import safe_call

_logger = get_logger("apex.ai_generate")

# 每个（category, sub_category）目标的生成冷却期：防止前端重试风暴打爆本地推理
_COOLDOWN_SECONDS = 30
_last_run: dict[tuple[str, str], float] = {}
_run_lock = threading.Lock()

_NORM_RE = re.compile(r"[\s，。；：、,.;:$\\{}()（）\[\]]")


def _norm_content(text: str) -> str:
    return _NORM_RE.sub("", (text or "")).lower()[:120]


def _is_duplicate(db: Database, content: str, existing_norms: set[str]) -> bool:
    norm = _norm_content(content)
    if not norm or norm in existing_norms:
        return True
    import difflib
    for old in existing_norms:
        if difflib.SequenceMatcher(None, norm, old).ratio() >= 0.9:
            return True
    return False


def _link_to_named_knowledge(db: Database, qid: int, sub_category: str) -> None:
    """sub_category 精确命中 knowledge_tags.name 时直接建立 Q 矩阵关联。

    仅在批量扩充按知识点名逐一调用时才会精确命中（这是本函数存在的前提），
    未命中不是错误——普通"模块级"AI 出题的 sub_category 未必是规范知识点名，
    静默跳过即可，交由 kp_tagger 的常规标注管线兜底。
    """
    row = db.query_one("SELECT id FROM knowledge_tags WHERE name = ?", (sub_category,))
    if not row:
        return
    from apex_db.crud import knowledge as knowledge_crud
    safe_call(lambda: knowledge_crud.link_question(db, qid, int(row["id"])), None)


def _existing_norms(db: Database, category: str, sub_category: str | None) -> tuple[set[str], list[str]]:
    """返回（规范化题干集合，最近题干原文列表）——前者查重，后者进 prompt 让模型避开。"""
    like = f"%{(sub_category or category or '').strip()}%"
    rows = safe_call(lambda: db.query_all(
        "SELECT content FROM questions WHERE category LIKE ? OR sub_category LIKE ? "
        "OR content LIKE ? ORDER BY id DESC LIMIT 40",
        (f"%{category}%", like, like)), [])
    norms = {_norm_content(r["content"]) for r in rows}
    recent = [(r["content"] or "")[:80] for r in rows[:12]]
    return norms, recent


def _build_prompt(category: str, sub_category: str | None, count: int,
                  recent: list[str], snippets: list[str],
                  type_mix: str | None = None) -> str:
    target = f"{category}" + (f" · {sub_category}" if sub_category else "")
    avoid = "\n".join(f"- {t}" for t in recent) or "（暂无）"
    ref = ("\n【联网参考素材（仅供命题思路，不得照抄）】\n" + "\n".join(f"- {s}" for s in snippets)) if snippets else ""
    # 默认题型混搭：单选+填空为主，小概率给多选/解答——与新高考卷面结构
    # （8单选+3多选+3填空+5解答）呼应；批量扩充时按需外部指定 type_mix
    # 强制单一题型（如题库某类型严重不足需要定向补）。
    mix = type_mix or (
        "题型混搭：至少 1 道单选题（4 个选项），其余为填空题；"
        "如果知识点适合，可以出 1 道多选题（4 个选项，2-3 个正确）"
        "或 1 道解答题（分步计算/证明，需完整解题过程）。")
    return f"""你是高考数学命题专家。请为知识点「{target}」原创 {count} 道高中数学题。

【硬性要求】
1. 严格切合「{target}」这个知识点，难度中等（高考真题风格）。
2. {mix}
3. 填空题答案必须是纯数学表达式或数值（如 "3"、"$\\dfrac{{1}}{{2}}$"、"$[1,+\\infty)$"），不要文字解释。
4. 单选/多选题答案只写选项字母（如 "B"、多选写 "ACD"）。
5. 解答题（question_type="solution"）的 answer 字段写最终结论（简明），完整解题过程放进 "solution" 字段。
6. 所有数学式用 $...$ 包裹的 LaTeX。
7. 不得与下列已有题目重复或高度相似：
{avoid}{ref}

【输出格式】只输出 JSON 数组，不要任何其他文字：
[
  {{"content": "题干", "answer": "B", "question_type": "single_choice",
    "options": [{{"key": "A", "text": "..."}}, {{"key": "B", "text": "..."}}, {{"key": "C", "text": "..."}}, {{"key": "D", "text": "..."}}],
    "sub_category": "{sub_category or ''}", "difficulty": 0.5}},
  {{"content": "题干", "answer": "$\\\\sqrt{{2}}$", "question_type": "fill",
    "sub_category": "{sub_category or ''}", "difficulty": 0.5}},
  {{"content": "题干", "answer": "最终结论", "question_type": "solution", "solution": "完整解题过程",
    "sub_category": "{sub_category or ''}", "difficulty": 0.6}}
]"""


def tolerant_json_loads(s: str) -> Any:
    """宽容 JSON 解析：LaTeX 里的 \\{ \\d \\s 等对 JSON 是非法转义，模型输出
    数学题时几乎必然踩中——先按原样试，失败后把非法转义补成双反斜杠再试。
    合法转义（\\" \\\\ \\/ \\b \\f \\n \\r \\t \\uXXXX）原样保留。
    """
    try:
        return json.loads(s)
    except Exception:  # noqa: BLE001
        # 关键：交替模式先整对消费合法的 \\（否则第二个 \ 会被单独看成
        # 非法转义再加倍，产生三连反斜杠反而更坏），只把"孤立非法转义"加倍。
        fixed = re.sub(
            r'\\\\|\\(?!["/bfnrt]|u[0-9a-fA-F]{4})',
            lambda m: m.group(0) if m.group(0) == "\\\\" else "\\\\",
            s,
        )
        return json.loads(fixed)


def _parse_reply(reply: str) -> list[dict[str, Any]]:
    m = re.search(r"\[[\s\S]*\]", reply or "")
    if not m:
        return []
    try:
        data = tolerant_json_loads(m.group(0))
    except Exception:  # noqa: BLE001
        return []
    return [d for d in data if isinstance(d, dict)] if isinstance(data, list) else []


def _clean_stem(text: str) -> str:
    """清理模型输出的常见毛刺：$ 个数为奇数（必有一个孤立符）时，
    开头紧跟中文的 $ 或收尾悬空的 $ 视为孤立符删除，避免整题公式渲染错乱。"""
    s = (text or "").strip()
    if s.count("$") % 2 == 1:
        if re.match(r"^\$[一-鿿（(]", s):
            s = s[1:].strip()
        elif s.endswith("$") and not re.search(r"\$[^$]*\$$", s):
            s = s[:-1].strip()
    return s


def _validate_item(item: dict[str, Any]) -> dict[str, Any] | None:
    from .util import sanitize_latex_content
    content = sanitize_latex_content(_clean_stem(str(item.get("content") or "")))
    answer = sanitize_latex_content(str(item.get("answer") or "").strip())
    if len(content) < 8 or not answer:
        return None
    qtype = str(item.get("question_type") or "fill").strip()
    if qtype not in ("fill", "single_choice", "multi_choice", "solution"):
        qtype = "fill"
    options: list[dict[str, str]] = []
    if qtype in ("single_choice", "multi_choice"):
        raw_opts = item.get("options") or []
        keys = set()
        for i, o in enumerate(raw_opts):
            if isinstance(o, str):
                key, text = chr(ord("A") + i), o.strip()
            elif isinstance(o, dict):
                key = str(o.get("key") or chr(ord("A") + i)).strip().upper()[:1]
                text = str(o.get("text") or "").strip()
            else:
                continue
            if text:
                keys.add(key)
                options.append({"key": key, "text": text})
        letters = {c for c in answer.upper() if c.isalpha()}
        if len(options) < 3 or not letters or not letters <= keys:
            return None
        if qtype == "single_choice" and len(letters) != 1:
            return None
        answer = "".join(sorted(letters))
    # 解答题：最终结论超长基本是模型把整个解题过程塞进了 answer 字段
    # （常见毛刺，混淆了"结论"与"过程"两个字段的边界）
    if qtype == "solution" and len(answer) > 400:
        return None
    try:
        difficulty = min(0.9, max(0.2, float(item.get("difficulty") or 0.5)))
    except (TypeError, ValueError):
        difficulty = 0.5
    return {
        "content": content, "answer": answer, "question_type": qtype,
        "options": options, "difficulty": difficulty,
        "sub_category": str(item.get("sub_category") or "").strip(),
        "solution": sanitize_latex_content(str(item.get("solution") or "").strip()),
    }


def _answers_agree(claimed: str, solved: str, qtype: str) -> bool | None:
    """比对"声称答案"与"独立求解答案"。

    Returns:
        True  确认一致 / False 确认不一致（弃题）/ None 无法判定（放行）。
    """
    claimed = (claimed or "").strip()
    solved = (solved or "").strip()
    if not solved:
        return None
    if qtype in ("single_choice", "multi_choice"):
        a = {c for c in claimed.upper() if c.isalpha()}
        b = {c for c in solved.upper() if c.isalpha()}
        if not b:
            return None
        return a == b
    # 填空：先规范化直等，再上数学等价引擎；两侧都解析成功且判不等价才算"确认不一致"
    if re.sub(r"\s+", "", claimed) == re.sub(r"\s+", "", solved):
        return True
    try:
        from apex_math import check_equivalence
        r = check_equivalence(claimed, solved)
        if getattr(r, "is_equivalent", False):
            return True
        # 判不等价但置信度低（如未能真正解析）视为无法判定
        if float(getattr(r, "confidence", 0) or 0) >= 0.8:
            return False
        return None
    except Exception:  # noqa: BLE001  # 中文文字型答案等解析不了 → 无法判定
        return None


def verify_generated_items(router: Any, items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """自洽校验（审计 #25）：让模型**独立重解**整批题，答案不一致的弃掉。

    只发一次批量调用（成本可控）；solution 题（证明/多问）无单值答案跳过。
    校验器自身故障（超时/输出不可解析）不拦截入库——宁可放行不瘫痪功能，
    但"确认不一致"的题一定不入库：学生做到答案错误的题比缺题伤害大得多。
    """
    checkable = [(i, it) for i, it in enumerate(items)
                 if it["question_type"] != "solution"]
    if not checkable:
        return items
    numbered = "\n\n".join(
        f"第{i + 1}题（{'选择题，只答字母' if it['question_type'].endswith('choice') else '填空题，只答最终结果'}）：\n"
        + it["content"]
        + ("\n选项：" + "；".join(f"{o['key']}. {o['text']}" for o in it["options"])
           if it["options"] else "")
        for i, (_, it) in enumerate(checkable)
    )
    prompt = (
        "独立求解下列各题，不要参考任何已有答案。\n"
        "只输出 JSON 数组，每题一个对象：[{\"index\": 1, \"answer\": \"...\"}]。\n"
        "选择题 answer 只写字母（多选连写如 \"AB\"）；填空题只写最终结果（可用 LaTeX）。\n\n"
        + numbered
    )
    try:
        decision = router.decide(3, task_type="judge")
        if not decision.usable:
            return items
        reply, _ = router._complete(  # noqa: SLF001
            decision, prompt,
            system="你是高考数学阅卷组长，逐题独立求解，只输出 JSON。",
            temperature=0.1, timeout=300, use_cache=False,
        )
        solved_list = _parse_reply(reply)
    except Exception as exc:  # noqa: BLE001
        _logger.warning("出题自洽校验不可用（放行本批）：%s", exc)
        return items
    solved_by_idx: dict[int, str] = {}
    for d in solved_list:
        try:
            solved_by_idx[int(d.get("index"))] = str(d.get("answer") or "")
        except (TypeError, ValueError):
            continue
    if not solved_by_idx:
        _logger.warning("出题自洽校验输出不可解析（放行本批）")
        return items
    dropped: list[str] = []
    keep = set(range(len(items)))
    for pos, (orig_idx, it) in enumerate(checkable):
        verdict = _answers_agree(it["answer"], solved_by_idx.get(pos + 1, ""), it["question_type"])
        if verdict is False:
            keep.discard(orig_idx)
            dropped.append(f"{it['content'][:30]}…（声称 {it['answer']!r} vs 复解 {solved_by_idx.get(pos + 1)!r}）")
    if dropped:
        _logger.warning("自洽校验弃题 %d 道：%s", len(dropped), " | ".join(dropped))
    return [it for i, it in enumerate(items) if i in keep]


def generate_for_topic(
    main_db: Database, *, category: str, sub_category: str | None = None,
    count: int = 3, use_web: bool = True, type_mix: str | None = None,
    skip_cooldown: bool = False,
) -> dict[str, Any]:
    """为指定模块现场出题并入库。返回 {ok, created, ids, reason?}。

    同步阻塞调用（本地推理 20-60 秒），调用方（API 层）应放线程池。
    """
    category = (category or "").strip()
    sub_category = (sub_category or "").strip() or None
    if not category and not sub_category:
        return {"ok": False, "created": 0, "ids": [], "reason": "缺少目标知识点"}

    key = (category, sub_category or "")
    now = time.time()
    with _run_lock:
        # skip_cooldown：批量扩充脚本按知识点逐个顺序调用，天然不会撞车
        # （与前端并发重试风暴是两回事），冷却期只保护前端触发路径
        if not skip_cooldown and now - _last_run.get(key, 0) < _COOLDOWN_SECONDS:
            return {"ok": False, "created": 0, "ids": [],
                    "reason": f"该模块 {_COOLDOWN_SECONDS} 秒内已生成过，稍后再试"}
        _last_run[key] = now

    norms, recent = _existing_norms(main_db, category or (sub_category or ""), sub_category)

    snippets: list[str] = []
    if use_web:
        from .websearch import search_snippets
        snippets = search_snippets(
            f"高考数学 {category} {sub_category or ''} 典型例题", limit=3)

    prompt = _build_prompt(category or (sub_category or ""), sub_category,
                           max(1, min(5, count)), recent, snippets, type_mix)

    try:
        from .cockpit import get_airouter
        router = get_airouter()
        decision = router.decide(3, task_type="generate")
        if not decision.usable:
            return {"ok": False, "created": 0, "ids": [],
                    "reason": "AI 引擎不可用：请在设置页填入云端 API Key（如智谱 GLM 永久免费）后再现场出题"}
        # 出题是批量长生成，放宽到 300s；use_cache=False 保证同一模块多次生成不重复
        reply, _reasoning = router._complete(  # noqa: SLF001
            decision, prompt,
            system="你是高考数学命题专家，只输出 JSON，不要解释。",
            temperature=0.4, timeout=300, use_cache=False,
        )
    except Exception as exc:  # noqa: BLE001
        _logger.warning("AI 出题失败：%s", exc)
        return {"ok": False, "created": 0, "ids": [], "reason": f"AI 出题失败：{exc}"}

    items = [_validate_item(i) for i in _parse_reply(reply)]
    items = [i for i in items if i]
    if not items:
        return {"ok": False, "created": 0, "ids": [],
                "reason": "AI 输出无法解析为合格题目，请重试"}

    # 自洽校验：独立重解一遍，答案对不上的题绝不入库（审计 #25）
    items = verify_generated_items(router, items)
    if not items:
        return {"ok": False, "created": 0, "ids": [],
                "reason": "生成的题目未通过答案自洽校验（复解结果与声称答案不一致），已全部丢弃，请重试"}

    from apex_db.crud import questions as questions_crud
    from apex_db.models import Question

    ids: list[int] = []
    for it in items:
        if _is_duplicate(main_db, it["content"], norms):
            continue
        qid = questions_crud.create(main_db, Question(
            content=it["content"], answer=it["answer"],
            category=category or "综合",
            sub_category=it["sub_category"] or (sub_category or ""),
            difficulty=it["difficulty"], source="ai_generated",
            question_type=it["question_type"],
            options=json.dumps(it["options"], ensure_ascii=False),
        ))
        from .courses import auto_generate_question_figure
        auto_generate_question_figure(main_db, qid, it["content"])
        # 解答题的完整解题过程写入 solutions 表——此前 answer 字段只存最终
        # 结论，解题过程若不落地，学生做完解答题就没有参考解法可看
        if it["question_type"] == "solution" and it.get("solution"):
            from apex_db.crud import solutions as solutions_crud
            from apex_db.models import Solution
            safe_call(lambda q=qid, s=it["solution"]: solutions_crud.create(
                main_db, Solution(question_id=q, method_name="AI 生成解答",
                                  content=s, is_optimal=True)), None)
        # 绑定知识点：AI 出的题若不建立 Q 矩阵关联，又会掉回"87% 题无知识点"
        # 的坑（这正是本轮修复的认知诊断数据地基问题）——目标知识点已知时直接建
        if sub_category:
            _link_to_named_knowledge(main_db, qid, sub_category)
        norms.add(_norm_content(it["content"]))
        ids.append(qid)

    if not ids:
        return {"ok": False, "created": 0, "ids": [],
                "reason": "生成的题目与已有题重复，已全部丢弃（避免重复题），请稍后重试"}
    _logger.info("AI 为「%s·%s」出题 %d 道（联网素材 %d 条）",
                 category, sub_category or "-", len(ids), len(snippets))
    return {"ok": True, "created": len(ids), "ids": ids,
            "web_refs": len(snippets)}
