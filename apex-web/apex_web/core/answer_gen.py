"""纯题目 → AI 自动解题补全答案与解析。

用户核心诉求：导入"只有题目没有答案"的文档也能用——系统自动解题补全。
无答案的题在补全前不进练习出题池（practice.figure_filter_sql 统一门禁），
补全后自动回归，学生侧永远拿不到"没有标准答案"的题。

设计取舍：
  * 生成即校验：选择题答案必须落在选项字母内且数量符合题型；填空答案
    不能长成一篇作文。校验不过带批评重试一次，仍不过就跳过留待人工
    （qbank「缺答案」清单可见，随时手工补）。
  * 解题走 generate 强槽——错误答案会把学生判错，比没有答案更糟，
    这里是"该用模型就把模型用足"的场景。
  * 后台线程逐题跑（api/question_family.py 的任务端点），随时可取消；
    导入入库后自动触发，不阻塞入库请求。
"""

from __future__ import annotations

import json
import re
from typing import Any

from apex_db import Database
from apex_logger import get_logger

from .util import sanitize_latex_content

_logger = get_logger("apex.answer_gen")

_VALID_LETTERS = set("ABCDEF")
_QTYPES = ("fill", "single_choice", "multi_choice", "solution")


def _build_prompt(content: str, qtype: str, options: list[dict[str, Any]]) -> str:
    if qtype in ("single_choice", "multi_choice"):
        opts = "\n".join(f"{o.get('key')}. {o.get('text')}" for o in options)
        kind = ("单选题（答案恰好一个字母）" if qtype == "single_choice"
                else "多选题（答案两个及以上字母）")
        return (f'解下面的高中数学{kind}，输出 JSON：'
                f'{{"answer": "答案字母", "solution": "解题过程（数学式用 LaTeX，行内 $...$）"}}\n\n'
                f"题目：{content}\n选项：\n{opts}")
    if qtype == "solution":
        return ('解下面的高中数学解答题，输出 JSON：'
                '{"answer": "各小问的最终结论（简明，数学式用 LaTeX）", '
                '"solution": "完整分步解答（按高考评分标准，数学式用 LaTeX，行内 $...$）"}\n\n'
                f"题目：{content}")
    return ('解下面的高中数学填空题，输出 JSON：'
            '{"answer": "最终答案（只写最简结果，数学式用 LaTeX）", '
            '"solution": "解题过程（数学式用 LaTeX，行内 $...$）"}\n\n'
            f"题目：{content}")


def validate_answer(qtype: str, options: list[dict[str, Any]], answer: str) -> str | None:
    """答案合法性校验。返回规范化答案；不合格返回 None。"""
    answer = (answer or "").strip()
    if not answer:
        return None
    if qtype in ("single_choice", "multi_choice"):
        letters = {c for c in answer.upper() if c.isalpha()}
        keys = {str(o.get("key", "")).upper() for o in options} & _VALID_LETTERS
        if not letters or not letters <= keys:
            return None
        if qtype == "single_choice" and len(letters) != 1:
            return None
        if qtype == "multi_choice" and len(letters) < 2:
            return None
        return "".join(sorted(letters))
    # 填空/解答的"最终答案"是结论不是过程——超长基本是模型把解答塞进了 answer
    if len(answer) > 400:
        return None
    return sanitize_latex_content(answer)


def generate_answer(content: str, qtype: str,
                    options: list[dict[str, Any]] | None = None) -> dict[str, str] | None:
    """AI 解一道题。返回 {"answer", "solution"}；AI 不可用/校验不过返回 None。"""
    from .ai_generate import tolerant_json_loads
    from .cockpit import get_airouter

    options = options or []
    if qtype not in _QTYPES:
        qtype = "fill"
    router = get_airouter()
    decision = router.decide(4, task_type="generate")
    if not decision.usable:
        return None
    prompt = _build_prompt(content, qtype, options)
    system = "你是高中数学老师，解题严谨、答案精确。只输出 JSON 对象，不要解释、不要代码围栏。"
    for _attempt in (1, 2):
        try:
            reply, _reasoning = router._complete(  # noqa: SLF001
                decision, prompt, system=system, temperature=0.1, timeout=180)
        except Exception as exc:  # noqa: BLE001
            _logger.warning("AI 解题调用失败：%s", exc)
            return None
        m = re.search(r"\{[\s\S]*\}", reply or "")
        data = tolerant_json_loads(m.group(0)) if m else None
        if isinstance(data, dict):
            answer = validate_answer(qtype, options, str(data.get("answer") or ""))
            if answer is not None:
                solution = sanitize_latex_content(str(data.get("solution") or "").strip())
                return {"answer": answer, "solution": solution}
        prompt += "\n\n注意：上一次输出的 answer 字段不合法（选择题只输出选项字母；填空只输出最终结果）。重新解答，只输出 JSON。"
    _logger.warning("AI 解题两轮均未产出合法答案（题型 %s）：%s…", qtype, content[:40])
    return None


def missing_answer_questions(db: Database, limit: int = 500) -> list[dict[str, Any]]:
    """缺答案题清单（主库）。"""
    rows = db.query_all(
        "SELECT id, content, question_type, options FROM questions "
        "WHERE TRIM(COALESCE(answer, '')) = '' ORDER BY id DESC LIMIT ?", (limit,))
    items: list[dict[str, Any]] = []
    for r in rows:
        try:
            options = json.loads(r["options"] or "[]")
        except (TypeError, ValueError):
            options = []
        items.append({"id": int(r["id"]), "content": r["content"] or "",
                      "question_type": r["question_type"] or "fill",
                      "options": options if isinstance(options, list) else []})
    return items


def missing_answer_count(db: Database) -> int:
    row = db.query_one(
        "SELECT COUNT(*) AS c FROM questions WHERE TRIM(COALESCE(answer, '')) = ''")
    return int(row["c"]) if row else 0


def fill_answer(db: Database, qid: int, content: str, qtype: str,
                options: list[dict[str, Any]]) -> bool:
    """为一道题生成并写入答案（questions.answer + solutions 解析）。"""
    result = generate_answer(content, qtype, options)
    if not result:
        return False
    db.execute("UPDATE questions SET answer = ? WHERE id = ?", (result["answer"], qid))
    if result.get("solution"):
        try:
            from apex_db.crud import solutions as solutions_crud
            from apex_db.models import Solution
            exists = db.query_one("SELECT id FROM solutions WHERE question_id = ?", (qid,))
            solutions_crud.create(db, Solution(
                question_id=qid, method_name="AI 自动解答",
                content=result["solution"], is_optimal=not exists))
        except Exception:  # noqa: BLE001
            _logger.warning("题 %d 的 AI 解析写入失败（答案已写入）", qid, exc_info=True)
    return True
