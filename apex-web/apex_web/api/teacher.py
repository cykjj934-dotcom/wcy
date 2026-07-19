"""教师端核心 API：作业布置、考试管理、学情干预。

v5.9 新增：
  * POST /api/teacher/homework — 按条件筛选题目，生成作业包
  * POST /api/teacher/exam/paper — 自动组卷
  * POST /api/teacher/intervention — 给薄弱学生推送针对性练习
  * GET  /api/teacher/class-performance — 班级整体学情分析
"""

from __future__ import annotations

import json
import random
import sqlite3
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from .admin import _open_user_db
from .auth import require_teacher
from .context import get_main_db

router = APIRouter(prefix="/teacher", tags=["teacher"])

# 「全班共性弱点」的入选门槛。三个条件同时满足才算，缺一不可：
#   * 至少 2 名学生栽在同一模块——只有 1 人那是个体问题，讲评全班是浪费课时；
#   * 该模块累计错够 3 次——滤掉手滑与偶然；
#   * 错误率不低于 30%——做了 100 题错 3 题不叫弱点。
# 原实现只要求"错过 1 次"，教师看板上一个学生的一次失误就会被列为
# 全班共性弱点，信噪比为零。
_WEAK_MIN_STUDENTS = 2
_WEAK_MIN_WRONG = 3
_WEAK_MIN_RATE = 0.3


def _student_rows() -> list[dict[str, Any]]:
    """全部学生（班级口径：不含管理员）。"""
    return get_main_db().query_all(
        "SELECT id, username FROM users WHERE role != 'admin' ORDER BY id"
    )


# ── 数据模型 ──────────────────────────────────────────────────────

class HomeworkRequest(BaseModel):
    """作业布置请求。"""
    name: str = "今日作业"
    deadline: str = ""  # ISO 格式，留空=不限制
    categories: list[str] = []  # 按知识点筛选，空=全部
    sub_categories: list[str] = []  # 按子知识点筛选
    difficulties: list[float] = []  # [0.0, 0.5, 1.0] 难度范围
    question_types: list[str] = []  # ['fill', 'choice', 'solution']
    count: int = 10  # 题目数量
    exclude_known: bool = True  # 排除学生已掌握的题
    assign_to: list[int] = []  # 指定学生 ID，空=全班


class ExamPaperRequest(BaseModel):
    """自动组卷请求。"""
    name: str = "模拟考试"
    total_questions: int = 20  # 总题数
    duration_minutes: int = 120  # 考试时长
    category_distribution: dict[str, float] = {}  # {"函数与导数": 0.3, ...}
    difficulty_distribution: dict[str, float] = {"easy": 0.4, "medium": 0.4, "hard": 0.2}
    question_types: dict[str, int] = {"choice": 8, "fill": 6, "solution": 6}


class InterventionRequest(BaseModel):
    """学情干预请求。"""
    student_ids: list[int]  # 目标学生
    category: str  # 薄弱知识点
    count: int = 5  # 推送题数
    difficulty_range: list[float] = [0.3, 0.7]  # 难度范围


class HomeworkResponse(BaseModel):
    ok: bool
    homework_id: str = ""
    questions: list[dict[str, Any]] = []
    count: int = 0


# ── 工具函数 ──────────────────────────────────────────────────────

def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _select_questions(db, criteria: dict, count: int, seed: int | None = None) -> list[dict]:
    """根据条件从题库中选题。"""
    where_clauses = []
    params: list[Any] = []

    if criteria.get("categories"):
        placeholders = ",".join("?" * len(criteria["categories"]))
        where_clauses.append(f"category IN ({placeholders})")
        params.extend(criteria["categories"])

    if criteria.get("sub_categories"):
        placeholders = ",".join("?" * len(criteria["sub_categories"]))
        where_clauses.append(f"sub_category IN ({placeholders})")
        params.extend(criteria["sub_categories"])

    if criteria.get("difficulties"):
        low, high = criteria["difficulties"]
        where_clauses.append("difficulty >= ? AND difficulty <= ?")
        params.extend([low, high])

    if criteria.get("question_types"):
        placeholders = ",".join("?" * len(criteria["question_types"]))
        where_clauses.append(f"question_type IN ({placeholders})")
        params.extend(criteria["question_types"])

    if criteria.get("exclude_known"):
        # 排除学生已掌握的题（quality_score >= 0.8 或 review_count >= 5）
        where_clauses.append("(quality_score < 0.8 OR review_count < 5)")

    where_sql = " AND ".join(where_clauses) if where_clauses else "1=1"

    # 随机选题（用 RANDOM() 而非 ORDER BY RANDOM()，后者在大表上很慢）
    sql = f"""
        SELECT id, content, answer, category, sub_category, difficulty,
               question_type, options, quality_score, is_classic
        FROM questions
        WHERE {where_sql}
        ORDER BY RANDOM()
        LIMIT ?
    """
    params.append(count)

    rows = db.query_all(sql, params)
    if seed is not None:
        random.seed(seed)
        random.shuffle(rows)
    return rows


