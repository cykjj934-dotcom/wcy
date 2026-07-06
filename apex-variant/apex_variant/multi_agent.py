"""多智能体闭环：R1 出题人 → SymPy 求解器 → R1 打磨官。

三个角色协作确保变式题质量：

1. **R1 出题人**：依据原题 + 错因 + 变式策略生成候选（AI 优先，无 AI 时本地兜底）。
2. **SymPy 求解器**：对每道候选自动求解验证（有解、答案不被证伪、条件自洽）。
3. **R1 打磨官**：对通过验证的候选做表述/陷阱二次优化。

不通过则重生（最多 ``max_rounds`` 轮），并统计各重通过率。整个流程对无网络环境
完全可用（自动退化为本地策略），测试中绝不发真实请求。
"""

from __future__ import annotations

import re
from typing import Any, Protocol

import sympy as sp
from apex_deepseek import ChatMessage, DeepSeekClient, Role
from apex_deepseek.exceptions import DeepSeekError
from apex_logger import get_logger
from apex_math.parser import parse_expression

from .exceptions import GenerationError
from .models import ErrorCause, PipelineStats, SolveCheck, VariantCandidate
from .mutant_strategies import get_strategy, local_generate

_logger = get_logger("apex.variant")

# 题面中数学片段（含可选关系符）的粗提取。
_MATH_FRAGMENT = re.compile(r"[0-9A-Za-z_^{}\\.\s\+\-\*/=()]{3,}")


class Solver(Protocol):
    """求解器协议：对一道候选变式做数学验证。"""

    def solve(self, candidate: VariantCandidate) -> SolveCheck:  # pragma: no cover - 协议
        ...


class SymPySolver:
    """基于 SymPy 的本地求解验证器。

    能本地算的绝不调 AI：尝试把题面中的方程解出来并与答案比对；无法完全求解时退化
    为结构有效性检查。任何解析异常都被吞掉并转化为「无法判定」，绝不抛出。
    """

    def solve(self, candidate: VariantCandidate) -> SolveCheck:
        """验证一道候选变式题。

        Args:
            candidate: 候选变式。

        Returns:
            :class:`SolveCheck`：是否有解、答案是否正确、是否自洽。
        """
        content = (candidate.content or "").strip()
        answer = (candidate.answer or "").strip()
        if not content:
            return SolveCheck(False, consistent=False, detail="题面为空，无法求解")

        eq_check = self._try_equation(content, answer)
        if eq_check is not None:
            return eq_check

        if self._parseable(content) or (answer and self._parseable(answer)):
            return SolveCheck(
                True,
                answer_correct=None,
                consistent=True,
                method="structural",
                detail="题面/答案结构有效，未做完全求解",
            )
        if answer:
            return SolveCheck(
                True,
                answer_correct=None,
                consistent=True,
                method="text",
                detail="纯文字题，按结构有效处理",
            )
        return SolveCheck(False, consistent=False, detail="无可验证的数学结构且无答案")

    # ---- 内部 ----

    @staticmethod
    def _parseable(text: str) -> bool:
        for frag in _candidate_fragments(text):
            try:
                parse_expression(frag)
                return True
            except Exception:  # noqa: BLE001 - 解析失败即视为不可解析
                continue
        return False

    def _try_equation(self, content: str, answer: str) -> SolveCheck | None:
        """若题面含可解方程，则求解并与答案比对。无法识别返回 None。"""
        relation = _extract_relation(content)
        if relation is None:
            return None
        lhs_txt, rhs_txt = relation
        try:
            lhs = parse_expression(lhs_txt)
            rhs = parse_expression(rhs_txt)
        except Exception:  # noqa: BLE001
            return None
        expr = sp.simplify(lhs - rhs)
        symbols = sorted(expr.free_symbols, key=lambda s: s.name)
        if not symbols:
            # 常数等式：判断是否恒成立（自洽）。
            consistent = bool(sp.simplify(expr) == 0)
            return SolveCheck(
                consistent,
                answer_correct=None,
                consistent=consistent,
                method="identity",
                detail="常数等式自洽性检查",
            )
        try:
            solutions = sp.solve(expr, symbols[0])
        except Exception:  # noqa: BLE001
            return None
        if not solutions:
            return SolveCheck(
                False, consistent=False, method="solve", detail="方程无解"
            )
        # 仅保留实数解（高中题在实数域）：可判定为非实数的解被剔除；无法判定(None)的保留。
        real_solutions = [s for s in solutions if getattr(s, "is_real", None) is not False]
        if not real_solutions:
            return SolveCheck(
                False, consistent=False, method="solve", detail="方程在实数域无解"
            )
        answer_correct = self._check_answer(real_solutions, answer)
        return SolveCheck(
            True,
            answer_correct=answer_correct,
            consistent=True,
            method="solve",
            detail=f"实数域解得 {len(real_solutions)} 个解",
        )

    @staticmethod
    def _check_answer(solutions: list[Any], answer: str) -> bool | None:
        answer = (answer or "").strip()
        if not answer:
            return None
        # 先直接解析整串答案（短答案如 "3" 不会被片段过滤掉），再退化到片段。
        candidates = [answer, *_candidate_fragments(answer)]
        whole_concrete = False
        for idx, frag in enumerate(candidates):
            try:
                ans_expr = parse_expression(frag)
            except Exception:  # noqa: BLE001
                continue
            if idx == 0 and not ans_expr.free_symbols:
                whole_concrete = True  # 整串答案是一个确定数值
            for sol in solutions:
                try:
                    if sp.simplify(ans_expr - sol) == 0:
                        return True
                except Exception:  # noqa: BLE001
                    continue
        # 整串答案是确定数值却不等于任何解 → 证伪；区间/集合/多值答案无法整体解析 → 不证伪。
        if whole_concrete:
            return False
        return None


