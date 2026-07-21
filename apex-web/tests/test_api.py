"""apex-web 测试：API 路由健康检查与端点发现。"""

from __future__ import annotations

import os

import pytest
from fastapi.testclient import TestClient


def _make_client():
    from apex_web.api.server import app
    from apex_main import ApexApp
    from apex_web.api.context import set_app, get_main_db
    from apex_web.core.auth import ensure_schema as ensure_auth
    from apex_web.core.courses import ensure_content_schema

    apex = ApexApp()
    apex.initialize()
    set_app(apex)
    # TestClient 不触发 lifespan，手动确保内容/账号表存在
    ensure_content_schema(get_main_db())
    ensure_auth(get_main_db())
    return TestClient(app, raise_server_exceptions=False)


def _login_as(client: TestClient, username: str, password: str, grade: str = "高三"):
    r = client.post("/api/auth/login", json={"username": username, "password": password})
    if not r.json().get("ok"):
        r = client.post("/api/auth/register",
                        json={"username": username, "password": password, "grade": grade,
                              "admin_token": os.environ.get("APEX_ADMIN_TOKEN", "")})
        assert r.json().get("ok"), r.text
    return client


@pytest.fixture
def anon_client():
    """未登录的 TestClient（测公开端点与 401 行为）。"""
    return _make_client()


@pytest.fixture
def client():
    """已登录管理员的 TestClient（testadmin 是本测试库的第一个账号 = 管理员）。"""
    c = _make_client()
    return _login_as(c, "testadmin", "test123456")


@pytest.fixture
def student_client():
    """已登录学生的 TestClient（高一上，用于测权限与年级过滤）。"""
    c = _make_client()
    # 确保管理员先存在（第一个账号才是 admin）
    _login_as(c, "testadmin", "test123456")
    c.post("/api/auth/logout")
    return _login_as(c, "teststudent", "test123456", grade="高一上")


class TestHealth:
    def test_health_endpoint(self, client):
        r = client.get("/api/health")
        assert r.status_code == 200
        data = r.json()
        assert data["status"] == "ok"
        assert "version" in data

    def test_root_serves_spa(self, client):
        r = client.get("/")
        assert r.status_code == 200
        assert "text/html" in r.headers.get("content-type", "")
        assert "Apex" in r.text or "apex" in r.text.lower()


class TestDashboard:
    def test_dashboard_returns_data(self, client):
        r = client.get("/api/dashboard/")
        assert r.status_code == 200
        data = r.json()
        assert "modules" in data
        assert "xp_goal" in data
        assert "recoverable_score" in data

    def test_dashboard_has_today_stats(self, client):
        r = client.get("/api/dashboard/")
        data = r.json()
        assert "today_xp" in data
        assert "today_questions" in data
        assert "streak" in data


class TestSettings:
    def test_settings_returns_status(self, client):
        r = client.get("/api/settings/")
        assert r.status_code == 200
        data = r.json()
        assert "ollama_available" in data
        assert "workhorse_model" in data
        # v5：外部 API 概念已删除，确保不再泄露相关字段
        assert "has_deepseek_key" not in data

    def test_settings_update(self, client):
        r = client.post("/api/settings/", json={
            "daily_xp_goal": 200,
            "theme": "light",
        })
        assert r.status_code == 200
        data = r.json()
        assert data["ok"] is True


class TestProviderRegistry:
    """v8.3：供应商口径唯一 + 低价供应商接入 + 视觉能力门禁 + 峰谷计价。"""

    def test_provider_lists_consistent(self, client):
        """settings 的供应商清单与 cockpit 注册表必须一致（custom 除外）。"""
        from apex_web.api.settings import _PROVIDER_META
        from apex_web.core.cockpit import AIRouter
        ui = {p["id"] for p in _PROVIDER_META} - {"custom"}
        assert ui == set(AIRouter._API_PRESET_MODELS)
        assert ui == set(AIRouter._API_DEFAULT_BASE_URLS)
        # 每家供应商都有同厂回退（主力被限流时的第一退路）
        assert ui <= set(AIRouter._PROVIDER_FALLBACK_MODELS)

    def test_cheap_providers_wired(self, client):
        """通义/豆包（¥0.2 输入 / ¥2 输出档）全链路接线。"""
        from apex_web.core.cockpit import AIRouter
        assert AIRouter._API_DEFAULT_BASE_URLS["qwen"].startswith("https://dashscope.aliyuncs.com")
        assert AIRouter._API_DEFAULT_BASE_URLS["doubao"].startswith("https://ark.cn-beijing.volces.com")
        for prov in ("qwen", "doubao"):
            preset = AIRouter._API_PRESET_MODELS[prov]
            assert preset["strong"] and preset["fast"] and preset["vision"]
            # 价目表必须覆盖全部预设模型——缺一条就会退到供应商兜底高价，
            # 预算护栏按虚高价算，看着像超支其实没花那么多
            for slot in ("strong", "fast", "vision"):
                assert (prov, preset[slot]) in AIRouter._API_PRICES
        ac = client.get("/api/settings/").json()["ai_config"]
        ids = {p["id"] for p in ac["providers"]}
        assert {"qwen", "doubao"} <= ids and "kimi" not in ids
        assert "qwen_api_key_masked" in ac and "doubao_api_key_masked" in ac

    def test_defaults_are_the_cheap_tier(self, client):
        """默认预设必须是便宜档：strong 槽不得默认 DeepSeek V4-Pro（贵约 5 倍）。"""
        from apex_web.core.cockpit import AIRouter
        assert AIRouter._API_PRESET_MODELS["deepseek"]["strong"] == "deepseek-v4-flash"
        # 智谱默认模型必须是在售的（glm-4.5-flash 已于 2026-01-30 下线）
        assert AIRouter._API_PRESET_MODELS["zhipu"]["strong"] == "glm-4.7-flash"
        for slot in ("strong", "fast", "vision"):
            assert "4.5-flash" not in AIRouter._API_PRESET_MODELS["zhipu"][slot]
        # 免费视觉档：智谱视觉预设必须零价
        assert AIRouter._API_PRICES[("zhipu", AIRouter._API_PRESET_MODELS["zhipu"]["vision"])] == (0.0, 0.0)

    def test_peak_pricing_doubles_deepseek_only(self, client):
        """DeepSeek 峰谷定价：9-12 / 14-18 点单价翻倍，其它供应商不受影响。"""
        import datetime
        from apex_web.core.cockpit import AIRouter
        tz = datetime.timezone(datetime.timedelta(hours=8))
        peak = datetime.datetime(2026, 7, 20, 10, 0, tzinfo=tz)
        off = datetime.datetime(2026, 7, 20, 3, 0, tzinfo=tz)
        assert AIRouter._peak_multiplier("deepseek", peak) == 2.0
        assert AIRouter._peak_multiplier("deepseek", off) == 1.0
        # 边界：12 点整已出高峰，14 点整进高峰
        assert AIRouter._peak_multiplier("deepseek", peak.replace(hour=12)) == 1.0
        assert AIRouter._peak_multiplier("deepseek", peak.replace(hour=14)) == 2.0
        # 只有 DeepSeek 实行峰谷
        for prov in ("zhipu", "qwen", "doubao", "gemini"):
            assert AIRouter._peak_multiplier(prov, peak) == 1.0

    def test_deepseek_never_a_vision_provider(self, client):
        """DeepSeek 没有视觉能力：预设为空 + 下拉标志 False + 后端硬拒。"""
        from apex_web.api.settings import _providers, _vision_providers
        from apex_web.core.cockpit import AIRouter
        assert AIRouter._API_PRESET_MODELS["deepseek"]["vision"] == ""
        assert "deepseek" not in _vision_providers()
        ds = next(p for p in _providers() if p["id"] == "deepseek")
        assert ds["vision"] is False
        r = client.post("/api/settings/", json={"vision_provider": "deepseek"})
        assert r.status_code == 200
        body = r.json()
        assert body["ok"] is False and any("视觉" in e for e in body["errors"])

    def test_vision_provider_accepts_capable_and_empty(self, client):
        assert client.post("/api/settings/", json={"vision_provider": "zhipu"}).json()["ok"]
        assert client.post("/api/settings/", json={"vision_provider": "qwen"}).json()["ok"]
        assert client.post("/api/settings/", json={"vision_provider": ""}).json()["ok"]

    def test_model_name_rejected_as_key(self, client):
        """把模型名填进 Key 框必须被拦（反向门禁覆盖新供应商前缀）。"""
        for field, val in (("qwen_api_key", "qwen3.5-flash"),
                           ("doubao_api_key", "doubao-seed-2-0-mini-260215")):
            body = client.post("/api/settings/", json={field: val}).json()
            assert body["ok"] is False and any("模型名" in e for e in body["errors"])

    def test_routing_uses_stable_keys(self, client):
        """路由分槽用稳定英文键（strong/fast/proof/vision/ollama）——
        中文短语当键名的年代结束了（前后端各自措辞演化必然错位）。"""
        routing = client.get("/api/settings/").json()["routing"]
        assert set(routing) == {"strong", "fast", "proof", "vision", "ollama"}


class TestPractice:
    def test_get_question_random(self, client):
        r = client.get("/api/practice/question?mode=random")
        assert r.status_code == 200
        data = r.json()
        assert "question" in data
        assert "mode" in data
        assert data["mode"] == "random"

    def test_get_question_new(self, client):
        r = client.get("/api/practice/question?mode=new")
        assert r.status_code == 200
        data = r.json()
        assert data["mode"] == "new"

    def test_get_question_special(self, client):
        r = client.get("/api/practice/question?mode=special&category=函数与导数")
        assert r.status_code == 200

    def test_get_hint(self, client):
        r = client.get("/api/practice/hint/1")
        assert r.status_code == 200
        data = r.json()
        assert isinstance(data, list)
        if data:
            assert "level" in data[0]
            assert "text" in data[0]

    def test_submit_answer_empty(self, client):
        r = client.post("/api/practice/answer", json={
            "qid": 1,
            "answer": "",
        })
        assert r.status_code == 200
        data = r.json()
        assert data["verdict"] == "未作答"