# ── 作业布置 ──────────────────────────────────────────────────────

@router.post("/homework", response_model=HomeworkResponse)
def create_homework(req: HomeworkRequest) -> dict[str, Any]:
    """布置作业：按条件筛选题目，生成作业包。

    返回作业 ID + 题目列表，前端可将 homework_id 发给老师确认。
    """
    admin = require_teacher()
    db = get_main_db()

    criteria = {
        "categories": req.categories,
        "sub_categories": req.sub_categories,
        "difficulties": req.difficulties,
        "question_types": req.question_types,
        "exclude_known": req.exclude_known,
    }

    questions = _select_questions(db, criteria, req.count, seed=int(uuid.uuid4().int % (10**16)))

    if len(questions) < req.count:
        # 题目不足，放宽条件
        criteria["exclude_known"] = False
        more = _select_questions(db, criteria, req.count - len(questions))
        questions.extend(more)

    # 保存作业包到 jobs 表
    homework_id = uuid.uuid4().hex[:12]
    now = _now_iso()
    db.execute(
        """INSERT INTO jobs (job_type, filename, total_count, status, progress, result_path, created_at)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        ("homework", homework_id, len(questions), "created", 1.0,
         json.dumps(questions, ensure_ascii=False), now),
    )

    return {
        "ok": True,
        "homework_id": homework_id,
        "questions": questions,
        "count": len(questions),
    }


@router.get("/homework/{homework_id}")
def get_homework(homework_id: str) -> dict[str, Any]:
    """获取作业详情。"""
    require_teacher()
    db = get_main_db()
    row = db.query_one(
        "SELECT * FROM jobs WHERE job_type = 'homework' AND filename = ?",
        (homework_id,),
    )
    if not row:
        raise HTTPException(404, "作业不存在")
    return {
        "ok": True,
        "homework_id": homework_id,
        "questions": json.loads(row["result_path"] or "[]"),
        "count": row["total_count"],
        "deadline": row.get("started_at", ""),
    }


# ── 自动组卷 ──────────────────────────────────────────────────────

@router.post("/exam/paper", response_model=HomeworkResponse)
def create_exam_paper(req: ExamPaperRequest) -> dict[str, Any]:
    """自动组卷：按类别分布 + 难度分布 + 题型分布生成试卷。"""
    admin = require_teacher()
    db = get_main_db()

    questions: list[dict] = []

    # 按题型分配题数
    type_counts = req.question_types or {"choice": 8, "fill": 6, "solution": 6}
    total_assigned = sum(type_counts.values())

    for qtype, count in type_counts.items():
        # 按难度分配
        if req.difficulty_distribution:
            # 简单/中等/困难各取一部分
            easy_count = int(count * req.difficulty_distribution.get("easy", 0.4))
            hard_count = int(count * req.difficulty_distribution.get("hard", 0.2))
            med_count = count - easy_count - hard_count

            for label, low, high in [("easy", 0.0, 0.4), ("medium", 0.4, 0.7), ("hard", 0.7, 1.0)]:
                n = easy_count if label == "easy" else (med_count if label == "medium" else hard_count)
                if n <= 0:
                    continue
                cat_dist = req.category_distribution or {}
                cats = list(cat_dist.keys()) if cat_dist else []

                for cat in (cats if cat_dist else []):
                    qs = _select_questions(db, {
                        "categories": [cat],
                        "difficulties": [low, high],
                        "question_types": [qtype],
                    }, n)
                    questions.extend(qs)
                    if len(questions) >= count:
                        break
                if len(questions) >= count:
                    break

            # 如果按类别分配不够，从全部题库补齐
            if len(questions) < count:
                remaining = count - len(questions)
                qs = _select_questions(db, {
                    "difficulties": [0.0, 1.0],
                    "question_types": [qtype],
                }, remaining)
                questions.extend(qs)
        else:
            qs = _select_questions(db, {
                "question_types": [qtype],
            }, count)
            questions.extend(qs)

        questions = questions[:total_assigned]

    # 去重（按 ID）
    seen = set()
    unique_qs = []
    for q in questions:
        if q["id"] not in seen:
            seen.add(q["id"])
            unique_qs.append(q)

    # 保存试卷
    paper_id = uuid.uuid4().hex[:12]
    now = _now_iso()
    db.execute(
        """INSERT INTO jobs (job_type, filename, total_count, status, progress, result_path, created_at)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        ("exam_paper", paper_id, len(unique_qs), "created", 1.0,
         json.dumps(unique_qs, ensure_ascii=False), now),
    )

    return {
        "ok": True,
        "homework_id": paper_id,
        "questions": unique_qs,
        "count": len(unique_qs),
    }


