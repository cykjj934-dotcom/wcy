"""命令行入口：init / start / doctor / backup / version / migrate。"""

from __future__ import annotations

import argparse
from collections.abc import Sequence

from apex_logger import get_logger

from .app import ApexApp
from .version import APP_VERSION, check_update

_logger = get_logger("apex.main")


def build_parser() -> argparse.ArgumentParser:
    """构建命令行参数解析器。"""
    parser = argparse.ArgumentParser(prog="apex", description="Project Apex 深度学习知识引擎")
    parser.add_argument("--version", action="version", version=f"apex {APP_VERSION}")
    sub = parser.add_subparsers(dest="command")

    sub.add_parser("init", help="初始化应用与数据库")
    sub.add_parser("doctor", help="健康检查（数据库与各子系统）")
    sub.add_parser("version", help="显示版本号")
    p_backup = sub.add_parser("backup", help="立即备份数据库")
    p_backup.add_argument("--note", default="", help="备份备注")
    p_start = sub.add_parser("start", help="启动 Streamlit 界面")
    p_start.add_argument("--port", type=int, default=8501)
    p_check = sub.add_parser("check-update", help="检查更新")
    p_check.add_argument("latest", help="最新版本号")
    return parser


def cmd_version(_args: argparse.Namespace, *, out=print) -> int:
    """显示版本号。"""
    out(f"Project Apex {APP_VERSION}")
    return 0


def cmd_init(_args: argparse.Namespace, *, app: ApexApp | None = None, out=print) -> int:
    """初始化应用。"""
    app = app or ApexApp()
    result = app.initialize()
    out(f"初始化完成：首次运行={result.first_run} schema=v{result.schema_version} "
        f"完整性={'OK' if result.integrity_ok else '异常'}")
    return 0 if result.integrity_ok else 1


def cmd_doctor(_args: argparse.Namespace, *, app: ApexApp | None = None, out=print) -> int:
    """健康检查。"""
    app = app or ApexApp()
    if app.context is None:
        app.initialize()
    status = app.health()
    out(f"健康状态：{'健康' if status.healthy else '异常'} | "
        f"数据库={'OK' if status.database_ok else 'FAIL'} | "
        f"可用模块 {len(status.available_modules)} 个 | 缺失 {status.missing_modules}")
    return 0 if status.healthy else 1


def cmd_backup(args: argparse.Namespace, *, app: ApexApp | None = None, out=print) -> int:
    """立即备份。"""
    from apex_backup import BackupManager

    app = app or ApexApp()
    if app.context is None:
        app.initialize()
    note = getattr(args, "note", "")
    info = BackupManager(app.config.db_path, backup_dir=app.config.backup_dir).create_backup(note=note)
    out(f"备份完成：{info.filename}（{info.size_bytes} 字节）")
    return 0


def cmd_check_update(args: argparse.Namespace, *, out=print) -> int:
    """检查更新。"""
    info = check_update(APP_VERSION, args.latest)
    out(f"当前 {info['current']}，最新 {info['latest']}："
        + ("有更新（" + info["type"] + "）" if info["available"] else "已是最新"))
    out(info["strategy"])
    return 0


# 命令名 → 处理函数。
_COMMANDS = {
    "version": cmd_version,
    "init": cmd_init,
    "doctor": cmd_doctor,
    "backup": cmd_backup,
    "check-update": cmd_check_update,
}


def main(argv: Sequence[str] | None = None) -> int:
    """命令行主入口，返回退出码。"""
    parser = build_parser()
    args = parser.parse_args(argv)
    if not args.command:
        parser.print_help()
        return 0
    if args.command == "start":  # pragma: no cover - 需 streamlit
        ApexApp().launch_ui(port=args.port)
        return 0
    handler = _COMMANDS.get(args.command)
    if handler is None:  # pragma: no cover - argparse 已限制
        parser.print_help()
        return 2
    return handler(args)
