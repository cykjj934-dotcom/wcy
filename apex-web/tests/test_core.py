"""apex-web 测试：核心逻辑（practice, cockpit, dashboard）。"""

from __future__ import annotations

import pytest


class TestPracticeLogic:
    """测试 apex_web.core.practice 中的纯逻辑函数。"""

    def test_norm_compare_basic(self):
        from apex_web.core.practice import _norm_compare
        assert _norm_compare("x = 5") == _norm_compare("x=5")

    def test_strip_math(self):
        from apex_web.core.practice import _strip_math
        result = _strip_math("$x^2 + 1$")
        assert "$" not in result

    def test_exclude_ids_int(self):
        from apex_web.core.practice import _exclude_ids
        assert _exclude_ids(5) == [5]

    def test_exclude_ids_list(self):
        from apex_web.core.practice import _exclude_ids
        assert _exclude_ids([1, 2, 3]) == [1, 2, 3]

    def test_exclude_ids_invalid(self):
        from apex_web.core.practice import _exclude_ids
        assert _exclude_ids(["abc", "123"]) == [123]

    def test_extract_core_answer_simple(self):
        from apex_web.core.practice import _extract_core_answer
        assert _extract_core_answer("5") == "5"

    def test_extract_core_answer_with_latex(self):
        from apex_web.core.practice import _extract_core_answer
        result = _extract_core_answer("答案是 $x=5$")
        assert "x=5" in result

    def test_first_step_period(self):
        from apex_web.core.practice import _first_step
        assert _first_step("第一。第二。") == "第一。"

    def test_first_step_semicolon(self):
        from apex_web.core.practice import _first_step
        # 句号优先级高于分号，所以"第一。第二;" → "第一。"
        assert _first_step("第一。第二;第三") == "第一。"

    def test_normalize_condition(self):
        from apex_web.core.practice import _normalize_condition
        result = _normalize_condition("充分不必要条件")
        assert result == "充分不必要"

    def test_is_condition_answer_true(self):
        from apex_web.core.practice import _is_condition_answer
        assert _is_condition_answer("充分不必要") is True
        assert _is_condition_answer("充要") is True

    def test_is_condition_answer_false(self):
        from apex_web.core.practice import _is_condition_answer
        assert _is_condition_answer("5") is False

    def test_text_similarity_identical(self):
        from apex_web.core.practice import _text_similarity
        assert _text_similarity("你好", "你好") > 0.9

    def test_text_similarity_different(self):
        from apex_web.core.practice import _text_similarity
        assert _text_similarity("你好", "再见") < 0.5

    def test_judgeable_algebraic(self):
        from apex_web.core.practice import _judgeable_algebraic
        assert _judgeable_algebraic("x^2 + 1") is True
        assert _judgeable_algebraic("你好") is False

    def test_as_set_basic(self):
        from apex_web.core.practice import _as_set
        result = _as_set("{1, 2, 3}")
        assert result is not None
        assert "1" in result or "3" in result


class TestCockpitLogic:
    """测试 AIRouter 的路由逻辑。"""

    def test_split_think_basic(self):
        from apex_web.core.cockpit import _split_think
        text = "<think>思考过程</think>答案是5"
        reasoning, clean = _split_think(text)
        assert "思考过程" in reasoning
        assert "答案是5" in clean

    def test_split_think_no_think(self):
        from apex_web.core.cockpit import _split_think
        reasoning, clean = _split_think("直接答案")
        assert reasoning == ""
        assert clean == "直接答案"

    def test_extract_json_valid(self):
        from apex_web.core.cockpit import _extract_json
        result = _extract_json('{"key": "value"}')
        assert result == {"key": "value"}

    def test_extract_json_fenced(self):
        from apex_web.core.cockpit import _extract_json
        result = _extract_json("```json\n{\"key\": \"value\"}\n```")
        assert result == {"key": "value"}

    def test_extract_json_invalid(self):
        from apex_web.core.cockpit import _extract_json
        assert _extract_json("not json") is None

    def test_judgeable_true(self):
        from apex_web.core.cockpit import _judgeable
        assert _judgeable("x^2 + 1") is True

    def test_judgeable_false_chinese(self):
        from apex_web.core.cockpit import _judgeable
        assert _judgeable("答案是五") is False

    def test_judgeable_false_too_long(self):
        from apex_web.core.cockpit import _judgeable
        assert _judgeable("a" * 100) is False

    def test_heuristic_verdict_positive(self):
        from apex_web.core.cockpit import AIRouter
        correct, etype = AIRouter._heuristic_verdict("回答正确，做得好！")
        assert correct is True
        assert etype is None

    def test_heuristic_verdict_negative(self):
        from apex_web.core.cockpit import AIRouter
        correct, etype = AIRouter._heuristic_verdict("回答错误，应该是5")
        assert correct is False

    def test_sympy_equiv_none(self):
        from apex_web.core.cockpit import _sympy_equiv
        # 中文答案 → 无法判定
        assert _sympy_equiv("五", "5") is None

    def test_response_cache(self):
        from apex_web.core.cockpit import ResponseCache
        cache = ResponseCache(max_size=10, ttl=60)
        cache.put("prompt", "system", 0.5, "model", ("clean", "reasoning"))
        result = cache.get("prompt", "system", 0.5, "model")
        assert result == ("clean", "reasoning")

        # 不同 key 不命中
        assert cache.get("other", "system", 0.5, "model") is None

        # 统计
        stats = cache.stats
        assert stats["hits"] == 1
        assert stats["misses"] == 1
        assert stats["size"] == 1

    def test_load_monitor(self):
        from apex_web.core.cockpit import LoadMonitor
        import time
        monitor = LoadMonitor()
        monitor.record(0.5, "ollama", "ollama", True)
        monitor.record(1.0, "ollama", "ollama", True)
        monitor.record(0.3, "api", "api", False)

        lat = monitor.get_latency("ollama")
        assert lat["count"] == 2
        assert lat["avg_ms"] > 0

        assert monitor.is_degraded("ollama") is False
        assert monitor.is_degraded("api") is False


class TestDashboardLogic:
    """测试 dashboard 核心逻辑。"""

    def test_learning_analytics_structure(self):
        from apex_web.core.dashboard import learning_analytics
        from apex_db import Database
        import tempfile, os

        td = tempfile.mkdtemp()
        db_path = os.path.join(td, "test.db")
        db = Database(db_path)
        db.initialize()

        data = learning_analytics(db)
        assert "modules" in data
        assert "recoverable_score" in data
        assert "weakest" in data
        assert "today_xp" in data
        assert "streak" in data