# ── 学情干预 ──────────────────────────────────────────────────────

@router.post("/intervention")
def create_intervention(req: InterventionRequest) -> dict[str, Any]:
    """给薄弱学生推送针对性练习。

    v6.3 修复：掌握度数据在**每个学生自己的库**里（user_knowledge_states 不带
    user_id，整库即用户）——旧实现查主库只能看到管理员自己的数据。
    """
    admin = require_teacher()
    db = get_main_db()

    kp_names = {int(r["id"]): r["name"] for r in db.query_all(
        "SELECT id, name FROM knowledge_points")}

    # 每个学生的薄弱知识点（读各自个人库）
    student_weaknesses: dict[int, list[dict[str, Any]]] = {}
    for uid in req.student_ids:
        conn = _open_user_db(uid)
        if conn is None:
            student_weaknesses[uid] = []
            continue
        try:
            rows = conn.execute(
                "SELECT knowledge_point_id, p_mastered FROM user_knowledge_states "
                "WHERE p_mastered < 0.5 ORDER BY p_mastered ASC LIMIT 5"
            ).fetchall()
            student_weaknesses[uid] = [
                {"name": kp_names.get(int(r["knowledge_point_id"]), f"#{r['knowledge_point_id']}"),
                 "p_mastered": round(float(r["p_mastered"]), 3)}
                for r in rows
            ]
        except Exception:  # noqa: BLE001  # 老库缺表不阻塞推送
            student_weaknesses[uid] = []
        finally:
            conn.close()

    # 筛选题目并按学生分发
    questions = _select_questions(db, {
        "categories": [req.category],
        "difficulties": req.difficulty_range,
        "question_types": ["fill", "single_choice", "multi_choice"],
    }, len(req.student_ids) * req.count)

    distributed = {}
    for i, uid in enumerate(req.student_ids):
        start = i * req.count
        distributed[uid] = questions[start:start + req.count]

    return {
        "ok": True,
        "intervention_id": uuid.uuid4().hex[:12],
        "category": req.category,
        "students": {str(k): len(v) for k, v in distributed.items()},
        "weaknesses": {str(k): v for k, v in student_weaknesses.items()},
        "total_questions": len(questions),
    }


# ── 班级整体学情 ──────────────────────────────────────────────────