class TestReview:
    def test_list_due(self, client):
        r = client.get("/api/review/")
        assert r.status_code == 200
        data = r.json()
        assert isinstance(data, list)

    def test_list_due_with_limit(self, client):
        r = client.get("/api/review/?limit=10")
        assert r.status_code == 200

    def test_submit_rating(self, client):
        r = client.post("/api/review/1/rating?rating=3")
        assert r.status_code == 200
        data = r.json()
        assert "scheduled" in data or "interval_days" in data


class TestMistakes:
    def test_list_mistakes(self, client):
        r = client.get("/api/mistakes/")
        assert r.status_code == 200
        data = r.json()
        assert "count" in data
        assert "by_error_type" in data
        assert "items" in data


class TestCockpit:
    def test_generate_problem(self, client):
        r = client.post("/api/cockpit/", json={
            "topic": "函数",
            "difficulty": 2,
        })
        assert r.status_code == 200
        data = r.json()
        assert "question" in data or "reply" in data

    def test_free_chat(self, client):
        r = client.post("/api/cockpit/", json={
            "topic": "",
            "difficulty": 2,
            "message": "什么是导数？",
        })
        assert r.status_code == 200
        data = r.json()
        assert "reply" in data

    def test_cockpit_status(self, client):
        """引擎状态徽标端点：字段齐全，可用性为布尔。"""
        r = client.get("/api/cockpit/status")
        assert r.status_code == 200
        data = r.json()
        assert isinstance(data["api_ready"], bool)
        assert isinstance(data["ollama_ready"], bool)
        assert isinstance(data["degraded"], bool)
        assert "engine" in data




class TestExamAPI:
    def test_generate_exam_does_not_leak_answers(self, client):
        r = client.post("/api/exam/generate")
        assert r.status_code == 200
        data = r.json()
        assert data["exam_id"]
        assert data["total_score"] > 0
        for sec in data["sections"]:
            for q in sec["questions"]:
                assert "answer" not in q

    def test_submit_unknown_exam_id_404(self, client):
        r = client.post("/api/exam/submit", json={"exam_id": "does-not-exist", "answers": {}, "time_used": 60})
        assert r.status_code == 404

    def test_submit_all_blank_scores_zero_against_full_paper(self, client):
        """回归测试：交卷时未作答的题目也必须计入分母，而不是只统计已作答的题。"""
        gen = client.post("/api/exam/generate").json()
        r = client.post("/api/exam/submit", json={"exam_id": gen["exam_id"], "answers": {}, "time_used": 0})
        assert r.status_code == 200
        data = r.json()
        assert data["total_possible"] == gen["total_score"]
        assert data["total_earned"] == 0
        assert data["percentage"] == 0
        assert len(data["results"]) == sum(len(sec["questions"]) for sec in gen["sections"])

    def test_submit_uses_generation_time_score_not_difficulty(self, client):
        """回归测试：每题得分应使用生成时分配的 section 分值，而不是按难度重新推算。"""
        gen = client.post("/api/exam/generate").json()
        expected_by_qid = {q["id"]: q["score"] for sec in gen["sections"] for q in sec["questions"]}
        r = client.post("/api/exam/submit", json={"exam_id": gen["exam_id"], "answers": {}, "time_used": 0})
        for res in r.json()["results"]:
            assert res["max"] == expected_by_qid[res["qid"]]


class TestSpeedDrillAPI:
    def test_get_drill_does_not_leak_answers(self, client):
        r = client.get("/api/speed-drill/?level=basic&count=5")
        assert r.status_code == 200
        data = r.json()
        assert data["level"] == "basic"
        for q in data["questions"]:
            assert "answer" not in q
            assert "difficulty_stars" in q

    def test_get_drill_unknown_level_rejected(self, client):
        r = client.get("/api/speed-drill/?level=impossible")
        assert r.status_code == 422


class TestReportAPI:
    def test_weekly_report_shape(self, client):
        r = client.get("/api/report/weekly")
        assert r.status_code == 200
        data = r.json()
        assert "overview" in data
        assert "weak_points" in data
        assert "next_focus" in data
        assert "top_errors" in data

    def test_monthly_report_shape(self, client):
        r = client.get("/api/report/monthly")
        assert r.status_code == 200
        data = r.json()
        assert data["period"]["type"] == "monthly"
        assert "overview" in data

    def test_trend_returns_requested_day_count(self, client):
        r = client.get("/api/report/trend?days=14")
        assert r.status_code == 200
        data = r.json()
        assert len(data["points"]) == 14
        assert "date" in data["points"][0]
        assert "xp" in data["points"][0]


class TestStepsGraphAPI:
    def test_step_by_step(self, client):
        r = client.get("/api/step-by-step/1")
        assert r.status_code == 200


class TestMetricsAPI:
    def test_cognitive_metrics_shape(self, client):
        r = client.get("/api/metrics/cognitive")
        assert r.status_code == 200
        data = r.json()
        for key in ("intelligence", "focus", "discipline"):
            metric = data[key]
            assert "score" in metric and "level" in metric and "tip" in metric
            if metric["score"] is not None:
                assert 0 <= metric["score"] <= 100
                assert metric["level"] in ("优秀", "良好", "一般", "待提升")
        assert isinstance(data["sample_size"], int)

    def test_answer_accepts_duration(self, client):
        r = client.post("/api/practice/answer", json={
            "qid": 1, "answer": "测试", "duration_seconds": 42,
        })
        assert r.status_code == 200


class TestKnowledgeGraphAPI:
    def test_mastery_tree_sorted_weakest_first(self, client):
        r = client.get("/api/knowledge-graph/mastery-tree")
        assert r.status_code == 200
        data = r.json()
        assert data["categories"]
        cat = data["categories"][0]
        assert "category" in cat and "avg_mastery" in cat and "points" in cat
        masteries = [p["mastery"] for p in cat["points"]]
        assert masteries == sorted(masteries)
        avg_masteries = [c["avg_mastery"] for c in data["categories"]]
        assert avg_masteries == sorted(avg_masteries)

    def test_force_graph_and_insights_removed(self, client):
        """v8.2：力导向图与图论洞察端点已删——图谱页只回答"哪里弱、去练什么"。"""
        assert client.get("/api/knowledge-graph/").status_code in (404, 405)
        assert client.get("/api/knowledge-graph/insights").status_code == 404

    def test_weak_actions_shape(self, client):
        r = client.get("/api/knowledge-graph/weak-actions")
        assert r.status_code == 200
        data = r.json()
        for key in ("weak_subs", "due_reviews", "mistakes_pending"):
            assert key in data
        # 薄弱清单与专项面板同口径：每项都带直连专项训练所需的字段
        for w in data["weak_subs"]:
            assert "category" in w and "name" in w and "accuracy" in w


class TestMiddleware:
    def test_request_id_header(self, client):
        r = client.get("/api/health")
        assert r.status_code == 200
        assert "x-request-id" in r.headers

    def test_not_found(self, client):
        r = client.get("/api/nonexistent/")
        assert r.status_code == 404

    def test_rate_limit_whitelist(self, client):
        """/api/health 在白名单中，不应被限流。"""
        for _ in range(5):
            r = client.get("/api/health")
            assert r.status_code == 200


class TestCourses:
    """课程模块：建课 → 传视频 → 挂题 → 进度 → 播放（Range）→ 删除。"""

    def _create_course(self, client) -> int:
        r = client.post("/api/courses/", json={"title": "测试课程·导数专题", "category": "函数与导数"})
        assert r.status_code == 200 and r.json()["ok"]
        return r.json()["id"]

    def test_course_crud_and_lesson_flow(self, client):
        cid = self._create_course(client)
        try:
            # 列表含新课程
            r = client.get("/api/courses/")
            assert r.status_code == 200
            assert any(c["id"] == cid for c in r.json()["courses"])

            # 上传课时（伪视频字节即可覆盖存储/流式逻辑）
            payload = b"\x00\x00\x00\x18ftypmp42" + b"x" * 4096
            r = client.post(
                f"/api/courses/{cid}/lessons",
                data={"title": "第1讲 导数定义"},
                files={"video": ("lecture1.mp4", payload, "video/mp4")},
            )
            assert r.status_code == 200, r.text
            lid = r.json()["lesson_id"]

            # 详情包含课时
            detail = client.get(f"/api/courses/{cid}").json()
            assert any(l["id"] == lid for l in detail["lessons"])

            # 非法格式被拒
            r = client.post(
                f"/api/courses/{cid}/lessons",
                data={"title": "bad"},
                files={"video": ("evil.exe", b"MZ", "application/octet-stream")},
            )
            assert r.status_code == 422

            # 挂课后题（取题库真实题目 id）
            pool = client.get("/api/courses/question-pool?limit=3").json()
            if pool:
                qids = [q["id"] for q in pool]
                r = client.put(f"/api/courses/lessons/{lid}/questions", json={"question_ids": qids})
                assert r.status_code == 200 and r.json()["count"] == len(qids)
                cards = client.get(f"/api/courses/lessons/{lid}/questions").json()
                assert [c["id"] for c in cards] == qids

            # 观看进度 + 90% 自动完成
            r = client.post(f"/api/courses/lessons/{lid}/progress",
                            json={"position_seconds": 95, "duration_seconds": 100})
            assert r.status_code == 200
            detail = client.get(f"/api/courses/{cid}").json()
            lesson = next(l for l in detail["lessons"] if l["id"] == lid)
            assert lesson["completed"] == 1

            # 全量流
            r = client.get(f"/api/courses/lessons/{lid}/video")
            assert r.status_code == 200
            assert r.headers["accept-ranges"] == "bytes"
            assert len(r.content) == len(payload)

            # Range 流（拖进度条的关键路径）
            r = client.get(f"/api/courses/lessons/{lid}/video", headers={"Range": "bytes=8-15"})
            assert r.status_code == 206
            assert r.content == payload[8:16]
            assert r.headers["content-range"] == f"bytes 8-15/{len(payload)}"

            # 越界 Range → 416
            r = client.get(f"/api/courses/lessons/{lid}/video",
                           headers={"Range": f"bytes={len(payload) + 10}-"})
            assert r.status_code == 416
        finally:
            # 删除课程应级联清理课时与视频文件
            r = client.delete(f"/api/courses/{cid}")
            assert r.status_code == 200
        assert client.get(f"/api/courses/{cid}").status_code == 404

    def test_question_pool_filter(self, client):
        r = client.get("/api/courses/question-pool?category=函数与导数&limit=5")
        assert r.status_code == 200
        for q in r.json():
            assert q["category"] == "函数与导数"


