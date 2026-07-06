"""每日自动搜题管线。

每天早上执行一次，从公开来源抓取 20 道题（10 中档 + 7 高档 + 3 超纲），
经查重后入库。配合 launchd/cron 实现无人值守运营。

用法::

    # 编程调用
    from apex_scraper.daily_job import run_daily_pipeline
    report = run_daily_pipeline(db, dry_run=False)

    # CLI
    uv run python -m apex_scraper.cli --dry-run
"""

from __future__ import annotations

from datetime import date as Date
from typing import Any

from apex_config import get_config
from apex_db import Database
from apex_logger import get_logger

from .dedup import dedup_and_insert
from .models import DailyReport, ScrapedQuestion
from .scraper import scrape_and_filter
from .sources import SOURCES, get_enabled_sources

_logger = get_logger("apex.scraper.daily")


def run_daily_pipeline(
    db: Database,
    *,
    dry_run: bool = False,
    target_medium_high: int = 10,
    target_advanced: int = 7,
    target_olympiad: int = 3,
) -> DailyReport:
    """执行每日搜题管线。

    目标配额：10 道中档题 + 7 道高档题 + 3 道超纲题 = 20 道/天。

    Args:
        db: 数据库连接。
        dry_run: True 时仅模拟，不入库。
        target_medium_high: 中档题目标数量（0.4-0.7 难度）。
        target_advanced: 高档题目标数量（0.7-1.0 难度）。
        target_olympiad: 超纲/竞赛题目标数量。

    Returns:
        :class:`DailyReport`。
    """
    today = Date.today().isoformat()
    report = DailyReport(date=today)
    _logger.info("=== 每日搜题管线开始 [%s] ===", today)

    sources = get_enabled_sources()
    if not sources:
        report.errors.append("无启用的题目来源，检查 sources.py 的 enabled 字段。")
        _logger.warning("无启用来源")
        return report

    all_questions: list[ScrapedQuestion] = []

    # 1) 抓取中档题（0.4-0.7）—— 目标 10 道
    medium = scrape_and_filter(
        sources,
        min_difficulty=0.4,
        max_difficulty=0.7,
        olympiad=0,
        timeout=20.0,
    )
    all_questions.extend(medium[:target_medium_high])

    # 2) 抓取高档题（0.7-1.0）—— 目标 7 道
    advanced = scrape_and_filter(
        sources,
        min_difficulty=0.7,
        max_difficulty=1.0,
        olympiad=0,
        timeout=20.0,
    )
    all_questions.extend(advanced[:target_advanced])

    # 3) 抓取超纲题（标记 difficulty > 1.0）—— 目标 3 道
    olympiad = scrape_and_filter(
        sources,
        min_difficulty=0.85,
        max_difficulty=1.0,
        olympiad=target_olympiad,
        timeout=20.0,
    )
    all_questions.extend(olympiad)

    report.total_scraped = len(all_questions)
    _logger.info("抓取完成: 共 %d 道题", len(all_questions))

    # 4) 去重 + 入库
    result = dedup_and_insert(db, all_questions, dry_run=dry_run)
    report.total_added = result.added
    report.total_skipped_duplicates = result.skipped_duplicates

    # 统计各类别入库数
    for q in all_questions[: report.total_added]:
        if q.difficulty >= 1.0:
            report.olympiad_added += 1
        elif q.difficulty >= 0.7:
            report.advanced_added += 1
        else:
            report.medium_high_added += 1

    report.errors.extend(result.errors)

    # 5) 写入每日任务记录
    _record_daily_job(db, report, dry_run)

    _logger.info(
        "=== 每日管线完成: 新增 %d 道（中档 %d / 高档 %d / 超纲 %d），重复跳过 %d，错误 %d ===",
        report.total_added, report.medium_high_added, report.advanced_added,
        report.olympiad_added, report.total_skipped_duplicates, len(report.errors),
    )
    return report


def _record_daily_job(db: Database, report: DailyReport, dry_run: bool) -> None:
    """在 jobs 表中记录每日管线运行结果。"""
    if dry_run:
        return
    try:
        from apex_db.models import Job
        from apex_db.crud import jobs as jobs_crud

        error_log = "\n".join(report.errors) if report.errors else None
        jobs_crud.create(db, Job(
            job_type="daily_scrape",
            total_count=report.total_scraped,
            success_count=report.total_added,
            fail_count=report.total_skipped_duplicates,
            status="completed" if not report.errors else "completed",
            progress=1.0,
            error_log=error_log,
            created_at=report.date,
        ))
    except Exception as exc:
        _logger.warning("写入每日任务记录失败: %s", exc)


def setup_launchd() -> str:
    """生成 macOS launchd plist 内容，用于注册每日定时搜题任务。

    用户可将其写入 ``~/Library/LaunchAgents/com.apex.daily-scrape.plist``
    然后用 ``launchctl load`` 启用。

    Returns:
        plist XML 字符串。
    """
    import sys
    from pathlib import Path

    # 找到项目根目录（apex-scraper 的父目录）
    project_root = Path(__file__).resolve().parents[2]
    python = sys.executable

    plist = f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN"
 "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>com.apex.daily-scrape</string>
    <key>ProgramArguments</key>
    <array>
        <string>{python}</string>
        <string>-m</string>
        <string>apex_scraper.cli</string>
    </array>
    <key>WorkingDirectory</key>
    <string>{project_root}</string>
    <key>StartCalendarInterval</key>
    <dict>
        <key>Hour</key>
        <integer>8</integer>
        <key>Minute</key>
        <integer>0</integer>
    </dict>
    <key>StandardOutPath</key>
    <string>{Path.home()}/.apex/logs/daily-scrape.log</string>
    <key>StandardErrorPath</key>
    <string>{Path.home()}/.apex/logs/daily-scrape.err</string>
    <key>RunAtLoad</key>
    <false/>
</dict>
</plist>"""
    return plist
