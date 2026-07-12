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


class _FakeApiConfig:
    """API 优先路由测试用的最小配置对象。"""

    def __init__(self, **overrides):
        self.api_enabled = True
        self.api_provider = "deepseek"
        self.api_key = "sk-test-key"
        self.api_base_url = ""
        self.api_model = ""
        self.api_model_fast = ""
        self.api_timeout = 30
        self.api_monthly_budget = 200.0
        self.api_overflow_threshold = 2
        self.vision_provider = ""
        self.vision_api_key = ""
        self.vision_model = ""
        self.ollama_base_url = "http://localhost:11434"
        self.ollama_model = "qwen2.5-math:7b"
        self.ollama_timeout = 60
        self.prefer_local_model = False
        self.data_dir = None  # 由测试注入 tmp_path
        for k, v in overrides.items():
            setattr(self, k, v)


class TestApiFirstRouting:
    """v5.7 路由翻转：API 优先，本地兜底。"""

    def _router(self, tmp_path, **overrides):
        from apex_web.core.cockpit import AIRouter
        cfg = _FakeApiConfig(**overrides)
        cfg.data_dir = tmp_path
        return AIRouter(config=cfg)

    def test_api_first_when_key_present(self, tmp_path):
        router = self._router(tmp_path)
        decision = router.decide(3, task_type="judge")
        assert decision.provider == "api"
        # deepseek 预设 strong 槽（不能再是已停用的 deepseek-chat/reasoner）
        assert decision.model == "deepseek-v4-flash"

    def test_fast_slot_for_enrich_tasks(self, tmp_path):
        router = self._router(tmp_path, api_provider="zhipu")
        strong = router.decide(3, task_type="judge")
        fast = router.decide(3, task_type="enrich")
        assert strong.model == "glm-4.7-flash"
        assert fast.model == "glm-4.7-flash"
        # 显式 fast 模型优先于预设
        router2 = self._router(tmp_path, api_provider="zhipu", api_model_fast="my-fast")
        assert router2.decide(3, task_type="enrich").model == "my-fast"
        assert router2.decide(3, task_type="judge").model == "glm-4.7-flash"

    def test_no_key_falls_back_local(self, tmp_path, monkeypatch):
        router = self._router(tmp_path, api_key="")
        monkeypatch.setattr(router, "_ollama_alive", lambda: False)
        decision = router.decide(3, task_type="chat")
        assert decision.provider == "none"

    def test_budget_exceeded_falls_back_local(self, tmp_path, monkeypatch):
        router = self._router(tmp_path, api_monthly_budget=1.0)
        monkeypatch.setattr(router, "api_cost_report", lambda: {"cost_cny": 5.0})
        monkeypatch.setattr(router, "_ollama_alive", lambda: True)
        monkeypatch.setattr(router, "_has_model", lambda m: True)
        monkeypatch.setattr(router, "_resolve_local_model", lambda m: m)
        decision = router.decide(3, task_type="judge")
        assert decision.provider == "ollama"

    def test_zero_budget_means_unlimited(self, tmp_path, monkeypatch):
        router = self._router(tmp_path, api_monthly_budget=0)
        monkeypatch.setattr(router, "api_cost_report", lambda: {"cost_cny": 99999.0})
        assert router.decide(3).provider == "api"

    def test_prefer_local_mode_keeps_local_first(self, tmp_path, monkeypatch):
        router = self._router(tmp_path, prefer_local_model=True)
        monkeypatch.setattr(router, "_ollama_alive", lambda: True)
        monkeypatch.setattr(router, "_has_model", lambda m: True)
        monkeypatch.setattr(router, "_resolve_local_model", lambda m: m)
        decision = router.decide(3, task_type="judge")
        assert decision.provider == "ollama"

    def test_prefer_local_offline_overflows_to_api(self, tmp_path, monkeypatch):
        router = self._router(tmp_path, prefer_local_model=True)
        monkeypatch.setattr(router, "_ollama_alive", lambda: False)
        decision = router.decide(3, task_type="judge")
        assert decision.provider == "api"

    def test_custom_provider_requires_base_url(self, tmp_path):
        router = self._router(tmp_path, api_provider="custom", api_model="m")
        assert router.api_ready is False  # 无 base_url
        router2 = self._router(tmp_path, api_provider="custom",
                               api_model="m", api_base_url="https://x.example/v1")
        assert router2.api_ready is True

    def test_vision_follows_main_provider(self, tmp_path):
        router = self._router(tmp_path, api_provider="zhipu")
        assert router.vision_ready is True
        assert router.vision_model == "glm-4v-flash"
        # deepseek 无视觉预设 → 未配置视觉时不可用
        router2 = self._router(tmp_path)
        assert router2.vision_ready is False

    def test_vision_independent_provider(self, tmp_path):
        router = self._router(tmp_path, vision_provider="zhipu", vision_api_key="vk-1")
        assert router.vision_ready is True
        assert router.vision_base_url.startswith("https://open.bigmodel.cn")

    def test_cost_recording_split_rates(self, tmp_path):
        router = self._router(tmp_path)
        router._record_api_cost({"prompt_tokens": 1_000_000, "completion_tokens": 500_000})
        report = router.api_cost_report()
        # deepseek：1.0 元/M 输入 + 2.0 元/M 输出 → 1.0 + 1.0 = 2.0 元
        assert abs(report["cost_cny"] - 2.0) < 1e-6
        assert report["total_tokens"] == 1_500_000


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
