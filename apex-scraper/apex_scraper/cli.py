"""CLI 入口：``python -m apex_scraper.cli``

用法::

    uv run python -m apex_scraper.cli              # 执行每日搜题
    uv run python -m apex_scraper.cli --dry-run     # 仅模拟
    uv run python -m apex_scraper.cli --setup-launchd  # 注册每日定时任务
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from apex_config import get_config
from apex_db import Database
from apex_db import migrate as db_migrate
from apex_db import needs_migration as db_needs_migration
from apex_logger import get_logger

_logger = get_logger("apex.scraper.cli")


def main() -> int:
    """CLI 主入口。"""
    parser = argparse.ArgumentParser(
        description="Project Apex 每日搜题爬虫",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  uv run python -m apex_scraper.cli              # 执行每日搜题
  uv run python -m apex_scraper.cli --dry-run     # 仅模拟，不入库
  uv run python -m apex_scraper.cli --setup-launchd  # 生成 macOS 定时任务
  uv run python -m apex_scraper.cli --medium 10 --advanced 7 --olympiad 3
        """,
    )
    parser.add_argument(
        "--dry-run", action="store_true",
        help="仅模拟，不实际写入数据库",
    )
    parser.add_argument(
        "--setup-launchd", action="store_true",
        help="生成 macOS launchd 定时任务配置文件",
    )
    parser.add_argument(
        "--medium", type=int, default=10,
        help="中档题目标数量（默认 10）",
    )
    parser.add_argument(
        "--advanced", type=int, default=7,
        help="高档题目标数量（默认 7）",
    )
    parser.add_argument(
        "--olympiad", type=int, default=3,
        help="超纲题目标数量（默认 3）",
    )
    parser.add_argument(
        "--data-dir", type=str, default=None,
        help="数据目录路径（默认 ~/.apex）",
    )

    args = parser.parse_args()

    # --setup-launchd: 输出 plist 文件
    if args.setup_launchd:
        return _setup_launchd()

    # 正常管线
    return _run_pipeline(
        dry_run=args.dry_run,
        data_dir=args.data_dir,
        medium=args.medium,
        advanced=args.advanced,
        olympiad=args.olympiad,
    )


def _setup_launchd() -> int:
    """生成并保存 launchd plist。"""
    from .daily_job import setup_launchd

    plist = setup_launchd()
    target = Path.home() / "Library" / "LaunchAgents" / "com.apex.daily-scrape.plist"
    target.parent.mkdir(parents=True, exist_ok=True)

    if target.exists():
        print(f"⚠️  配置文件已存在: {target}")
        print("先卸载旧任务: launchctl unload ~/Library/LaunchAgents/com.apex.daily-scrape.plist")
        return 1

    target.write_text(plist, encoding="utf-8")
    print(f"✅ 定时任务配置已写入: {target}")
    print()
    print("启用方式:")
    print(f"  launchctl load {target}")
    print()
    print("验证:")
    print("  launchctl list | grep apex")
    print()
    print("卸载:")
    print(f"  launchctl unload {target}")
    print()
    print("📅 每天 8:00 AM 自动执行搜题（20 道中高档+超纲题），日志见 ~/.apex/logs/")
    return 0


def _run_pipeline(
    *,
    dry_run: bool,
    data_dir: str | None,
    medium: int,
    advanced: int,
    olympiad: int,
) -> int:
    """执行搜题管线。"""
    print("🧠 Project Apex 每日搜题管线")
    print(f"   配额: {medium} 中档 + {advanced} 高档 + {olympiad} 超纲 = {medium + advanced + olympiad} 题/天")
    print(f"   模式: {'🔍 模拟（不入库）' if dry_run else '📥 正式入库'}")
    print()

    # 初始化数据库
    config = get_config(data_dir=Path(data_dir) if data_dir else None)
    db = Database(config.db_path)
    db.initialize()
    if db_needs_migration(db):
        db_migrate(db)
        print("✅ 数据库迁移完成")

    # 执行管线
    from .daily_job import run_daily_pipeline

    try:
        report = run_daily_pipeline(
            db,
            dry_run=dry_run,
            target_medium_high=medium,
            target_advanced=advanced,
            target_olympiad=olympiad,
        )
    except Exception as exc:
        print(f"❌ 管线执行失败: {exc}")
        _logger.exception("管线异常")
        return 1
    finally:
        db.close()

    # 输出报告
    print()
    print("=" * 50)
    print(f"📊 每日搜题报告 [{report.date}]")
    print(f"   抓取: {report.total_scraped} 道")
    print(f"   新增: {report.total_added} 道")
    print(f"     ├─ 中档: {report.medium_high_added} 道")
    print(f"     ├─ 高档: {report.advanced_added} 道")
    print(f"     └─ 超纲: {report.olympiad_added} 道")
    print(f"   重复跳过: {report.total_skipped_duplicates} 道")
    if report.errors:
        print(f"   错误: {len(report.errors)} 条")
        for err in report.errors[:5]:
            print(f"     · {err}")
    print("=" * 50)

    return 0 if not report.errors else 1


if __name__ == "__main__":
    sys.exit(main())
