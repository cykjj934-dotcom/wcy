"""apex-scraper — Project Apex 每日自动爬虫搜题模块。

从公开数学资源站抓取中高档题与超纲题，经查重后入库。
提供 CLI 命令和每日管线，配合 cron/launchd 实现无人值守运营。

典型用法::

    # 命令行：立即执行一次搜题
    uv run python -m apex_scraper.cli

    # 编程：每日管线
    from apex_scraper.daily_job import run_daily_pipeline
    report = run_daily_pipeline(db, dry_run=True)
"""

from __future__ import annotations

__version__ = "0.1.0"
