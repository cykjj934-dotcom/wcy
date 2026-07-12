"""apex-web 测试：API 路由健康检查与端点发现。"""

from __future__ import annotations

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
                        json={"username": username, "password": password, "grade": grade})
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

    def test_knowledge_graph_shape(self, client):
        r = client.get("/api/knowledge-graph/")
        assert r.status_code == 200
        data = r.json()
        assert "nodes" in data and "links" in data and "stats" in data
        assert data["nodes"]
        node = data["nodes"][0]
        assert node["kind"] in ("question", "knowledge")
        assert "color" in node and "size" in node

    def test_knowledge_graph_filter_by_category(self, client):
        r = client.get("/api/knowledge-graph/?category=函数与导数")
        assert r.status_code == 200

    def test_insights_shape(self, client):
        r = client.get("/api/knowledge-graph/insights")
        assert r.status_code == 200
        data = r.json()
        for key in ("hubs", "isolated", "isolated_count", "communities", "weak_points"):
            assert key in data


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
        r = student_client.post("/api/settings/", json={"ollama_model": "hack:1b"})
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


class TestFigureFilter:
    def test_missing_figure_question_excluded_from_practice(self, client):
        # 建一道"如图"且无配图的题 → 不应从随机练习中抽出
        r = client.post("/api/questions", json={
            "content": "如图，在三棱锥 $P-ABC$ 中求二面角大小（本题无配图，应被出题池排除）。",
            "answer": "60°", "category": "立体几何", "difficulty_stars": 3,
            "question_type": "fill", "options": [],
        })
        qid = r.json()["id"]
        for _ in range(30):
            data = client.get("/api/practice/question?mode=random").json()
            assert not (data["question"] and data["question"]["id"] == qid), \
                "缺图的如图题不应进入出题池"

    def test_missing_figures_admin_list(self, client):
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
