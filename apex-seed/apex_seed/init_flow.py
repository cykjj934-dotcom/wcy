"""首次运行初始化流程。

检测是否需要初始化，按选项预置知识点体系、系统标签、成就、方法论与（可选）
经典题库，并记录用户基础信息与「备份密钥提示」标记。提供进度回调，方便 UI
显示初始化进度；可跳过题库导入，后续手动导入。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

from apex_db import Database
from apex_db.crud import reviews as reviews_crud

from . import achievements as ach_mod
from . import courses as courses_mod
from . import knowledge_tree as kt_mod
from . import methodology as method_mod
from . import questions as q_mod
from . import tags as tag_mod
from .exceptions import InitializationError

ProgressCallback = Callable[[int, str], None]

# 标记是否已初始化的系统配置键
_INIT_FLAG = "initialized"
_KEY_BACKUP_FLAG = "key_backup_prompted"


@dataclass(slots=True)
class InitOptions:
    """初始化选项。"""

    import_questions: bool = True
    categories: list[str] | None = None  # 仅导入这些分类的题目；None 表示全部
    grade: str = ""  # 年级，如「高三」
    goal: str = ""  # 学习目标
    import_methodology: bool = True


@dataclass(slots=True)
class InitReport:
    """初始化结果。"""

    knowledge_count: int = 0
    tags_count: int = 0
    achievements_count: int = 0
    questions_count: int = 0
    methodology_count: int = 0
    courses_count: int = 0
    skipped_questions: bool = False
    details: dict[str, int] = field(default_factory=dict)


def needs_initialization(db: Database) -> bool:
    """判断是否需要初始化（未打过初始化标记即需要）。"""
    return reviews_crud.get_config(db, _INIT_FLAG) != "1"


def run_initialization(
    db: Database,
    options: InitOptions | None = None,
    *,
    progress_callback: ProgressCallback | None = None,
) -> InitReport:
    """执行初始化，返回各项预置数量。

    幂等：各 seed 函数按名称去重，重复运行不会产生重复数据。

    Args:
        db: 数据库（须已 initialize + migrate）。
        options: 初始化选项，缺省全部导入。
        progress_callback: 进度回调 ``(percent, text)``。

    Returns:
        :class:`InitReport`。

    Raises:
        InitializationError: 初始化过程中数据库出错。
    """
    options = options or InitOptions()
    report = InitReport()

    def _progress(pct: int, text: str) -> None:
        if progress_callback:
            progress_callback(pct, text)

    try:
        _progress(5, "导入知识点体系…")
        knowledge_ids = kt_mod.seed_knowledge(db)
        report.knowledge_count = len(knowledge_ids)

        _progress(35, "导入系统标签…")
        tag_ids = tag_mod.seed_tags(db)
        report.tags_count = len(tag_ids)

        _progress(50, "导入成就定义…")
        report.achievements_count = ach_mod.seed_achievements(db)

        if options.import_methodology:
            _progress(60, "导入解题方法论…")
            report.methodology_count = method_mod.seed_methodology(db)

        if options.import_questions:
            _progress(70, "导入经典题库…")

            def _q_progress(p: int, text: str) -> None:
                _progress(70 + int(p * 0.25), text)  # 题库占 70%-95%

            report.questions_count = q_mod.seed_questions(
                db,
                categories=options.categories,
                knowledge_ids=knowledge_ids,
                tag_ids=tag_ids,
                progress_callback=_q_progress,
            )
        else:
            report.skipped_questions = True

        _progress(95, "导入示范课程…")
        course_ids = courses_mod.seed_courses(db)
        report.courses_count = len(course_ids)

        _progress(97, "保存基础信息…")
        if options.grade:
            reviews_crud.set_config(db, "grade", options.grade)
        if options.goal:
            reviews_crud.set_config(db, "goal", options.goal)
        reviews_crud.set_config(db, _INIT_FLAG, "1")

        _progress(100, "初始化完成")
    except Exception as exc:  # noqa: BLE001 - 汇总为友好异常
        raise InitializationError(
            f"初始化失败：{exc}。\n修复建议：检查数据库是否已正确 initialize/migrate。"
        ) from exc

    report.details = {
        "knowledge": report.knowledge_count,
        "tags": report.tags_count,
        "achievements": report.achievements_count,
        "questions": report.questions_count,
        "methodology": report.methodology_count,
        "courses": report.courses_count,
    }
    return report


def mark_key_backup_prompted(db: Database) -> None:
    """记录已提示用户备份密钥（避免重复打扰）。"""
    reviews_crud.set_config(db, _KEY_BACKUP_FLAG, "1")


def needs_key_backup_prompt(db: Database) -> bool:
    """是否仍需提示用户备份密钥。"""
    return reviews_crud.get_config(db, _KEY_BACKUP_FLAG) != "1"