def _candidate_fragments(text: str) -> list[str]:
    """从文本中提取可能的数学片段（含 $...$ 与裸表达式）。"""
    text = text or ""
    dollar = re.findall(r"\$(.+?)\$", text)
    frags = list(dollar)
    frags.extend(m.group(0).strip() for m in _MATH_FRAGMENT.finditer(text))
    # 去重 + 去过短，长片段优先（更可能是完整表达式）。
    uniq = sorted({f.strip() for f in frags if len(f.strip()) >= 2}, key=len, reverse=True)
    return uniq


def _extract_relation(content: str) -> tuple[str, str] | None:
    """从题面中提取一个 ``lhs = rhs`` 关系（取首个含未知数的等式）。"""
    for frag in _candidate_fragments(content):
        if frag.count("=") != 1:
            continue
        lhs, rhs = frag.split("=", 1)
        lhs, rhs = lhs.strip(), rhs.strip()
        if lhs and rhs and re.search(r"[A-Za-z]", lhs + rhs):
            return lhs, rhs
    return None


# ---------------------------------------------------------------------------
# AI 提示词
# ---------------------------------------------------------------------------

_GEN_PROMPT = """你是资深高中数学命题人。请针对学生的**具体错因**生成靶向变式题。

【原题】
{original}

【学生错因】
类型：{error_type}
细节：{detail}

【变式策略：{strategy_name}】
{prompt_hint}
示例方向：{examples}

【要求】
- 生成 {count} 道题干场景**完全不同**、但考察**同一易错逻辑**的变式题
- 形式新颖，避免与原题雷同（不是改数字）
- 每题埋设 1 个典型易错点
- 给出参考答案与预期最优解法

请只输出 JSON 数组（不要多余文字）：
[{{"content": str, "answer": str, "difficulty": float, "trap": str,
"knowledge_points": [str], "solution_method": str}}]"""

_POLISH_PROMPT = """你是资深高中数学审题官。请对下面这道变式题做二次打磨优化。

【题目】{content}
【参考答案】{answer}
【易错点】{trap}

【打磨要求】
- 检查表述是否清晰无歧义
- 检查教育价值（是不是好题）与陷阱设置是否巧妙
- 在不改变考点的前提下润色题面、强化陷阱

请只输出 JSON（不要多余文字）：
{{"content": str, "answer": str, "difficulty": float, "trap": str, "solution_method": str}}"""