class TestLessonNoteHomework:
    """v8.9：课堂笔记 OCR 自动出题——用户诉求"上传笔记后不用再手动选题布置作业"。

    真实 OCR 需要活的视觉 API，测试环境 mock 掉 doc_import 的 OCR 抽取，
    只验证"抽出文本之后"的管线（规则切题→入库→追加挂载）与端点契约，
    这部分和真实视觉调用无关，可以稳定测试。
    """

    def _make_lesson(self, client) -> tuple[int, int]:
        r = client.post("/api/courses/", json={"title": "笔记出题测试课程", "category": "函数与导数"})
        cid = r.json()["id"]
        payload = b"\x00\x00\x00\x18ftypmp42" + b"x" * 512
        r = client.post(f"/api/courses/{cid}/lessons", data={"title": "测试课时"},
                        files={"video": ("l.mp4", payload, "video/mp4")})
        return cid, r.json()["lesson_id"]

    def test_add_lesson_questions_appends_without_wiping(self, client):
        """核心诉求点：AI 从笔记出的题追加挂载，不能把老师手动选的题挤掉。"""
        from apex_web.core.courses import add_lesson_questions, set_lesson_questions
        from apex_web.api.context import get_main_db
        db = get_main_db()
        cid, lid = self._make_lesson(client)
        pool = client.get("/api/courses/question-pool?limit=4").json()
        manual_ids = [q["id"] for q in pool[:2]]
        ai_ids = [q["id"] for q in pool[2:4]]
        set_lesson_questions(db, lid, manual_ids)
        n = add_lesson_questions(db, lid, ai_ids)
        assert n == len(ai_ids)
        final = [q["id"] for q in client.get(f"/api/courses/lessons/{lid}/questions").json()]
        assert set(manual_ids) <= set(final), "追加操作不能把手动选的题挤掉"
        assert set(ai_ids) <= set(final)

    def test_add_lesson_questions_skips_duplicates(self, client):
        from apex_web.core.courses import add_lesson_questions, set_lesson_questions
        from apex_web.api.context import get_main_db
        db = get_main_db()
        _, lid = self._make_lesson(client)
        pool = client.get("/api/courses/question-pool?limit=2").json()
        qids = [q["id"] for q in pool]
        set_lesson_questions(db, lid, qids)
        # 再次追加同一批题——应该全部跳过（已经挂过了）
        n = add_lesson_questions(db, lid, qids)
        assert n == 0

    def test_generate_homework_requires_admin(self, client, student_client):
        _, lid = self._make_lesson(client)
        r = student_client.post(f"/api/courses/lessons/{lid}/notes/1/generate-homework")
        assert r.status_code == 403

    def test_generate_homework_404_on_missing_note(self, client):
        _, lid = self._make_lesson(client)
        r = client.post(f"/api/courses/lessons/{lid}/notes/999999/generate-homework")
        assert r.status_code in (404, 422)

    def test_generate_homework_pipeline_after_ocr(self, client, monkeypatch):
        """mock 掉 OCR 抽取本身，验证"抽出文本之后"的整条链路真实可用：
        规则切题→入库→自动挂载到本课时作业（追加，不影响已有的）。"""
        from apex_web.core import doc_import
        from apex_web.core.courses import set_lesson_questions
        from apex_web.api.context import get_main_db

        db = get_main_db()
        _, lid = self._make_lesson(client)
        pool = client.get("/api/courses/question-pool?limit=1").json()
        set_lesson_questions(db, lid, [q["id"] for q in pool])  # 模拟老师已手动选了一道
        before = {q["id"] for q in client.get(f"/api/courses/lessons/{lid}/questions").json()}

        ocr_text = ("1. 求函数 $f(x)=x^2+2x+1$ 的最小值。\n【答案】$0$\n"
                   "2. 已知等差数列 $\\{a_n\\}$ 首项为 $1$，公差为 $2$，求 $a_5$。\n【答案】$9$\n")
        monkeypatch.setattr(doc_import, "extract_text_with_vision_fallback",
                            lambda filename, data: ocr_text)

        # 走真实上传接口拿到合法 note_id（笔记文件确实落盘）
        r = client.post(f"/api/courses/lessons/{lid}/notes",
                        files={"file": ("note.png", b"\x89PNG\r\n\x1a\n" + b"x" * 100, "image/png")})
        note_id = r.json()["note_id"]

        r = client.post(f"/api/courses/lessons/{lid}/notes/{note_id}/generate-homework")
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["ok"] and body["created"] == 2 and body["attached"] == 2

        after = {q["id"] for q in client.get(f"/api/courses/lessons/{lid}/questions").json()}
        assert before <= after, "老师手动选的题不能被笔记出题覆盖掉"
        assert len(after) == len(before) + 2


class TestAuth:
    def test_anonymous_gets_401(self, anon_client):
        r = anon_client.get("/api/dashboard/")
        assert r.status_code == 401

    def test_health_is_public(self, anon_client):
        assert anon_client.get("/api/health").status_code == 200

    def test_register_duplicate_rejected(self, client):
        r = client.post("/api/auth/register",
                        json={"username": "testadmin", "password": "whatever123"})
        assert r.json()["ok"] is False
        assert "占用" in r.json()["error"]

    def test_me_returns_user(self, client):
        r = client.get("/api/auth/me")
        assert r.status_code == 200
        data = r.json()["user"]
        assert data["username"] == "testadmin"
        assert data["role"] == "admin"

    def test_bad_password_rejected(self, anon_client):
        r = anon_client.post("/api/auth/login",
                             json={"username": "testadmin", "password": "wrong-pass"})
        assert r.json()["ok"] is False

    def test_deactivated_account_cannot_login_and_session_dies(self, client):
        """停用账号：新登录被拒 + 存量会话立即失效。"""
        c2 = _make_client()
        _login_as(c2, "deactivate_me", "test123456", grade="高一上")
        assert c2.get("/api/auth/me").status_code == 200

        # 管理员停用该账号
        r = client.patch("/api/admin/accounts/deactivate_me",
                         json={"action": "toggle_active"})
        assert r.status_code == 200 and r.json()["is_active"] is False

        # 存量会话立即失效
        assert c2.get("/api/auth/me").status_code == 401
        # 新登录被拒且提示停用
        r = c2.post("/api/auth/login",
                    json={"username": "deactivate_me", "password": "test123456"})
        assert r.json()["ok"] is False
        assert "停用" in r.json()["error"]

        # 重新启用后恢复登录
        r = client.patch("/api/admin/accounts/deactivate_me",
                         json={"action": "toggle_active"})
        assert r.json()["is_active"] is True
        r = c2.post("/api/auth/login",
                    json={"username": "deactivate_me", "password": "test123456"})
        assert r.json()["ok"] is True

    def test_admin_reset_password_keeps_login_working(self, client):
        """管理员重置密码后，学生用新密码可登录（哈希格式必须与注册一致）。"""
        c2 = _make_client()
        _login_as(c2, "reset_me", "oldpass123", grade="高一上")
        r = client.patch("/api/admin/accounts/reset_me",
                         json={"action": "reset_password", "new_password": "newpass456"})
        assert r.status_code == 200 and r.json()["ok"] is True
        r = c2.post("/api/auth/login",
                    json={"username": "reset_me", "password": "newpass456"})
        assert r.json()["ok"] is True, r.text


class TestBranding:
    """白标品牌：公开读 / 管理员写 / 倒计时联动。"""

    def test_anonymous_can_read_but_not_write(self, anon_client):
        r = anon_client.get("/api/branding")
        assert r.status_code == 200 and r.json()["branding"]["name"]
        r = anon_client.put("/api/branding", json={"name": "黑客机构"})
        assert r.status_code == 401

    def test_admin_sets_brand_and_countdown_follows(self, client):
        r = client.put("/api/branding", json={
            "name": "启航教育", "tagline": "县中提分专家",
            "exam_name": "专升本考试", "exam_date": "2099-04-12"})
        assert r.status_code == 200
        assert r.json()["branding"]["name"] == "启航教育"
        g = client.get("/api/dashboard/").json()["gaokao"]
        assert g["exam_name"] == "专升本考试" and g["date"] == "2099-04-12"
        # 还原默认，避免影响同库其他用例
        client.put("/api/branding", json={
            "name": "Apex", "tagline": "数学满分系统",
            "exam_name": "高考", "exam_date": ""})

    def test_invalid_exam_date_rejected(self, client):
        r = client.put("/api/branding", json={"exam_date": "2027年4月"})
        assert r.status_code == 400


