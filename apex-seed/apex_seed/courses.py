"""内置示范课程种子数据。

提供 3 门高中数学示范课程（导数入门、三角函数精讲、圆锥曲线专题），
每门课程含 3-4 个课时，关联知识树节点，视频使用占位符（标注「待录制」）。
首次启动时注入，幂等：按课程标题去重。
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from apex_db import Database
from apex_logger import get_logger

_logger = get_logger("apex.seed.courses")

# ── 课程 schema（与 apex_web/core/courses.py 保持一致）──────────────
_COURSE_SCHEMA = [
    """
    CREATE TABLE IF NOT EXISTS courses (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT NOT NULL,
        description TEXT NOT NULL DEFAULT '',
        category TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS lessons (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        course_id INTEGER NOT NULL,
        title TEXT NOT NULL,
        position INTEGER NOT NULL DEFAULT 0,
        video_file TEXT NOT NULL,
        video_size INTEGER NOT NULL DEFAULT 0,
        created_at TEXT NOT NULL
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_lessons_course ON lessons(course_id, position)",
]

# ── 示范课程定义 ─────────────────────────────────────────────────
# 每门课程：title / description / category / knowledge(关联知识树节点名列表) / lessons
# 每课时：title / description / objectives(学习目标) / knowledge / video(占位 URL)
SEED_COURSES: list[dict[str, Any]] = [
    # ═══════════════════ 课程 1：导数入门 ═══════════════════
    {
        "title": "导数入门",
        "description": "从变化率到导数概念，系统掌握求导法则与导数在单调性、极值、最值中的应用。",
        "category": "函数与导数",
        "knowledge": ["导数的概念与几何意义", "求导法则与复合函数求导",
                      "导数与函数单调性", "导数与极值最值"],
        "lessons": [
            {
                "title": "第1讲 导数的概念与几何意义",
                "description": "从平均变化率到瞬时变化率，理解导数的定义及其几何含义（切线斜率）。",
                "objectives": "理解导数的极限定义；掌握导数的几何意义——曲线在某点处切线的斜率；"
                              "能用定义求简单函数在指定点的导数。",
                "knowledge": ["导数的概念与几何意义"],
                "video": "https://placeholder/video-derivative-concept.mp4",
            },
            {
                "title": "第2讲 求导法则与复合函数求导",
                "description": "掌握基本初等函数的导数公式、四则运算求导法则及链式法则。",
                "objectives": "熟记基本导数公式（幂函数、指数函数、对数函数、三角函数）；"
                              "掌握和差积商求导法则；能熟练运用链式法则求复合函数导数。",
                "knowledge": ["求导法则与复合函数求导"],
                "video": "https://placeholder/video-derivative-rules.mp4",
            },
            {
                "title": "第3讲 导数与函数单调性",
                "description": "利用导数符号判定函数单调性，掌握求单调区间的标准步骤。",
                "objectives": "理解 f'(x)>0 与单调递增的等价关系；"
                              "掌握求单调区间的规范步骤（求定义域→求导→解不等式→写区间）；"
                              "能处理含参函数的单调性讨论。",
                "knowledge": ["导数与函数单调性"],
                "video": "https://placeholder/video-derivative-monotone.mp4",
            },
            {
                "title": "第4讲 导数与极值、最值",
                "description": "用导数求函数极值与闭区间上最值，理解极值点与导数零点的关系。",
                "objectives": "掌握极值的判定方法（一阶导数变号）；"
                              "掌握闭区间上连续函数最值的求法（比较端点值与极值）；"
                              "理解极值点处 f'(x₀)=0 的必要条件与充分条件。",
                "knowledge": ["导数与极值最值"],
                "video": "https://placeholder/video-derivative-extrema.mp4",
            },
        ],
    },
    # ═══════════════════ 课程 2：三角函数精讲 ═══════════════════
    {
        "title": "三角函数精讲",
        "description": "从单位圆定义出发，系统学习三角恒等变换、诱导公式、图像性质与解三角形应用。",
        "category": "函数与导数",
        "knowledge": ["三角恒等变换", "和差角与二倍角公式",
                      "正弦型函数的图象与性质", "解三角形"],
        "lessons": [
            {
                "title": "第1讲 三角函数定义与基本关系",
                "description": "从单位圆出发理解三角函数定义，掌握同角基本关系式。",
                "objectives": "理解任意角三角函数的单位圆定义；"
                              "掌握 sin²α+cos²α=1、tanα=sinα/cosα 等基本关系；"
                              "能利用基本关系式求值。",
                "knowledge": ["三角恒等变换"],
                "video": "https://placeholder/video-trig-definition.mp4",
            },
            {
                "title": "第2讲 诱导公式与和差角公式",
                "description": "系统掌握六组诱导公式及和差角公式的推导与应用。",
                "objectives": "熟练运用「奇变偶不变，符号看象限」法则；"
                              "掌握 sin(α±β)、cos(α±β) 的展开与逆用；"
                              "掌握二倍角公式及其变形（升幂/降幂公式）。",
                "knowledge": ["和差角与二倍角公式"],
                "video": "https://placeholder/video-trig-formulas.mp4",
            },
            {
                "title": "第3讲 正弦型函数的图象与性质",
                "description": "研究 y=Asin(ωx+φ) 的振幅、周期、相位及图象变换。",
                "objectives": "掌握 A、ω、φ 对图象的影响（振幅/周期/左右平移）；"
                              "能从图象中读取参数；掌握五点法作图；"
                              "理解三角函数的值域、单调区间与对称性。",
                "knowledge": ["正弦型函数的图象与性质"],
                "video": "https://placeholder/video-trig-graph.mp4",
            },
            {
                "title": "第4讲 解三角形应用",
                "description": "运用正弦定理与余弦定理解三角形，结合实际应用问题。",
                "objectives": "掌握正弦定理 a/sinA=b/sinB=c/sinC=2R 及其应用；"
                              "掌握余弦定理 c²=a²+b²-2ab·cosC 及其应用；"
                              "能解决测量、航海、物理等实际背景问题。",
                "knowledge": ["解三角形"],
                "video": "https://placeholder/video-trig-solve-triangle.mp4",
            },
        ],
    },
    # ═══════════════════ 课程 3：圆锥曲线专题 ═══════════════════
    {
        "title": "圆锥曲线专题",
        "description": "系统学习椭圆、双曲线、抛物线的定义与方程，突破离心率、弦长、定点定值等综合问题。",
        "category": "平面解析几何",
        "knowledge": ["椭圆", "双曲线", "抛物线", "离心率问题",
                      "弦长与面积", "定点与定值"],
        "lessons": [
            {
                "title": "第1讲 椭圆定义与标准方程",
                "description": "从焦点距离之和的几何定义出发，推导标准方程，研究离心率。",
                "objectives": "理解椭圆的焦点定义（|PF₁|+|PF₂|=2a）；"
                              "掌握 x²/a²+y²/b²=1 的标准方程及 a、b、c 的关系；"
                              "理解离心率 e=c/a 的几何含义。",
                "knowledge": ["椭圆", "离心率问题"],
                "video": "https://placeholder/video-conic-ellipse.mp4",
            },
            {
                "title": "第2讲 双曲线定义与方程",
                "description": "类比椭圆学习双曲线的焦点定义、标准方程与渐近线。",
                "objectives": "理解双曲线的焦点距离之差定义（||PF₁|-|PF₂||=2a）；"
                              "掌握 x²/a²-y²/b²=1 的标准方程；"
                              "掌握渐近线方程 y=±(b/a)x 及其几何意义。",
                "knowledge": ["双曲线"],
                "video": "https://placeholder/video-conic-hyperbola.mp4",
            },
            {
                "title": "第3讲 抛物线定义与方程",
                "description": "从焦点到准线距离相等的定义出发，研究抛物线标准方程与焦点弦性质。",
                "objectives": "理解抛物线的焦点-准线定义；"
                              "掌握 y²=2px 的四种标准形式；"
                              "掌握焦点弦长公式及通径性质。",
                "knowledge": ["抛物线"],
                "video": "https://placeholder/video-conic-parabola.mp4",
            },
            {
                "title": "第4讲 圆锥曲线综合应用",
                "description": "突破弦长、面积、定点定值、最值与取值范围等高考压轴题型。",
                "objectives": "掌握联立方程求弦长的韦达定理方法；"
                              "掌握定点定值问题的设线策略；"
                              "能处理面积最值、取值范围等综合问题。",
                "knowledge": ["弦长与面积", "定点与定值", "最值与取值范围"],
                "video": "https://placeholder/video-conic-comprehensive.mp4",
            },
        ],
    },
]


def seed_courses(db: Database) -> dict[str, int]:
    """将示范课程注入数据库。

    幂等：按课程标题去重，已存在的课程不会重复插入。

    Args:
        db: 数据库（须已 initialize + migrate）。

    Returns:
        ``{课程标题: 课程 id}`` 映射。
    """
    # 确保课程表存在（不依赖 web 层的 ensure_content_schema）
    for sql in _COURSE_SCHEMA:
        db.execute(sql)

    now = datetime.now(timezone.utc).isoformat()
    title_to_id: dict[str, int] = {}

    # 已存在的课程纳入映射
    for course_def in SEED_COURSES:
        row = db.query_one("SELECT id FROM courses WHERE title=?", (course_def["title"],))
        if row:
            title_to_id[course_def["title"]] = row["id"]

    for course_def in SEED_COURSES:
        title = course_def["title"]
        if title in title_to_id:
            continue

        # 插入课程
        cur = db.execute(
            "INSERT INTO courses (title, description, category, created_at) VALUES (?,?,?,?)",
            (title, course_def.get("description", ""), course_def.get("category", ""), now),
        )
        course_id = int(cur.lastrowid)
        title_to_id[title] = course_id

        # 插入课时
        for pos, lesson_def in enumerate(course_def.get("lessons", []), start=1):
            db.execute(
                "INSERT INTO lessons (course_id, title, position, video_file, video_size, created_at) "
                "VALUES (?,?,?,?,?,?)",
                (
                    course_id,
                    lesson_def["title"],
                    pos,
                    lesson_def.get("video", ""),
                    0,  # video_size = 0（占位视频，尚未录制）
                    now,
                ),
            )

        _logger.info("种子课程已注入：%s（%d 个课时）", title, len(course_def.get("lessons", [])))

    return title_to_id
