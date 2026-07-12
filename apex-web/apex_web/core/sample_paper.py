"""示例样卷：一键补种选择题样题 + 按新高考结构组一张演示卷。

定位：让「选择题题型 + 真题档案」开箱可见。样题为高考风格原创题（非真题），
试卷明确标注「示例」。真题请管理员走 POST /api/exam/papers/import 导入。

幂等：样题按题干精确匹配去重；同名示例卷存在时直接返回，不重复建卷。
"""

from __future__ import annotations

import json
from typing import Any

from apex_db import Database

SAMPLE_PAPER_TITLE = "示例样卷（新高考结构·非真题）"

# 8 道单选 + 3 道多选，答案均经人工验算。
SAMPLE_CHOICE_QUESTIONS: list[dict[str, Any]] = [
    # ── 单选（5 分/题）──
    {"content": r"已知集合 $A=\{x\mid x^2-3x+2=0\}$，$B=\{x\in\mathbb{Z}\mid -1<x<3\}$，则 $A\cap B=$（ ）",
     "answer": "B", "question_type": "single_choice",
     "options": [{"key": "A", "text": r"$\{1\}$"}, {"key": "B", "text": r"$\{1,2\}$"},
                 {"key": "C", "text": r"$\{0,1,2\}$"}, {"key": "D", "text": r"$\{2\}$"}],
     "category": "基础工具", "sub_category": "集合", "difficulty": 0.2},
    {"content": r"设复数 $z=\dfrac{2+i}{1-i}$，则 $|z|=$（ ）",
     "answer": "A", "question_type": "single_choice",
     "options": [{"key": "A", "text": r"$\dfrac{\sqrt{10}}{2}$"}, {"key": "B", "text": r"$\sqrt{10}$"},
                 {"key": "C", "text": r"$\dfrac{5}{2}$"}, {"key": "D", "text": r"$\dfrac{\sqrt{5}}{2}$"}],
     "category": "基础工具", "sub_category": "复数", "difficulty": 0.3},
    {"content": r"已知向量 $\vec a=(1,2)$，$\vec b=(x,4)$，且 $\vec a\parallel\vec b$，则 $x=$（ ）",
     "answer": "A", "question_type": "single_choice",
     "options": [{"key": "A", "text": "$2$"}, {"key": "B", "text": "$-2$"},
                 {"key": "C", "text": "$8$"}, {"key": "D", "text": "$-8$"}],
     "category": "基础工具", "sub_category": "平面向量基础", "difficulty": 0.3},
    {"content": r"已知 $\sin\left(\dfrac{\pi}{6}+\alpha\right)=\dfrac{1}{3}$，则 $\cos\left(\dfrac{\pi}{3}-\alpha\right)=$（ ）",
     "answer": "A", "question_type": "single_choice",
     "options": [{"key": "A", "text": r"$\dfrac{1}{3}$"}, {"key": "B", "text": r"$-\dfrac{1}{3}$"},
                 {"key": "C", "text": r"$\dfrac{2\sqrt{2}}{3}$"}, {"key": "D", "text": r"$-\dfrac{2\sqrt{2}}{3}$"}],
     "category": "三角函数", "sub_category": "诱导公式", "difficulty": 0.4},
    {"content": r"等差数列 $\{a_n\}$ 中，$a_1=1$，前三项和 $S_3=9$，则 $a_5=$（ ）",
     "answer": "B", "question_type": "single_choice",
     "options": [{"key": "A", "text": "$7$"}, {"key": "B", "text": "$9$"},
                 {"key": "C", "text": "$11$"}, {"key": "D", "text": "$13$"}],
     "category": "数列", "sub_category": "等差数列", "difficulty": 0.4},
    {"content": r"函数 $f(x)=\ln x+x-2$ 的零点所在的区间是（ ）",
     "answer": "B", "question_type": "single_choice",
     "options": [{"key": "A", "text": "$(0,1)$"}, {"key": "B", "text": "$(1,2)$"},
                 {"key": "C", "text": "$(2,3)$"}, {"key": "D", "text": "$(3,4)$"}],
     "category": "函数与导数", "sub_category": "函数零点", "difficulty": 0.5},
    {"content": r"某圆锥底面半径为 $3$，母线长为 $5$，则其体积为（ ）",
     "answer": "A", "question_type": "single_choice",
     "options": [{"key": "A", "text": r"$12\pi$"}, {"key": "B", "text": r"$36\pi$"},
                 {"key": "C", "text": r"$15\pi$"}, {"key": "D", "text": r"$45\pi$"}],
     "category": "立体几何", "sub_category": "旋转体", "difficulty": 0.5},
    {"content": r"曲线 $y=x^3-3x$ 在点 $(1,-2)$ 处的切线方程为（ ）",
     "answer": "A", "question_type": "single_choice",
     "options": [{"key": "A", "text": "$y=-2$"}, {"key": "B", "text": "$y=2$"},
                 {"key": "C", "text": "$y=-3x+1$"}, {"key": "D", "text": "$y=3x-5$"}],
     "category": "函数与导数", "sub_category": "导数的几何意义", "difficulty": 0.5},
    # ── 多选（6 分/题，漏选得部分分）──
    {"content": r"关于函数 $f(x)=\sin 2x$，下列说法正确的是（ ）",
     "answer": "ABD", "question_type": "multi_choice",
     "options": [{"key": "A", "text": r"最小正周期为 $\pi$"},
                 {"key": "B", "text": "图象关于原点对称"},
                 {"key": "C", "text": r"在 $\left[0,\dfrac{\pi}{2}\right]$ 上单调递增"},
                 {"key": "D", "text": "最大值为 $1$"}],
     "category": "三角函数", "sub_category": "三角函数图象与性质", "difficulty": 0.6},
    {"content": r"设等比数列 $\{a_n\}$ 的公比为 $q$，且 $a_1>0$，$q>0$，则下列说法正确的是（ ）",
     "answer": "ABC", "question_type": "multi_choice",
     "options": [{"key": "A", "text": r"$a_n>0$ 对一切正整数 $n$ 成立"},
                 {"key": "B", "text": r"若 $q>1$，则 $\{a_n\}$ 单调递增"},
                 {"key": "C", "text": r"若 $q=1$，则 $S_n=na_1$"},
                 {"key": "D", "text": r"对任意公比，都有 $S_n=\dfrac{a_1(1-q^n)}{1-q}$"}],
     "category": "数列", "sub_category": "等比数列", "difficulty": 0.6},
    {"content": r"已知 $a>0$，$b>0$，且 $a+b=2$，则下列不等式恒成立的是（ ）",
     "answer": "ABC", "question_type": "multi_choice",
     "options": [{"key": "A", "text": r"$ab\le 1$"},
                 {"key": "B", "text": r"$a^2+b^2\ge 2$"},
                 {"key": "C", "text": r"$\sqrt{a}+\sqrt{b}\le 2$"},
                 {"key": "D", "text": r"$\log_2 a+\log_2 b\ge 0$"}],
     "category": "不等式", "sub_category": "基本不等式", "difficulty": 0.7},
]