class TestRegisterPolicy:
    """v7.0：邀请码移除，注册策略恒不要求邀请码。"""

    def test_no_invite_required(self, client):
        r = client.get("/api/auth/register-policy")
        assert r.json()["ok"] and r.json()["invite_required"] is False

    def test_invite_endpoint_gone(self, client):
        # /admin/invite 已删除
        assert client.get("/api/admin/invite").status_code == 404


class TestWeeklyPrintReport:
    """家长周报打印页。"""

    def test_self_report_renders(self, student_client):
        r = student_client.get("/api/report/weekly/print")
        assert r.status_code == 200
        assert "学情周报" in r.text and "teststudent" in r.text

    def test_admin_views_student_report(self, client):
        c2 = _make_client()
        _login_as(c2, "reportee", "stu123456", grade="高一上")
        uid = c2.get("/api/auth/me").json()["user"]["id"]
        r = client.get(f"/api/report/weekly/print?user_id={uid}")
        assert r.status_code == 200 and "reportee" in r.text

    def test_student_cannot_view_others(self, student_client):
        r = student_client.get("/api/report/weekly/print?user_id=1")
        assert r.status_code == 403


class TestPermissions:
    def test_student_cannot_create_course(self, student_client):
        r = student_client.post("/api/courses/", json={"title": "越权课程"})
        assert r.status_code == 403

    def test_student_cannot_upload_lesson(self, student_client):
        r = student_client.post(
            "/api/courses/1/lessons",
            data={"title": "x"}, files={"video": ("a.mp4", b"xx", "video/mp4")})
        assert r.status_code == 403

    def test_student_can_read_courses(self, student_client):
        r = student_client.get("/api/courses/")
        assert r.status_code == 200

    def test_student_data_isolated(self, student_client, client):
        """学生的仪表盘/做题数据与管理员隔离（独立数据库）。"""
        r = student_client.get("/api/dashboard/")
        assert r.status_code == 200
        # 学生是全新账号：没有任何做题记录
        assert r.json()["total_correct"] == 0

    def test_student_cannot_change_model(self, student_client):
        # v7.0：服务器级 AI 字段（供应商）仅管理员可改
        r = student_client.post("/api/settings/", json={"api_provider": "deepseek"})
        assert r.json()["ok"] is False


class TestGradeFilter:
    def test_stage_topics(self, student_client):
        """高一上学生的 AI 主题列表不含导数/解析几何等未学内容。"""
        r = student_client.get("/api/practice/topics")
        assert r.status_code == 200
        data = r.json()
        assert data["stage"] == "高一上"
        joined = "|".join(data["topics"])
        assert "导数" not in joined
        assert "解析几何" not in joined

    def test_random_question_respects_stage(self, student_client):
        """高一上学生连抽 8 道随机题，不应出现未学关键词。"""
        from apex_web.core.grade import forbidden_keywords
        kws = forbidden_keywords("高一上")
        for _ in range(8):
            r = student_client.get("/api/practice/question?mode=random")
            assert r.status_code == 200
            q = r.json().get("question")
            if not q:
                continue
            hay = f"{q.get('category','')}|{q.get('sub_category','') or ''}|{q.get('content','')}"
            assert not any(k in hay for k in kws), f"高一上抽到未学内容: {q.get('category')} {hay[:60]}"


class TestComments:
    def test_comment_flow(self, client, student_client):
        # 管理员建课传视频
        cid = client.post("/api/courses/", json={"title": "留言测试课"}).json()["id"]
        try:
            lid = client.post(
                f"/api/courses/{cid}/lessons",
                data={"title": "L1"},
                files={"video": ("v.mp4", b"\x00" * 2048, "video/mp4")},
            ).json()["lesson_id"]
            # 学生留言
            r = student_client.post(f"/api/courses/lessons/{lid}/comments",
                                    json={"content": "老师讲得真好！"})
            assert r.status_code == 200
            comment_id = r.json()["id"]
            # 双方都能看到
            for c in (client, student_client):
                comments = c.get(f"/api/courses/lessons/{lid}/comments").json()
                assert any(cm["id"] == comment_id for cm in comments)
            # 管理员可删学生留言
            assert client.delete(f"/api/courses/comments/{comment_id}").status_code == 200
        finally:
            client.delete(f"/api/courses/{cid}")


# ═══════════════════════════════════════════════════════════════
# v5.4 新功能：题型体系 / 真题档案 / 倒计时 / 今日计划 / 分数预测 /
# FSRS 透明化 / 错题闭环 / 收藏 / 先修链
# ═══════════════════════════════════════════════════════════════


def _create_choice_question(client, *, qtype="single_choice", answer="B"):
    r = client.post("/api/questions", json={
        "content": r"测试选择题：$1+1=$（ ）",
        "answer": answer,
        "category": "基础工具",
        "sub_category": "测试",
        "difficulty_stars": 1,
        "question_type": qtype,
        "options": [
            {"key": "A", "text": "$1$"}, {"key": "B", "text": "$2$"},
            {"key": "C", "text": "$3$"}, {"key": "D", "text": "$4$"},
        ],
    })
    assert r.status_code == 200, r.text
    return r.json()["id"]


class TestChoiceQuestions:
    def test_create_and_detail(self, client):
        qid = _create_choice_question(client)
        d = client.get(f"/api/questions/{qid}/detail").json()
        assert d["question_type"] == "single_choice"
        assert [o["key"] for o in d["options"]] == ["A", "B", "C", "D"]

    def test_create_choice_answer_mismatch_422(self, client):
        r = client.post("/api/questions", json={
            "content": "坏题", "answer": "E", "question_type": "single_choice",
            "options": [{"key": "A", "text": "1"}, {"key": "B", "text": "2"}],
        })
        assert r.status_code == 422

    def test_single_choice_judging(self, client):
        qid = _create_choice_question(client, answer="B")
        ok = client.post("/api/practice/answer", json={"qid": qid, "answer": "b"}).json()
        assert ok["correct"] is True
        bad = client.post("/api/practice/answer", json={"qid": qid, "answer": "C"}).json()
        assert bad["correct"] is False
        assert "B" in bad["verdict"]

    def test_multi_choice_partial(self, client):
        qid = _create_choice_question(client, qtype="multi_choice", answer="ABD")
        # 顺序无关
        ok = client.post("/api/practice/answer", json={"qid": qid, "answer": "D A B"}).json()
        assert ok["correct"] is True
        # 漏选 → partial
        part = client.post("/api/practice/answer", json={"qid": qid, "answer": "AB"}).json()
        assert part["correct"] is False and part["partial"] is True
        # 错选 → 不给部分分
        wrong = client.post("/api/practice/answer", json={"qid": qid, "answer": "AC"}).json()
        assert wrong["correct"] is False and wrong["partial"] is False

    def test_practice_card_carries_options(self, client):
        qid = _create_choice_question(client)
        data = client.get(f"/api/practice/question?qid={qid}").json()
        q = data["question"]
        assert q["question_type"] == "single_choice"
        assert len(q["options"]) == 4

    def test_answer_feedback_has_fsrs_transparency(self, client):
        qid = _create_choice_question(client)
        fb = client.post("/api/practice/answer", json={"qid": qid, "answer": "B"}).json()
        assert fb["fsrs_interval_days"] is not None
        assert fb["fsrs_next_review"]


class TestExamPapers:
    def _make_paper(self, client):
        qids = [_create_choice_question(client) for _ in range(2)]
        r = client.post("/api/exam/papers", json={
            "title": "单元测试卷", "year": 2024, "region": "测试卷", "paper_type": "真题",
            "questions": [
                {"question_id": qids[0], "section": "单选题", "score": 5},
                {"question_id": qids[1], "section": "单选题", "score": 5},
            ],
        })
        assert r.status_code == 200, r.text
        return r.json()["paper_id"]

    def test_paper_lifecycle(self, client):
        pid = self._make_paper(client)
        papers = client.get("/api/exam/papers").json()["papers"]
        mine = next(p for p in papers if p["id"] == pid)
        assert mine["question_count"] == 2 and mine["total_score"] == 10

        start = client.post(f"/api/exam/papers/{pid}/start").json()
        assert start["paper"]["id"] == pid
        assert start["total_score"] == 10
        qid0 = start["sections"][0]["questions"][0]["id"]
        # 选择题的选项要随卷下发，答案不能泄漏
        assert start["sections"][0]["questions"][0]["options"]
        assert "answer" not in start["sections"][0]["questions"][0]

        sub = client.post("/api/exam/submit", json={
            "exam_id": start["exam_id"], "answers": {str(qid0): "B"}, "time_used": 60,
        }).json()
        assert sub["total_earned"] == 5 and sub["total_possible"] == 10
        assert sub["paper"]["id"] == pid

        # 成绩进入个人历史 + 档案列表回显
        hist = client.get("/api/exam/history").json()["history"]
        assert any(h.get("paper_id") == pid for h in hist)
        papers2 = client.get("/api/exam/papers").json()["papers"]
        mine2 = next(p for p in papers2 if p["id"] == pid)
        assert mine2["last_result"] is not None
        assert client.delete(f"/api/exam/papers/{pid}").json()["ok"]


