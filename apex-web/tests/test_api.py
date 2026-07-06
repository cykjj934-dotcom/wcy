"""apex-web 测试：API 路由健康检查与端点发现。"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client():
    """带初始化的 TestClient。"""
    from apex_web.api.server import app
    from apex_main import ApexApp
    from apex_web.api.context import set_app

    apex = ApexApp()
    apex.initialize()
    set_app(apex)
    return TestClient(app, raise_server_exceptions=False)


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
        assert "has_deepseek_key" in data
        assert "workhorse_model" in data

    def test_settings_update(self, client):
        r = client.post("/api/settings/", json={
            "daily_xp_goal": 200,
            "theme": "light",
        })
        assert r.status_code == 200
        data = r.json()
        assert data["ok"] is True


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

    def test_root_cause(self, client):
        r = client.get("/api/mistakes/root-cause/1")
        assert r.status_code == 200
        data = r.json()
        assert isinstance(data, list)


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


class TestContentAPI:
    def test_list_formulas(self, client):
        r = client.get("/api/formulas/")
        assert r.status_code == 200
        data = r.json()
        assert "formulas" in data or "categories" in data

    def test_search_formulas(self, client):
        r = client.get("/api/formulas/search?q=二次")
        assert r.status_code == 200

    def test_get_formula(self, client):
        r = client.get("/api/formulas/quadratic")
        assert r.status_code == 200

    def test_list_knowledge(self, client):
        r = client.get("/api/knowledge/")
        assert r.status_code == 200

    def test_search_knowledge(self, client):
        r = client.get("/api/knowledge/search?q=函数")
        assert r.status_code == 200


class TestToolsAPI:
    def test_list_math_tools(self, client):
        r = client.get("/api/math-tools/")
        assert r.status_code == 200
        data = r.json()
        assert "tools" in data or "available" in data

    def test_run_math_tool(self, client):
        r = client.post("/api/math-tools/solve", json={
            "equation": "x^2 - 4 = 0",
        })
        assert r.status_code == 200

    def test_unknown_math_tool(self, client):
        r = client.post("/api/math-tools/unknown_tool", json={})
        assert r.status_code == 200
        data = r.json()
        assert data.get("success") is False

    def test_list_graph_tools(self, client):
        r = client.get("/api/graph-tools/")
        assert r.status_code == 200

    def test_plot_2d(self, client):
        r = client.post("/api/graph-tools/2d-single", json={
            "expr": "x^2",
        })
        assert r.status_code == 200


class TestGraphicsAPI:
    def test_presets(self, client):
        r = client.get("/api/graphics/presets")
        assert r.status_code == 200

    def test_plot_2d_graph(self, client):
        r = client.post("/api/graphics/plot-2d", json={
            "expression": "sin(x)",
            "x_min": -10,
            "x_max": 10,
        })
        assert r.status_code == 200

    def test_plot_3d_graph(self, client):
        r = client.post("/api/graphics/plot-3d", json={
            "expression": "x^2 + y^2",
        })
        assert r.status_code == 200


class TestReportAPI:
    def test_list_charts(self, client):
        r = client.get("/api/report/charts")
        assert r.status_code == 200

    def test_generate_streak_chart(self, client):
        r = client.get("/api/report/chart/streak")
        assert r.status_code == 200


class TestStepsGraphAPI:
    def test_step_by_step(self, client):
        r = client.get("/api/step-by-step/1")
        assert r.status_code == 200

    def test_knowledge_graph(self, client):
        r = client.get("/api/knowledge-graph/")
        assert r.status_code == 200
        data = r.json()
        assert "nodes" in data
        assert "links" in data
        assert "stats" in data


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