def _ensure_choice_questions(main_db: Database) -> list[int]:
    """把样题种进题库（按题干精确匹配幂等），返回按定义顺序的题目 id。"""
    from apex_db.crud import questions as questions_crud
    from apex_db.models import Question

    ids: list[int] = []
    for spec in SAMPLE_CHOICE_QUESTIONS:
        row = main_db.query_one(
            "SELECT id FROM questions WHERE content = ? LIMIT 1", (spec["content"],))
        if row:
            # 已存在（可能来自上次导入）：确保题型/选项字段就位后复用
            main_db.execute(
                "UPDATE questions SET question_type=?, options=?, answer=? WHERE id=?",
                (spec["question_type"], json.dumps(spec["options"], ensure_ascii=False),
                 spec["answer"], row["id"]),
            )
            ids.append(int(row["id"]))
            continue
        qid = questions_crud.create(main_db, Question(
            content=spec["content"], answer=spec["answer"],
            category=spec["category"], sub_category=spec["sub_category"],
            difficulty=spec["difficulty"], source="sample",
            question_type=spec["question_type"],
            options=json.dumps(spec["options"], ensure_ascii=False),
        ))
        ids.append(qid)
    return ids


def _pick_bank_questions(
    main_db: Database, *, count: int, exclude: set[int],
    min_diff: float, max_diff: float,
) -> list[int]:
    """从既有题库补足填空/解答题（示例卷不伪造内容，直接用经典题）。"""
    clauses = ["parent_id IS NULL", "question_type = 'fill'",
               "difficulty >= ?", "difficulty <= ?"]
    params: list[Any] = [min_diff, max_diff]
    if exclude:
        clauses.append(f"id NOT IN ({','.join('?' * len(exclude))})")
        params.extend(exclude)
    rows = main_db.query_all(
        f"SELECT id FROM questions WHERE {' AND '.join(clauses)} ORDER BY RANDOM() LIMIT ?",
        (*params, count),
    )
    ids = [int(r["id"]) for r in rows]
    if len(ids) < count:  # 难度窗内不够就放宽
        more = main_db.query_all(
            "SELECT id FROM questions WHERE parent_id IS NULL AND question_type='fill' "
            f"AND id NOT IN ({','.join('?' * (len(exclude) + len(ids))) or '0'}) "
            "ORDER BY RANDOM() LIMIT ?",
            (*exclude, *ids, count - len(ids)),
        )
        ids.extend(int(r["id"]) for r in more)
    return ids[:count]


def ensure_sample_paper(main_db: Database) -> dict[str, Any]:
    """幂等生成示例样卷。返回 {ok, paper_id, created, seeded_questions}。"""
    from .exam_papers import create_paper

    existing = main_db.query_one(
        "SELECT id FROM exam_papers WHERE title = ? LIMIT 1", (SAMPLE_PAPER_TITLE,))
    choice_ids = _ensure_choice_questions(main_db)
    if existing:
        return {"ok": True, "paper_id": int(existing["id"]), "created": False,
                "seeded_questions": len(choice_ids)}

    used = set(choice_ids)
    fill_ids = _pick_bank_questions(main_db, count=3, exclude=used, min_diff=0.3, max_diff=0.8)
    used.update(fill_ids)
    solution_ids = _pick_bank_questions(main_db, count=5, exclude=used, min_diff=0.5, max_diff=1.0)

    items: list[dict[str, Any]] = []
    for qid in choice_ids[:8]:
        items.append({"question_id": qid, "section": "单选题", "score": 5})
    for qid in choice_ids[8:11]:
        items.append({"question_id": qid, "section": "多选题", "score": 6})
    for qid in fill_ids:
        items.append({"question_id": qid, "section": "填空题", "score": 5})
    solution_scores = [13, 15, 15, 17, 17]
    for i, qid in enumerate(solution_ids):
        items.append({"question_id": qid, "section": "解答题",
                      "score": solution_scores[i] if i < 5 else 15})

    paper_id = create_paper(
        main_db, title=SAMPLE_PAPER_TITLE, year=0, region="示例",
        paper_type="示例", duration_minutes=120,
        note="由系统按 2024 新高考结构自动组装：11 道原创选择题样题 + 题库经典题。仅作功能演示，非高考真题。",
        items=items,
    )
    return {"ok": True, "paper_id": paper_id, "created": True,
            "seeded_questions": len(choice_ids)}