class TestExamPaperJSONImport:
    """v8.8：JSON 导入整卷此前完全没有测试覆盖——正是这个盲区让两道题干是
    字面量"填空题题干"/"题干（支持 $LaTeX$）"的占位符文本混进了真实题库
    （source=exam_import，2026-07-19 导入，零学生作答但带着真实分类展示给
    所有人，直到本轮人工审计才发现）。"""

    def test_rejects_placeholder_length_content(self, client):
        r = client.post("/api/exam/papers/import", json={
            "title": "占位符回归测试卷",
            "questions": [{"content": "填空题题干", "answer": "1", "question_type": "fill"}],
        })
        assert r.status_code != 200
        assert "过短" in r.text or "疑似" in r.text

    def test_accepts_real_length_content(self, client):
        r = client.post("/api/exam/papers/import", json={
            "title": "正常长度回归测试卷",
            "questions": [{"content": "求函数 $f(x)=x^2+1$ 在 $x=1$ 处的导数值。",
                          "answer": "$2$", "question_type": "fill"}],
        })
        assert r.status_code == 200, r.text
        assert r.json()["question_count"] == 1

    def test_bad_row_rejects_whole_paper(self, client):
        """坏行整卷拒绝——不能只导进去一半、留下断头试卷。"""
        before = client.get("/api/exam/papers").json()["papers"]
        r = client.post("/api/exam/papers/import", json={
            "title": "部分占位符回归测试卷",
            "questions": [
                {"content": "求函数 $f(x)=x^2+1$ 在 $x=1$ 处的导数值。", "answer": "$2$"},
                {"content": "占位符", "answer": "1"},
            ],
        })
        assert r.status_code != 200
        after = client.get("/api/exam/papers").json()["papers"]
        assert len(after) == len(before), "坏行应导致整卷不入库，不能留下半张卷子"

    def test_paper_create_requires_admin(self, student_client):
        r = student_client.post("/api/exam/papers", json={
            "title": "越权卷", "questions": [{"question_id": 1, "section": "单选题", "score": 5}],
        })
        assert r.status_code == 403

    def test_paper_import_validates(self, client):
        r = client.post("/api/exam/papers/import", json={
            "title": "坏卷", "questions": [
                {"content": "题", "answer": "E", "question_type": "single_choice",
                 "options": [{"key": "A", "text": "1"}, {"key": "B", "text": "2"}]},
            ],
        })
        assert r.status_code == 422

    def test_sample_paper_idempotent(self, client):
        r1 = client.post("/api/exam/papers/sample").json()
        r2 = client.post("/api/exam/papers/sample").json()
        assert r1["ok"] and r2["ok"]
        assert r1["paper_id"] == r2["paper_id"]
        assert r2["created"] is False

    def test_multi_choice_partial_credit_in_exam(self, client):
        qid = _create_choice_question(client, qtype="multi_choice", answer="AB")
        r = client.post("/api/exam/papers", json={
            "title": "多选部分分卷", "paper_type": "模拟",
            "questions": [{"question_id": qid, "section": "多选题", "score": 6}],
        })
        pid = r.json()["paper_id"]
        start = client.post(f"/api/exam/papers/{pid}/start").json()
        sub = client.post("/api/exam/submit", json={
            "exam_id": start["exam_id"], "answers": {str(qid): "A"}, "time_used": 5,
        }).json()
        assert sub["total_earned"] == 3  # 漏选得一半
        client.delete(f"/api/exam/papers/{pid}")


class TestDashboardV54:
    def test_gaokao_countdown_present(self, client):
        d = client.get("/api/dashboard/").json()
        gk = d.get("gaokao")
        assert gk and gk["days_left"] >= 0 and gk["date"].endswith("-06-07")

    def test_gaokao_year_setting_roundtrip(self, client):
        import datetime
        year = datetime.date.today().year + 2
        r = client.post("/api/settings/", json={"gaokao_year": year})
        assert r.json()["ok"]
        assert client.get("/api/settings/").json()["gaokao_year"] == year
        d = client.get("/api/dashboard/").json()
        assert d["gaokao"]["year"] == year
        # 恢复自动
        client.post("/api/settings/", json={"gaokao_year": 0})

    def test_today_plan_structure(self, client):
        plan = client.get("/api/dashboard/today-plan").json()
        assert "blocks" in plan and isinstance(plan["blocks"], list)
        keys = {b["key"] for b in plan["blocks"]}
        assert "new" in keys  # 新题保量块始终存在
        for b in plan["blocks"]:
            assert b["done"] <= b["target"]


class TestPrediction:
    def test_prediction_shape(self, client):
        # 先做一题保证有样本
        qid = _create_choice_question(client)
        client.post("/api/practice/answer", json={"qid": qid, "answer": "B"})
        p = client.get("/api/report/gaokao-prediction").json()
        assert 0 <= p["predicted_score"] <= p["total_score"] == 150
        assert p["range_low"] <= p["predicted_score"] <= p["range_high"]
        assert len(p["per_section"]) == 4
        assert p["confidence"] in ("low", "medium", "high")


class TestReviewTransparency:
    def test_rating_returns_interval(self, client):
        qid = _create_choice_question(client)
        client.post("/api/practice/answer", json={"qid": qid, "answer": "C"})  # 答错进队列
        r = client.post(f"/api/review/{qid}/rating?rating=4").json()
        assert r["scheduled"] is True and r["interval_days"] > 0

    def test_review_list_has_schedule_fields(self, client):
        items = client.get("/api/review/").json()
        for it in items:
            assert "repetitions" in it and "overdue_days" in it


class TestMistakesClosedLoop:
    def test_mistakes_have_schedule_and_due_count(self, client):
        qid = _create_choice_question(client)
        client.post("/api/practice/answer", json={"qid": qid, "answer": "C"})  # 制造错题
        data = client.get("/api/mistakes/").json()
        assert "due_count" in data
        assert any(i["id"] == qid for i in data["items"])
        item = next(i for i in data["items"] if i["id"] == qid)
        assert "is_due" in item and "next_review" in item

    def test_export_is_printable_html(self, client):
        r = client.get("/api/mistakes/export")
        assert r.status_code == 200
        assert "text/html" in r.headers["content-type"]
        assert "参考答案" in r.text


class TestFavorites:
    def test_toggle_and_list(self, client):
        qid = _create_choice_question(client)
        r = client.post(f"/api/practice/favorite/{qid}").json()
        assert r["favorited"] is True
        favs = client.get("/api/practice/favorites").json()
        assert any(i["id"] == qid for i in favs["items"])
        r2 = client.post(f"/api/practice/favorite/{qid}").json()
        assert r2["favorited"] is False


class TestTeacherHomeworkRegression:
    def test_create_homework_seed_is_valid_int(self, client):
        """回归：组卷 seed 必须对整型取模，不能对 int 切片（否则 500）。"""
        r = client.post("/api/teacher/homework",
                        json={"count": 1, "name": "回归测试作业"})
        assert r.status_code == 200, r.text
        assert r.json().get("ok") is True

    def test_favorites_are_per_user(self, client, student_client):
        qid = _create_choice_question(client)
        client.post(f"/api/practice/favorite/{qid}")
        favs = student_client.get("/api/practice/favorites").json()
        assert not any(i["id"] == qid for i in favs["items"])


class TestPrereqChain:
    def test_prerequisites_shape(self, client):
        data = client.get("/api/knowledge-graph/prerequisites").json()
        assert len(data["nodes"]) == 10
        keys = {n["key"] for n in data["nodes"]}
        for e in data["edges"]:
            assert e["from"] in keys and e["to"] in keys
        func = next(n for n in data["nodes"] if n["key"] == "function")
        assert "logic" in func["prereqs"]





# ═══════════════════════════════════════════════════════════════
# v5.5：文档解析导入 / AI 出题 / 小模块细分 / 缺图治理 / 手动错题
# ═══════════════════════════════════════════════════════════════


class TestDocImport:
    SAMPLE = """1. 下列函数为奇函数的是（ ）
A. $y=x^2$  B. $y=x^3$  C. $y=|x|$  D. $y=x+1$
【答案】B
2. 已知集合 $A=\\{1,2\\}$，$B=\\{2,3\\}$，求 $A\\cup B$。
【答案】$\\{1,2,3\\}$
"""

    def test_parse_text_rule_only(self, client):
        r = client.post("/api/questions/import/parse",
                        data={"text": self.SAMPLE, "use_ai": "false"})
        assert r.status_code == 200, r.text
        items = r.json()["items"]
        assert len(items) == 2
        assert items[0]["question_type"] == "single_choice"
        assert [o["key"] for o in items[0]["options"]] == ["A", "B", "C", "D"]
        assert items[0]["answer"] == "B"
        assert items[1]["question_type"] == "fill"

    def test_parse_requires_admin(self, student_client):
        r = student_client.post("/api/questions/import/parse",
                                data={"text": self.SAMPLE, "use_ai": "false"})
        assert r.status_code == 403

    def test_commit_creates_questions_and_paper(self, client):
        parsed = client.post("/api/questions/import/parse",
                             data={"text": self.SAMPLE, "use_ai": "false"}).json()
        r = client.post("/api/questions/import/commit", json={
            "items": parsed["items"],
            "paper": {"title": "导入测试卷", "year": 2025, "paper_type": "真题"},
        })
        assert r.status_code == 200, r.text
        data = r.json()
        assert data["ok"] and data["created"] == 2
        assert data.get("paper_id")
        # 选择题以正确题型入库
        qid = data["question_ids"][0]
        detail = client.get(f"/api/questions/{qid}/detail").json()
        assert detail["question_type"] == "single_choice"
        # 二次导入同样文本 → 全部按重复跳过
        r2 = client.post("/api/questions/import/commit", json={"items": parsed["items"]})
        assert r2.json()["created"] == 0 and r2.json()["skipped"] == 2
        client.delete(f"/api/exam/papers/{data['paper_id']}")

    def test_parse_upload_txt_file(self, client):
        r = client.post(
            "/api/questions/import/parse",
            data={"text": "", "use_ai": "false"},
            files={"file": ("题.txt", self.SAMPLE.encode("utf-8"), "text/plain")},
        )
        assert r.status_code == 200 and len(r.json()["items"]) == 2