@router.get("/class-performance")
def class_performance() -> dict[str, Any]:
    """班级整体学情分析（老师备课/讲评用）。

    v6.3 重写：本项目是**每学生一个独立 SQLite**（attempts/daily_records/
    user_knowledge_states 都不带 user_id，整库即用户）。旧实现按"单库多用户"
    架构查 a.user_id，主库必抛 no such column → 500。现在照 admin.py 的
    模式只读遍历全部学生库，在 Python 侧聚合；题目属性（题型/分类）从主库
    一次取映射，避免每库跨 JOIN。
    """
    require_teacher()
    db = get_main_db()

    # 主库映射：qid → (题型, 分类)；kp_id → (名称, 模块)
    qmeta: dict[int, tuple[str, str]] = {
        int(r["id"]): (r["question_type"] or "fill", r["category"] or "未分类")
        for r in db.query_all("SELECT id, question_type, category FROM questions")
    }
    kp_meta: dict[int, tuple[str, str, str]] = {
        int(r["id"]): (r["name"], r["domain"] or "", r["module"] or "")
        for r in db.query_all("SELECT id, name, domain, module FROM knowledge_points")
    }

    # 跨学生库累加器
    type_stat: dict[str, list[int]] = {}          # type → [total, correct]
    cat_stat: dict[str, dict[str, Any]] = {}      # category → {total, wrong, students:set}
    trend: dict[str, list[int]] = {}              # date → [xp, questions, reviews]
    kp_stat: dict[int, list[float]] = {}          # kp_id → [sum_mastery, tracked]

    week_ago = (datetime.now() - timedelta(days=7)).date().isoformat()

    for stu in _student_rows():
        conn = _open_user_db(int(stu["id"]))
        if conn is None:
            continue
        try:
            try:
                for r in conn.execute("SELECT question_id, is_correct FROM attempts"):
                    qtype, cat = qmeta.get(int(r["question_id"]), ("fill", "未分类"))
                    t = type_stat.setdefault(qtype, [0, 0])
                    t[0] += 1
                    t[1] += 1 if r["is_correct"] else 0
                    c = cat_stat.setdefault(cat, {"total": 0, "wrong": 0, "students": set()})
                    c["total"] += 1
                    if not r["is_correct"]:
                        c["wrong"] += 1
                        c["students"].add(int(stu["id"]))
            except sqlite3.Error:
                pass
            try:
                for r in conn.execute(
                    "SELECT date, xp_earned, questions_done, review_count "
                    "FROM daily_records WHERE date >= ?", (week_ago,)
                ):
                    d = trend.setdefault(r["date"], [0, 0, 0])
                    d[0] += int(r["xp_earned"] or 0)
                    d[1] += int(r["questions_done"] or 0)
                    d[2] += int(r["review_count"] or 0)
            except sqlite3.Error:
                pass
            try:
                for r in conn.execute(
                    "SELECT knowledge_point_id, p_mastered FROM user_knowledge_states"
                ):
                    k = kp_stat.setdefault(int(r["knowledge_point_id"]), [0.0, 0])
                    k[0] += float(r["p_mastered"] or 0)
                    k[1] += 1
            except sqlite3.Error:
                pass
        finally:
            conn.close()

    mastery = sorted(
        ({
            "name": kp_meta.get(kid, (f"#{kid}", "", ""))[0],
            "domain": kp_meta.get(kid, ("", "", ""))[1],
            "module": kp_meta.get(kid, ("", "", ""))[2],
            "avg_mastery": round(s / n, 3),
            "tracked": n,
        } for kid, (s, n) in kp_stat.items() if n > 0),
        key=lambda m: m["avg_mastery"],
    )[:20]

    # 共性弱点：判据是"多名学生在同一模块反复出错"，不是"有人错过一次"。
    # 原阈值 v["wrong"] > 0 让单个学生的单次失误就登上"全班共性弱点"，
    # 教师看到的是噪声而非信号，也无法据此决定该讲评什么。
    weaknesses = sorted(
        ({
            "category": cat,
            "affected": len(v["students"]),
            "wrong": v["wrong"],
            "total": v["total"],
            "rate": round(v["wrong"] / v["total"], 3) if v["total"] else 0.0,
        } for cat, v in cat_stat.items()
          if len(v["students"]) >= _WEAK_MIN_STUDENTS
          and v["wrong"] >= _WEAK_MIN_WRONG
          and v["total"] and v["wrong"] / v["total"] >= _WEAK_MIN_RATE),
        key=lambda w: (w["affected"], w["wrong"]), reverse=True,
    )[:10]

    return {
        "ok": True,
        "knowledge_mastery": mastery,
        "type_accuracy": [{
            "type": t,
            "total": total,
            "correct": correct,
            "rate": round(correct / total, 3) if total else 0.0,
        } for t, (total, correct) in sorted(type_stat.items())],
        "weekly_trend": [{
            "date": d, "xp": v[0], "questions": v[1], "reviews": v[2],
        } for d, v in sorted(trend.items())],
        "common_weaknesses": weaknesses,
    }
