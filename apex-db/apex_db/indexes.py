"""索引定义。

为常用查询路径建立索引，保证大数据量下查询依然快速。
所有语句使用 ``IF NOT EXISTS``，可随 :meth:`Database.initialize` 重复执行。
"""

from __future__ import annotations

INDEX_STATEMENTS: tuple[str, ...] = (
    # 题目：按分类、难度、来源、母题筛选
    "CREATE INDEX IF NOT EXISTS idx_questions_category ON questions(category)",
    "CREATE INDEX IF NOT EXISTS idx_questions_sub_category ON questions(sub_category)",
    "CREATE INDEX IF NOT EXISTS idx_questions_difficulty ON questions(difficulty)",
    "CREATE INDEX IF NOT EXISTS idx_questions_source ON questions(source)",
    "CREATE INDEX IF NOT EXISTS idx_questions_parent ON questions(parent_id)",
    "CREATE INDEX IF NOT EXISTS idx_questions_mother ON questions(is_mother_question)",
    # 解法：按题目查解法
    "CREATE INDEX IF NOT EXISTS idx_solutions_question ON solutions(question_id)",
    "CREATE INDEX IF NOT EXISTS idx_solutions_optimal ON solutions(is_optimal)",
    # 知识点
    "CREATE INDEX IF NOT EXISTS idx_knowledge_category ON knowledge_tags(category)",
    "CREATE INDEX IF NOT EXISTS idx_knowledge_parent ON knowledge_tags(parent_id)",
    "CREATE INDEX IF NOT EXISTS idx_qk_question ON question_knowledge(question_id)",
    "CREATE INDEX IF NOT EXISTS idx_qk_knowledge ON question_knowledge(knowledge_id)",
    # 双向链接：按源/目标题目查邻居
    "CREATE INDEX IF NOT EXISTS idx_links_from ON links(from_question_id)",
    "CREATE INDEX IF NOT EXISTS idx_links_to ON links(to_question_id)",
    "CREATE INDEX IF NOT EXISTS idx_links_type ON links(link_type)",
    # 标签
    "CREATE INDEX IF NOT EXISTS idx_qtags_question ON question_tags(question_id)",
    "CREATE INDEX IF NOT EXISTS idx_qtags_tag ON question_tags(tag_id)",
    # 作答记录：按题目、时间
    "CREATE INDEX IF NOT EXISTS idx_attempts_question ON attempts(question_id)",
    "CREATE INDEX IF NOT EXISTS idx_attempts_created ON attempts(created_at)",
    # FSRS：按到期时间、是否到期
    "CREATE INDEX IF NOT EXISTS idx_memory_next ON memory_states(next_review)",
    "CREATE INDEX IF NOT EXISTS idx_memory_due ON memory_states(is_due)",
    # 任务：按状态、类型、创建时间
    "CREATE INDEX IF NOT EXISTS idx_jobs_status ON jobs(status)",
    "CREATE INDEX IF NOT EXISTS idx_jobs_type ON jobs(job_type)",
    "CREATE INDEX IF NOT EXISTS idx_jobs_created ON jobs(created_at)",
    # API 用量：按日期
    "CREATE INDEX IF NOT EXISTS idx_api_usage_date ON api_usage(date)",
    # 复盘：按类型、时间段
    "CREATE INDEX IF NOT EXISTS idx_reviews_type ON reviews(review_type)",
    "CREATE INDEX IF NOT EXISTS idx_reviews_period ON reviews(period_start, period_end)",
    # 每日记录
    "CREATE INDEX IF NOT EXISTS idx_daily_date ON daily_records(date)",
    # —— 以下为 P1 新增索引 ——
    # 题目：按时间、精品/经典、难度综合过滤
    "CREATE INDEX IF NOT EXISTS idx_questions_created ON questions(created_at)",
    "CREATE INDEX IF NOT EXISTS idx_questions_difficulty_quality ON questions(difficulty, quality_score)",
    "CREATE INDEX IF NOT EXISTS idx_questions_premium ON questions(is_premium)",
    # 答题记录：按错因类型（错题分析）
    "CREATE INDEX IF NOT EXISTS idx_attempts_mistake_type ON attempts(mistake_type)",
    "CREATE INDEX IF NOT EXISTS idx_attempts_question_created ON attempts(question_id, created_at)",
    # 知识点：按重要度
    "CREATE INDEX IF NOT EXISTS idx_knowledge_importance ON knowledge_tags(importance)",
    # 公式版本：按题目/字段/哈希
    "CREATE INDEX IF NOT EXISTS idx_formula_question ON formula_versions(question_id)",
    "CREATE INDEX IF NOT EXISTS idx_formula_hash ON formula_versions(content_hash)",
    # 知识图谱：按领域/板块/主题/层级/父节点
    "CREATE INDEX IF NOT EXISTS idx_kp_domain ON knowledge_points(domain)",
    "CREATE INDEX IF NOT EXISTS idx_kp_module ON knowledge_points(module)",
    "CREATE INDEX IF NOT EXISTS idx_kp_parent ON knowledge_points(parent_id)",
    "CREATE INDEX IF NOT EXISTS idx_kp_level ON knowledge_points(level)",
    # 用户题目状态
    "CREATE INDEX IF NOT EXISTS idx_uqs_state ON user_question_states(state)",
    # 用户知识点掌握状态
    "CREATE INDEX IF NOT EXISTS idx_uks_kp ON user_knowledge_states(knowledge_point_id)",
    # FTS5 全文搜索：题目内容 + 答案
    "CREATE VIRTUAL TABLE IF NOT EXISTS questions_fts USING fts5(content, answer, content=questions, content_rowid=id)",
    # FTS5 触发器：题目增删改时自动同步
    "CREATE TRIGGER IF NOT EXISTS questions_fts_ai AFTER INSERT ON questions BEGIN "
    "  INSERT INTO questions_fts(rowid, content, answer) VALUES (new.id, new.content, new.answer); END",
    "CREATE TRIGGER IF NOT EXISTS questions_fts_ad AFTER DELETE ON questions BEGIN "
    "  INSERT INTO questions_fts(questions_fts, rowid, content, answer) VALUES ('delete', old.id, old.content, old.answer); END",
    "CREATE TRIGGER IF NOT EXISTS questions_fts_au AFTER UPDATE ON questions BEGIN "
    "  INSERT INTO questions_fts(questions_fts, rowid, content, answer) VALUES ('delete', old.id, old.content, old.answer); "
    "  INSERT INTO questions_fts(rowid, content, answer) VALUES (new.id, new.content, new.answer); END",
)