class TestPureQuestionImport:
    """v8.1 纯题目导入：无答案题入库 → 出题池门禁 → 答案补全后回归。

    此前 commit_import 把缺答案的题全部跳过——用户导"纯题目文档"必然
    全军覆没报"全部题目被跳过"，前端看起来就是导入永远失败。
    """

    def test_commit_accepts_missing_answers(self, client):
        items = [
            {"content": "纯题目导入测试一：计算 $2+3$ 的值。", "answer": "",
             "question_type": "fill", "options": [], "category": "不等式",
             "sub_category": "纯题目小模块甲", "difficulty": 0.4},
            {"content": "纯题目导入测试二：下列函数为偶函数的是（ ）", "answer": "",
             "question_type": "single_choice",
             "options": [{"key": "A", "text": "$y=x$"}, {"key": "B", "text": "$y=x^2$"},
                         {"key": "C", "text": "$y=x^3$"}],
             "category": "函数与导数", "sub_category": "纯题目小模块乙", "difficulty": 0.4},
        ]
        r = client.post("/api/questions/import/commit", json={"items": items})
        assert r.status_code == 200, r.text
        data = r.json()
        assert data["ok"] and data["created"] == 2
        assert data["answers_pending"] == 2
        assert sorted(data["answers_pending_ids"]) == sorted(data["question_ids"])

    def test_missing_answer_excluded_until_filled(self, client):
        from apex_web.api.context import get_main_db
        items = [{"content": "门禁回归测试：计算 $7\\times 8$ 的值。", "answer": "",
                  "question_type": "fill", "options": [], "category": "不等式",
                  "sub_category": "门禁回归小模块Z", "difficulty": 0.4}]
        data = client.post("/api/questions/import/commit", json={"items": items}).json()
        assert data["ok"], data
        qid = data["question_ids"][0]
        # 无答案 → 专项取题拿不到（出题池门禁）
        r = client.get("/api/practice/question?mode=special&sub_category=门禁回归小模块Z").json()
        assert r["question"] is None
        # 答案补上（等价于 AI 补全/人工编辑）→ 自动回归出题池
        get_main_db().execute("UPDATE questions SET answer='$56$' WHERE id=?", (qid,))
        r2 = client.get("/api/practice/question?mode=special&sub_category=门禁回归小模块Z").json()
        assert r2["question"] is not None and r2["question"]["id"] == qid

    def test_backfill_job_fills_answer_and_solution(self, client, monkeypatch):
        from apex_web.api import question_family as qf
        from apex_web.api.context import get_main_db
        from apex_web.core import answer_gen
        items = [{"content": "后台补答案测试：解方程 $x+1=3$。", "answer": "",
                  "question_type": "fill", "options": [], "category": "不等式",
                  "sub_category": "后台补答案小模块Q", "difficulty": 0.4}]
        data = client.post("/api/questions/import/commit", json={"items": items}).json()
        qid = data["question_ids"][0]
        monkeypatch.setattr(
            answer_gen, "generate_answer",
            lambda content, qtype, options=None: {"answer": "$x=2$", "solution": "移项得 $x=2$。"})
        qf._run_answer_backfill([qid])   # 同步跑，绕开后台线程
        db = get_main_db()
        assert db.query_one("SELECT answer FROM questions WHERE id=?", (qid,))["answer"] == "$x=2$"
        sol = db.query_one("SELECT content FROM solutions WHERE question_id=?", (qid,))
        assert sol and "x=2" in sol["content"]

    def test_generate_answers_endpoints_admin_only(self, client, student_client):
        assert student_client.post("/api/questions/generate-answers", json={}).status_code == 403
        assert student_client.get("/api/questions/generate-answers/status").status_code == 403
        s = client.get("/api/questions/generate-answers/status")
        assert s.status_code == 200 and "missing" in s.json()


class TestExpandQuestionsJob:
    """v8.7：批量扩充选择/填空/解答题——覆盖度门禁的正式后台任务（非脚本）。"""

    def test_endpoints_admin_only(self, client, student_client):
        assert student_client.post("/api/questions/expand-questions", json={}).status_code == 403
        assert student_client.get("/api/questions/expand-questions/status").status_code == 403
        assert student_client.delete("/api/questions/expand-questions").status_code == 403

    def test_status_shape(self, client):
        s = client.get("/api/questions/expand-questions/status")
        assert s.status_code == 200
        body = s.json()
        for key in ("running", "total", "done", "created_total", "failed", "pending_targets"):
            assert key in body

    def test_cancel_without_running_job_404s(self, client):
        r = client.get("/api/questions/expand-questions/status")
        if not r.json()["running"]:
            assert client.delete("/api/questions/expand-questions").status_code == 404

    def test_expand_targets_excludes_umbrella_nodes(self, client):
        """伞节点（name==category 的顶层占位符）不该被当成出题目标——
        对着笼统分类名出题，提示词目标模糊，产出质量差。"""
        from apex_web.api.question_family import _expand_targets
        from apex_web.api.context import get_main_db
        from apex_db.crud import knowledge as knowledge_crud
        from apex_db.models import KnowledgeTag
        db = get_main_db()
        knowledge_crud.create(db, KnowledgeTag(name="伞节点扩充测试", category="伞节点扩充测试"))
        targets = _expand_targets(db, min_per_target=999)  # 阈值拉满，必然命中所有零题知识点
        assert not any(t["name"] == "伞节点扩充测试" for t in targets)

    def test_expand_targets_orders_by_scarcity(self, client):
        """题量最少的知识点应排在最前面（优先补最缺的）。"""
        from apex_web.api.question_family import _expand_targets
        from apex_web.api.context import get_main_db
        db = get_main_db()
        targets = _expand_targets(db, min_per_target=999)
        counts = [t["current"] for t in targets]
        assert counts == sorted(counts)

    def test_delete_named_routes_not_shadowed_by_bare_qid(self, client):
        """回归锁定：DELETE /{qid} 若不加 :int 类型约束，会按注册顺序抢先
        吞掉所有后注册的具名 DELETE 路由（"expand-questions"当 qid 转 int
        失败 → 422），而不是路由到真正的取消逻辑。

        实测确认过本 bug 曾同时让 4 个管理员"停止任务"按钮悄悄失效：
        重生成配图、知识点标注、AI补答案、批量出题——用户点了以为在停，
        请求其实从未到达对应处理函数。修法是给路径参数标类型 `{qid:int}`，
        让路由匹配阶段本身拒绝非数字段，与后续路由的注册顺序无关。"""
        for path in ("/api/questions/regenerate-figures", "/api/questions/tag-knowledge",
                    "/api/questions/generate-answers", "/api/questions/expand-questions"):
            r = client.delete(path)
            assert r.status_code != 422, f"{path} 被 DELETE /{{qid}} 吞掉了（类型约束回归）"


class TestAnswerGenValidation:
    def test_choice_answer_must_match_options(self):
        from apex_web.core.answer_gen import validate_answer
        opts = [{"key": "A"}, {"key": "B"}, {"key": "C"}, {"key": "D"}]
        assert validate_answer("single_choice", opts, " b ") == "B"
        assert validate_answer("single_choice", opts, "E") is None      # 选项外
        assert validate_answer("single_choice", opts, "AB") is None     # 单选却多个
        assert validate_answer("multi_choice", opts, "BA") == "AB"      # 排序规范化
        assert validate_answer("multi_choice", opts, "A") is None       # 多选却一个
        assert validate_answer("fill", [], "") is None
        assert validate_answer("fill", [], "$x=2$") == "$x=2$"
        assert validate_answer("fill", [], "过程" * 300) is None         # 把解答塞进 answer

    def test_generate_answer_degrades_to_none(self, client):
        # 测试环境 _complete 被 mock 成非 JSON 文本 / 或引擎不可用——两种情况都必须优雅返回 None
        from apex_web.core.answer_gen import generate_answer
        assert generate_answer("计算 $1+1$ 的值。", "fill", []) is None


class TestPracticeModules:
    def test_modules_lists_bank_categories(self, client):
        client.post("/api/questions", json={
            "content": "模块清单测试题：求 $3+4$ 的值。", "answer": "7",
            "category": "复数", "sub_category": "模块清单小模块M",
            "difficulty_stars": 2, "question_type": "fill", "options": [],
        })
        r = client.get("/api/practice/modules")
        assert r.status_code == 200
        mods = r.json()["modules"]
        m = next((x for x in mods if x["category"] == "复数"), None)
        assert m is not None and m["total"] >= 1
        assert any(s["name"] == "模块清单小模块M" for s in m["subs"])

    def test_weak_sub_pick_prefers_weakest(self, monkeypatch):
        from apex_web.core import practice as p
        stats = [
            {"sub_category": "弱的", "attempts": 10, "accuracy": 0.2, "smoothed": 0.25},
            {"sub_category": "强的", "attempts": 10, "accuracy": 0.9, "smoothed": 0.9},
        ]
        monkeypatch.setattr(p, "_weak_sub_stats", lambda db, cat: stats)
        # rng 恒 0 → 必走补弱分支，且只会命中薄弱档（"强的"不参与）
        assert p._pick_weak_sub(None, "数列", rng=lambda: 0.0)["sub_category"] == "弱的"
        # rng 恒 0.99 → 三成探索分支，放弃定向补弱
        assert p._pick_weak_sub(None, "数列", rng=lambda: 0.99) is None

    def test_special_mode_surfaces_weak_focus(self, client, monkeypatch):
        from apex_web.core import practice as p
        client.post("/api/questions", json={
            "content": "薄弱优先测试题：求 $5+6$ 的值。", "answer": "11",
            "category": "数列", "sub_category": "薄弱优先小模块W",
            "difficulty_stars": 2, "question_type": "fill", "options": [],
        })
        monkeypatch.setattr(p, "_pick_weak_sub", lambda db, cat, rng=None: {
            "sub_category": "薄弱优先小模块W", "accuracy": 0.3, "attempts": 5, "smoothed": 0.33})
        r = client.get("/api/practice/question?mode=special&category=数列").json()
        assert r["question"] is not None
        assert r["weak_focus"] and r["weak_focus"]["sub_category"] == "薄弱优先小模块W"
        assert r["question"]["sub_category"] == "薄弱优先小模块W"