class MultiAgentPipeline:
    """变式题生成的三重审核闭环。"""

    def __init__(
        self,
        *,
        client: DeepSeekClient | None = None,
        solver: Solver | None = None,
    ) -> None:
        """
        Args:
            client: 可注入的 DeepSeek 客户端；为 None 时全程本地兜底。
            solver: 可注入的求解器；默认 :class:`SymPySolver`。
        """
        self._client = client
        self._solver = solver or SymPySolver()

    # ---- 第一重：出题人 ----

    def generate(
        self, original_content: str, cause: ErrorCause, count: int
    ) -> list[VariantCandidate]:
        """生成候选变式题（AI 优先，失败/无 client 时本地兜底）。"""
        if self._client is not None:
            try:
                return self._ai_generate(original_content, cause, count)
            except (DeepSeekError, GenerationError) as exc:
                _logger.warning("AI 变式生成失败，回退本地策略：%s", exc)
        return local_generate(cause, original_content, count)

    def _ai_generate(
        self, original_content: str, cause: ErrorCause, count: int
    ) -> list[VariantCandidate]:
        strategy = get_strategy(cause.variant_type)
        prompt = _GEN_PROMPT.format(
            original=original_content,
            error_type=cause.error_type,
            detail=cause.detail or "（未提供）",
            strategy_name=strategy.name,
            prompt_hint=strategy.prompt_hint,
            examples="；".join(strategy.examples) or "（无）",
            count=count,
        )
        data = self._client.chat_structured(
            [ChatMessage(Role.USER, prompt)],
            call_type="variant_generate",
            validator=_is_list,
        )
        out: list[VariantCandidate] = []
        for item in data:
            if not isinstance(item, dict) or not str(item.get("content", "")).strip():
                continue
            out.append(
                VariantCandidate(
                    content=str(item["content"]).strip(),
                    answer=str(item.get("answer", "")).strip(),
                    difficulty=_clamp01(item.get("difficulty", 0.5)),
                    trap=str(item.get("trap", "")).strip(),
                    variant_type=cause.variant_type,
                    knowledge_points=[str(k) for k in item.get("knowledge_points", [])],
                    solution_method=str(item.get("solution_method", "")).strip(),
                    source="ai",
                )
            )
        if not out:
            raise GenerationError(
                "AI 未产出有效候选变式。修复建议：检查提示词或改用本地策略。"
            )
        return out

    # ---- 第二重：求解验证 ----

    def verify(self, candidate: VariantCandidate) -> SolveCheck:
        """对单道候选做 SymPy 求解验证。"""
        return self._solver.solve(candidate)

    # ---- 第三重：打磨官 ----

    def polish(self, candidate: VariantCandidate) -> VariantCandidate:
        """对候选做二次打磨（AI 优先，无 client 时本地轻打磨并标记）。"""
        if self._client is not None:
            try:
                return self._ai_polish(candidate)
            except DeepSeekError as exc:
                _logger.warning("AI 打磨失败，保留原候选：%s", exc)
        candidate.polished = True
        return candidate

    def _ai_polish(self, candidate: VariantCandidate) -> VariantCandidate:
        prompt = _POLISH_PROMPT.format(
            content=candidate.content,
            answer=candidate.answer or "（未提供）",
            trap=candidate.trap or "（未提供）",
        )
        data = self._client.chat_structured(
            [ChatMessage(Role.USER, prompt)],
            required_keys=["content"],
            call_type="variant_generate",
        )
        return VariantCandidate(
            content=str(data.get("content") or candidate.content).strip(),
            answer=str(data.get("answer") or candidate.answer).strip(),
            difficulty=_clamp01(data.get("difficulty", candidate.difficulty)),
            trap=str(data.get("trap") or candidate.trap).strip(),
            variant_type=candidate.variant_type,
            knowledge_points=candidate.knowledge_points,
            solution_method=str(data.get("solution_method") or candidate.solution_method).strip(),
            source=candidate.source,
            polished=True,
        )

    # ---- 闭环编排 ----

    def run(
        self,
        original_content: str,
        cause: ErrorCause,
        *,
        count: int = 3,
        max_rounds: int = 2,
    ) -> tuple[list[VariantCandidate], list[VariantCandidate], PipelineStats]:
        """执行完整三重闭环，必要时重生。

        Args:
            original_content: 原题题面。
            cause: 错因（含变式类型）。
            count: 期望合格成品数量。
            max_rounds: 最大重生轮数。

        Returns:
            ``(passed, rejected, stats)``：通过三重审核的候选、被淘汰的候选、统计。
        """
        passed: list[VariantCandidate] = []
        rejected: list[VariantCandidate] = []
        stats = PipelineStats()

        for round_idx in range(max_rounds):
            stats.rounds = round_idx + 1
            need = count - len(passed)
            if need <= 0:
                break
            # 多生成一些以抵消淘汰率。
            batch = self.generate(original_content, cause, max(need + 1, count))
            stats.generated += len(batch)
            for cand in batch:
                check = self.verify(cand)
                if not check.passed:
                    cand.trap = cand.trap or check.detail
                    rejected.append(cand)
                    continue
                stats.solved += 1
                polished = self.polish(cand)
                stats.polished += 1
                passed.append(polished)
                if len(passed) >= count:
                    break

        stats.accepted = len(passed)
        return passed, rejected, stats


def _is_list(obj: Any) -> bool:
    """结构化输出必须是 JSON 数组（内容是否合格交由 ``_ai_generate`` 过滤）。"""
    return isinstance(obj, list)


def _clamp01(value: Any) -> float:
    try:
        return max(0.0, min(1.0, float(value)))
    except (TypeError, ValueError):
        return 0.5
