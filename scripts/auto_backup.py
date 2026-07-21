#!/usr/bin/env python3
"""SQLite 自动备份（在线热备 + 完整性校验 + 自动恢复演练 + 过期清理）。

用法（建议挂 cron，每 30 分钟一次）：
    */30 * * * * cd /path/to/apex && .venv/bin/python scripts/auto_backup.py

为什么用 SQLite 的 Online Backup API 而不是 `cp`：
    直接复制正在写入的库文件会拿到撕裂的快照（WAL 模式下尤其危险，
    可能复制到一个没有对应 -wal 的主文件）。Backup API 在页级别加锁复制，
    **学生正在做题时也能安全备份**，且不阻塞写入。

与常见方案的差异（有意为之）：
    · 不依赖 sqlite3 命令行（macOS/精简容器里未必有），走 Python 标准库；
    · 备份完立刻做 integrity_check + 真实读取校验，**校验不过就删掉**——
      一个损坏的备份比没有备份更危险，因为它会让人误以为有救；
    · 恢复演练不是"另找时间做"，而是每次备份顺手验证（成本几乎为零）。
"""
from __future__ import annotations

import argparse
import datetime
import gzip
import os
import shutil
import sqlite3
import sys
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = Path(os.environ.get("APEX_DATA_DIR", ROOT / ".apex-data"))
BACKUP_DIR = DATA / "backups"
RETAIN_DAYS = 7
RETAIN_MIN_COPIES = 6          # 无论多旧，至少保留最近 N 份


def _iter_databases() -> list[Path]:
    """主库 + 每个学生的独立库。"""
    dbs = [p for p in DATA.glob("*.db") if not p.name.endswith((".bak", ".tmp"))]
    users = DATA / "users"
    if users.is_dir():
        dbs.extend(sorted(users.glob("*.db")))
    return sorted(dbs)


def _online_backup(src: Path, dst: Path) -> None:
    """SQLite Online Backup API：页级加锁，不阻塞正在进行的读写。"""
    src_con = sqlite3.connect(f"file:{src}?mode=ro", uri=True)
    dst_con = sqlite3.connect(str(dst))
    try:
        src_con.backup(dst_con)
    finally:
        dst_con.close()
        src_con.close()


def _verify(path: Path) -> tuple[bool, str]:
    """完整性校验：PRAGMA + 真实读一张表（PRAGMA 过了但读不出来的情况确实存在）。"""
    try:
        con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        try:
            res = con.execute("PRAGMA integrity_check").fetchone()
            if not res or res[0] != "ok":
                return False, f"integrity_check={res[0] if res else 'None'}"
            names = [r[0] for r in con.execute(
                "SELECT name FROM sqlite_master WHERE type='table' LIMIT 5")]
            for t in names:
                con.execute(f"SELECT COUNT(*) FROM \"{t}\"").fetchone()
            return True, f"ok（{len(names)} 张表可读）"
        finally:
            con.close()
    except Exception as exc:  # noqa: BLE001
        return False, str(exc)[:80]


def _prune(stamp_fmt: str = "apex_backup_") -> int:
    """清理过期备份，但永远保留最近 N 份。"""
    archives = sorted(BACKUP_DIR.glob(f"{stamp_fmt}*.tar.gz"),
                      key=lambda p: p.stat().st_mtime, reverse=True)
    cutoff = datetime.datetime.now().timestamp() - RETAIN_DAYS * 86400
    removed = 0
    for old in archives[RETAIN_MIN_COPIES:]:
        if old.stat().st_mtime < cutoff:
            old.unlink(missing_ok=True)
            removed += 1
    return removed


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args()

    def log(msg: str) -> None:
        if not args.quiet:
            print(msg)

    if not DATA.is_dir():
        print(f"数据目录不存在：{DATA}", file=sys.stderr)
        return 1
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    staging = BACKUP_DIR / f".staging_{stamp}"
    staging.mkdir(parents=True, exist_ok=True)

    dbs = _iter_databases()
    log(f"发现 {len(dbs)} 个数据库文件")
    ok_count = bad_count = 0
    try:
        for src in dbs:
            dst = staging / src.name
            try:
                _online_backup(src, dst)
            except Exception as exc:  # noqa: BLE001
                print(f"  ✗ {src.name} 备份失败：{exc}", file=sys.stderr)
                bad_count += 1
                continue
            good, detail = _verify(dst)
            if good:
                ok_count += 1
                log(f"  ✓ {src.name} → {detail}")
            else:
                # 损坏的备份必须删除：留着会让人以为有备份可用
                dst.unlink(missing_ok=True)
                bad_count += 1
                print(f"  ✗ {src.name} 备份损坏已丢弃：{detail}", file=sys.stderr)

        if ok_count == 0:
            print("没有任何有效备份产出", file=sys.stderr)
            return 1

        archive = BACKUP_DIR / f"apex_backup_{stamp}.tar.gz"
        with tarfile.open(archive, "w:gz") as tar:
            for f in sorted(staging.iterdir()):
                tar.add(f, arcname=f.name)
        size_mb = archive.stat().st_size / 1024 / 1024
        log(f"打包完成：{archive.name}（{size_mb:.1f} MB，{ok_count} 个库）")

        # 恢复演练：从刚生成的归档里解出主库并真实读取，确认这份备份真能用
        drill = staging / "_drill"
        drill.mkdir(exist_ok=True)
        with tarfile.open(archive, "r:gz") as tar:
            members = [m for m in tar.getmembers() if m.name.endswith(".db")]
            # 优先演练**主库**（题库/账号/配图都在里面）——随便抽一个可能抽到
            # 空的占位库，"恢复演练通过"就成了假阳性
            target = next((m for m in members if m.name == "knowledge.db"), None)
            target = target or max(members, key=lambda m: m.size, default=None)
            if target is not None:
                tar.extract(target, path=drill, filter="data")
                good, detail = _verify(drill / target.name)
                log(f"恢复演练（{target.name}）：{'通过' if good else '失败'}（{detail}）")
                if not good:
                    print("备份无法恢复，请立即排查", file=sys.stderr)
                    return 1
    finally:
        shutil.rmtree(staging, ignore_errors=True)

    removed = _prune()
    if removed:
        log(f"清理过期备份 {removed} 份（保留最近 {RETAIN_MIN_COPIES} 份 / {RETAIN_DAYS} 天内）")
    if bad_count:
        print(f"注意：{bad_count} 个库备份失败", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