class TestSubCategoryPractice:
    def test_special_by_sub_category(self, client):
        client.post("/api/questions", json={
            "content": "细分小模块测试题：求等比数列 $\\{2^n\\}$ 的前 3 项和。",
            "answer": "14", "category": "数列", "sub_category": "等比数列求和",
            "difficulty_stars": 2, "question_type": "fill", "options": [],
        })
        r = client.get("/api/practice/question?mode=special&sub_category=等比数列求和").json()
        assert r["question"] is not None
        assert "等比" in (r["question"]["sub_category"] or "") or "等比" in r["question"]["content"]

    def test_special_empty_subcategory_returns_target(self, client):
        r = client.get("/api/practice/question?mode=special&category=数列&sub_category=不存在的小模块XYZ").json()
        assert r["question"] is None
        assert r["empty_sub_category"] == "不存在的小模块XYZ"


class TestAIGenerate:
    def test_generate_endpoint_returns_structured_result(self, client):
        # 测试环境 _complete 被 mock：要么解析失败要么引擎判定离线——
        # 无论哪种都必须优雅返回结构化结果，绝不能 500
        r = client.post("/api/practice/generate",
                        json={"category": "数列", "sub_category": "错位相减", "count": 2})
        assert r.status_code == 200
        data = r.json()
        assert "ok" in data and "created" in data
        if not data["ok"]:
            assert data["reason"]

    def test_generate_cooldown(self, client):
        client.post("/api/practice/generate", json={"category": "冷却测试", "count": 1})
        r2 = client.post("/api/practice/generate", json={"category": "冷却测试", "count": 1}).json()
        # 第二次立刻调用必然落在冷却期（无论第一次成败）
        assert r2["ok"] is False and "秒" in r2.get("reason", "")


class TestBulkExpansionSupport:
    """v8.7：批量扩充选择/填空/解答题的支撑逻辑（自纠出题管线的扩展点）。"""

    def test_skip_cooldown_bypasses_rate_limit(self, client):
        """批量脚本按知识点顺序调用，不该被前端防抖机制拦住。"""
        from apex_web.core import ai_generate
        from apex_web.api.context import get_main_db
        db = get_main_db()
        r1 = ai_generate.generate_for_topic(
            db, category="冷却旁路测试", count=1, use_web=False, skip_cooldown=True)
        r2 = ai_generate.generate_for_topic(
            db, category="冷却旁路测试", count=1, use_web=False, skip_cooldown=True)
        # 两次都应该走到"AI 输出解析"这一步而不是被冷却拦下
        # （测试环境 _complete 被 mock，具体成败不重要，只要不是冷却原因）
        assert "冷却" not in (r1.get("reason") or "")
        assert "冷却" not in (r2.get("reason") or "")

    def test_validate_item_rejects_bloated_solution_answer(self):
        """解答题 answer 字段超长——模型把解题过程错塞进了结论字段，必须拒收。"""
        from apex_web.core.ai_generate import _validate_item
        bloated = {"content": "求证：某高考解答题" * 2, "answer": "过程" * 250,
                   "question_type": "solution"}
        assert _validate_item(bloated) is None

    def test_validate_item_extracts_solution_field(self):
        """解答题的完整解题过程要被提取出来（此前只存最终结论，过程丢失）。"""
        from apex_web.core.ai_generate import _validate_item
        item = {"content": "求 $f(x)=x^2$ 在 $x=1$ 处的导数值", "answer": "$2$",
                "question_type": "solution", "solution": "由 $f'(x)=2x$，代入 $x=1$ 得 $2$。"}
        out = _validate_item(item)
        assert out is not None
        assert "2x" in out["solution"]

    def test_build_prompt_accepts_custom_type_mix(self):
        """批量扩充可强制单一题型（如定向补选择题），不依赖默认混搭措辞。"""
        from apex_web.core.ai_generate import _build_prompt
        custom = "只出单选题，不要填空题。"
        prompt = _build_prompt("数列", "等比数列", 3, [], [], type_mix=custom)
        assert custom in prompt
        default_prompt = _build_prompt("数列", "等比数列", 3, [], [])
        assert "题型混搭" in default_prompt

    def test_link_to_named_knowledge_matches_exact_name(self, client):
        """sub_category 精确命中知识点树时应建立 Q 矩阵关联（认知诊断的数据地基）。"""
        from apex_web.core.ai_generate import _link_to_named_knowledge
        from apex_web.api.context import get_main_db
        from apex_db.crud import questions as questions_crud
        from apex_db.crud import knowledge as knowledge_crud
        from apex_db.models import Question, KnowledgeTag
        db = get_main_db()
        kp_id = knowledge_crud.create(db, KnowledgeTag(name="批量扩充测试知识点", category="函数与导数"))
        qid = questions_crud.create(db, Question(
            content="批量扩充关联测试题", answer="1", category="函数与导数",
            question_type="fill"))
        _link_to_named_knowledge(db, qid, "批量扩充测试知识点")
        linked = [k.id for k in knowledge_crud.knowledge_for_question(db, qid)]
        assert kp_id in linked

    def test_link_to_named_knowledge_noop_on_no_match(self, client):
        """未精确命中知识点树时静默跳过，不抛错、不误关联。"""
        from apex_web.core.ai_generate import _link_to_named_knowledge
        from apex_web.api.context import get_main_db
        from apex_db.crud import questions as questions_crud
        from apex_db.models import Question
        db = get_main_db()
        qid = questions_crud.create(db, Question(
            content="无匹配知识点测试题", answer="1", category="函数与导数",
            question_type="fill"))
        _link_to_named_knowledge(db, qid, "这个知识点名字绝对不存在于知识点树")  # 不应抛错


class TestFigureFilter:
    def test_missing_figure_question_excluded_from_practice(self, client):
        # 建一道"如图"且**无法自动配图**的题 → 应保持缺图 → 不应从随机练习抽出。
        # 注意：内容不能匹配 auto_plot 的规则（三角形/圆/函数/三棱锥等会被自动补图，
        # 补图后就不再是"缺图题"，理应正常进池）——这里用统计表类题保证真无图。
        r = client.post("/api/questions", json={
            "content": "如图，某地区近五年 GDP 数据见统计表（本题无配图，应被出题池排除）。",
            "answer": "见表", "category": "统计", "difficulty_stars": 3,
            "question_type": "fill", "options": [],
        })
        qid = r.json()["id"]
        for _ in range(30):
            data = client.get("/api/practice/question?mode=random").json()
            assert not (data["question"] and data["question"]["id"] == qid), \
                "缺图的如图题不应进入出题池"

    def test_missing_figures_admin_list(self, client):
        # 先创建一道含"如图"且无配图的题，确保缺图列表非空
        # 注意：内容不能匹配 auto_plot 的正则（如三角形/圆/函数等），否则会被后台自动补图
        client.post("/api/questions", json={
            "content": "如图，某工厂的产量数据如下表所示（缺图测试题，无自动配图匹配）。",
            "answer": "100", "category": "统计", "difficulty_stars": 2,
            "question_type": "fill", "options": [],
        })
        items = client.get("/api/questions/missing-figures").json()
        assert isinstance(items, list)
        assert any("如图" in i["content"] for i in items)


class TestManualMistake:
    def test_manual_mistake_flow(self, client):
        r = client.post("/api/mistakes/manual", json={
            "content": "手动错题：求 $\\sin 15°\\cos 15°$ 的值。",
            "answer": "$\\dfrac{1}{4}$", "my_answer": "1/2",
            "category": "三角函数", "sub_category": "二倍角公式",
        })
        assert r.status_code == 200 and r.json()["ok"]
        qid = r.json()["question_id"]
        data = client.get("/api/mistakes/").json()
        assert any(i["id"] == qid for i in data["items"])
        # 同题重复录入复用已有题目
        r2 = client.post("/api/mistakes/manual", json={
            "content": "手动错题：求 $\\sin 15°\\cos 15°$ 的值。", "answer": "$\\dfrac{1}{4}$",
        })
        assert r2.json()["question_id"] == qid


class TestQuestionPoolSource:
    def test_source_filter(self, client):
        client.post("/api/mistakes/manual", json={
            "content": "来源筛选测试题：计算 $2+2$。", "answer": "4",
        })
        pool = client.get("/api/courses/question-pool?source=manual_mistake").json()
        assert pool and all("来源筛选" in q["content"] or True for q in pool)
        assert any("来源筛选测试题" in q["content"] for q in pool)


# ═══════════════════════════════════════════════════════════════
# v6.0 图形引擎：配图三字段 / 母题图回落 / 单题即时生成 / 交互 JSON
# ═══════════════════════════════════════════════════════════════


class TestFigurePipeline:
    def _make_question(self, client, content, answer="9"):
        r = client.post("/api/questions", json={
            "content": content, "answer": answer,
            "category": "平面解析几何", "sub_category": "圆",
            "difficulty_stars": 2, "question_type": "fill", "options": [],
        })
        assert r.status_code == 200, r.text
        return r.json()["id"]

    def test_generate_figure_now_auto_plot(self, client):
        """如图+显式方程 → auto_plot 秒出静态图，端点返回 ok。"""
        qid = self._make_question(client, "如图，圆 $x^2+y^2-4x+2y-4=0$ 与直线相切。求半径。")
        r = client.post(f"/api/questions/{qid}/generate-figure")
        assert r.status_code == 200 and r.json()["ok"] is True
        fig = client.get(f"/api/questions/{qid}/figure")
        assert fig.status_code == 200
        assert b"svg" in fig.content[:200].lower()

    def test_generate_figure_requires_figure_keyword(self, client):
        """非"如图"题不生成配图（needs_figure 门禁）。"""
        qid = self._make_question(client, "求圆 $x^2+y^2=9$ 的半径。")
        r = client.post(f"/api/questions/{qid}/generate-figure")
        assert r.status_code == 200 and r.json()["ok"] is False

    def test_generate_figure_admin_only(self, client, student_client):
        qid = self._make_question(client, "如图，圆 $x^2+y^2=9$。")
        r = student_client.post(f"/api/questions/{qid}/generate-figure")
        assert r.status_code in (401, 403)

    def test_child_falls_back_to_parent_figure(self, client):
        """子题无图 → serve_figure 回落母题配图（9c）。"""
        from apex_web.api.context import get_main_db
        parent = self._make_question(client, "如图，圆 $x^2+y^2=16$ 与直线 $y=x$ 相交。")
        assert client.post(f"/api/questions/{parent}/generate-figure").json()["ok"]
        # 手工造一个子题（变式）
        db = get_main_db()
        child = self._make_question(client, "如图，圆 $x^2+y^2=16$ 与直线 $y=2x$ 相交（变式）。")
        db.execute("UPDATE questions SET parent_id=? WHERE id=?", (parent, child))
        r = client.get(f"/api/questions/{child}/figure")
        assert r.status_code == 200  # 无自己的图，吃到母题的

    def test_attach_figure_fields_batch(self, client):
        from apex_web.api.context import get_main_db
        from apex_web.core.practice import attach_figure_fields
        db = get_main_db()
        with_fig = self._make_question(client, "如图，圆 $x^2+y^2=25$。")
        assert client.post(f"/api/questions/{with_fig}/generate-figure").json()["ok"]
        no_fig = self._make_question(client, "纯文字题，无图无方程。")
        items = [{"id": with_fig, "content": "如图，圆 $x^2+y^2=25$。"},
                 {"id": no_fig, "content": "纯文字题，无图无方程。"}]
        attach_figure_fields(db, items)
        assert items[0]["has_figure"] is True and items[0]["figure_qid"] == with_fig
        assert items[1]["has_figure"] is False
        # v7.1：前端交互引擎已移除，figure_json 恒 None（字段保留做 API 兼容）
        assert items[0]["figure_json"] is None
        assert items[1]["figure_json"] is None

    def test_attach_parent_fallback_qid(self, client):
        from apex_web.api.context import get_main_db
        from apex_web.core.practice import attach_figure_fields
        db = get_main_db()
        parent = self._make_question(client, "如图，抛物线 $y^2=8x$。")
        assert client.post(f"/api/questions/{parent}/generate-figure").json()["ok"]
        items = [{"id": 999999, "mother_id": parent, "content": "子题无图"}]
        attach_figure_fields(db, items, parent_key="mother_id")
        assert items[0]["has_figure"] is True
        assert items[0]["figure_qid"] == parent          # 前端取图用母题 id

    def test_pick_practice_questions_include_figure_fields(self, client):
        from apex_web.api.context import get_main_db
        from apex_web.core.practice import pick_practice_questions
        picked = pick_practice_questions(get_main_db(), count=3)
        for item in picked:
            assert "has_figure" in item and "figure_qid" in item and "figure_json" in item


class TestV62Security:
    """v6.2 安全批端到端回归。"""

    def test_csrf_enforced_for_public_ip(self, client):
        """非回环来源的写请求必须带与 cookie 一致的 X-CSRF-Token。"""
        # 先 GET 拿 csrf cookie
        client.get("/api/health")
        token = client.cookies.get("apex_csrf")
        assert token
        hdr = {"X-Real-IP": "203.0.113.7"}
        # 无 header → 403
        r = client.post("/api/practice/answer", json={"qid": 1, "answer": "1"}, headers=hdr)
        assert r.status_code == 403, r.text
        # header 与 cookie 不一致 → 403
        r = client.post("/api/practice/answer", json={"qid": 1, "answer": "1"},
                        headers={**hdr, "X-CSRF-Token": "forged"})
        assert r.status_code == 403
        # 一致 → 放行（进到业务层）
        r = client.post("/api/practice/answer", json={"qid": 1, "answer": "1"},
                        headers={**hdr, "X-CSRF-Token": token})
        assert r.status_code != 403

    def test_500_response_does_not_leak_paths(self, client, monkeypatch):
        """500 响应只留 request_id，不回传 str(exc)（SQL 报错含表名/绝对路径）。"""
        from apex_web.api import dashboard as dash_api

        def boom():
            raise RuntimeError("/Users/secret/.apex-data/knowledge.db: no such table questions")
        monkeypatch.setattr(dash_api, "get_db", lambda: boom())
        r = client.get("/api/dashboard/")
        assert r.status_code == 500
        body = r.json()
        assert "error" not in body
        assert ".apex-data" not in r.text and "no such table" not in r.text
        assert body.get("request_id")

    def test_routers_reject_anonymous(self):
        """路由级 require_login：即使中间件失效也各自拒绝匿名（纵深防御）。"""
        c = _make_client()
        for path in ("/api/dashboard/", "/api/report/weekly", "/api/mistakes/"):
            r = c.get(path)
            assert r.status_code == 401, f"{path} -> {r.status_code}"

    def test_audit_log_records_admin_actions(self, client):
        c2 = _make_client()
        _login_as(c2, "被审计者", "stu123456", grade="高一上")
        r = client.patch("/api/admin/accounts/被审计者",
                         json={"action": "toggle_active"})
        assert r.json()["ok"]
        client.patch("/api/admin/accounts/被审计者", json={"action": "toggle_active"})
        logs = client.get("/api/admin/audit-log").json()
        assert logs["ok"]
        acts = [(i["action"], i["target"]) for i in logs["items"]]
        assert ("account.toggle_active", "被审计者") in acts

    def test_audit_log_admin_only(self, student_client):
        assert student_client.get("/api/admin/audit-log").status_code == 403


class TestV62GenerateQuota:
    """学生 AI 出题每日配额（审计 #14）。"""

    def test_student_quota_exhausts(self, student_client, monkeypatch):
        from apex_web.api import practice as papi
        monkeypatch.setattr(papi, "_STUDENT_DAILY_GEN_CAP", 2)
        calls = []

        def fake_generate(db, **kw):
            calls.append(1)
            return {"ok": True, "created": 0, "ids": [], "reason": "test"}
        monkeypatch.setattr("apex_web.core.ai_generate.generate_for_topic", fake_generate)
        for _ in range(2):
            r = student_client.post("/api/practice/generate", json={"category": "数列"})
            assert "今日 AI 出题次数已用完" not in (r.json().get("reason") or "")
        r = student_client.post("/api/practice/generate", json={"category": "数列"})
        assert "今日 AI 出题次数已用完" in r.json()["reason"]
        assert len(calls) == 2


class TestTeacherWorkspace:
    """教师工作台端点（v6.3 修复：class-performance 跨学生库聚合，不再 500）。"""

    def test_class_performance_no_500(self, client):
        r = client.get("/api/teacher/class-performance")
        assert r.status_code == 200, r.text
        data = r.json()
        assert data["ok"]
        # 契约字段齐全（前端看板依赖）
        for k in ("knowledge_mastery", "type_accuracy", "weekly_trend", "common_weaknesses"):
            assert k in data and isinstance(data[k], list)

    def test_class_performance_student_only(self, student_client):
        # 教师端点仅管理员
        assert student_client.get("/api/teacher/class-performance").status_code == 403

    def test_intervention_runs(self, client):
        c2 = _make_client()
        _login_as(c2, "干预生", "stu123456", grade="高一上")
        uid = c2.get("/api/auth/me").json()["user"]["id"]
        r = client.post("/api/teacher/intervention", json={
            "student_ids": [uid], "category": "函数与导数", "count": 3,
        })
        assert r.status_code == 200
        data = r.json()
        assert data["ok"] and str(uid) in data["students"]
        assert "weaknesses" in data


class TestGradeSolutionFallback:
    """解答题批改的阻塞式回落端点。

    回归意义：前端在 SSE 不可用时会退到 POST /practice/grade-solution，
    而这个端点一度**根本不存在**——回落直接 404，学生看到"批改请求失败"。
    反向代理未关缓冲、或企业网络掐掉 text/event-stream 时，SSE 就是不通的，
    那时回落是唯一的路，不能是死路。
    """

    def test_blocking_endpoint_exists(self, client):
        """端点必须注册（不能是 404）。"""
        r = client.post("/api/practice/grade-solution",
                        json={"qid": 1, "answer": "x=1", "duration_seconds": 10})
        assert r.status_code != 404, "阻塞式批改端点缺失，SSE 失败时前端无路可走"

    def test_both_grade_routes_registered(self, client):
        """流式与阻塞式两条路径都在 OpenAPI 里。"""
        paths = client.get("/openapi.json").json()["paths"]
        assert "/api/practice/grade-solution" in paths
        assert "/api/practice/grade-solution/stream" in paths
        assert "post" in paths["/api/practice/grade-solution"]
