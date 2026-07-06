"""备份管理器（核心）：创建、列出、删除、重命名、清理、统计。"""

from __future__ import annotations

import json
import os
import shutil
import sqlite3
import tempfile
import time
import uuid
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

from apex_crypto import sha256_hex

from .exceptions import (
    BackupCreateError,
    BackupNotFoundError,
    InsufficientSpaceError,
)
from .models import (
    BACKUP_SUFFIX,
    DB_MEMBER,
    DB_MEMBER_ENC,
    META_MEMBER,
    BackupInfo,
    BackupMetadata,
)
from .verify import read_metadata, verify_backup

CancelCheck = Callable[[], bool]

_DEFAULT_DATA_DIR = Path.home() / ".apex"


class BackupManager:
    """管理某个数据库的全部备份。"""

    def __init__(
        self,
        db_path: Path | str,
        *,
        backup_dir: Path | str | None = None,
        keep_days: int = 30,
        keep_count: int = 10,
        encrypt: bool = False,
        auto_cleanup_on_low_space: bool = True,
        max_retries: int = 3,
    ) -> None:
        """初始化备份管理器。

        Args:
            db_path: 要备份的 SQLite 数据库路径。
            backup_dir: 备份存放目录，缺省 ``<db 所在目录>/backups``。
            keep_days: 保留最近多少天的备份。
            keep_count: 至少保留多少个最新备份（与 keep_days 双重保险）。
            encrypt: 是否加密备份（需要 apex-crypto 设备密钥）。
            auto_cleanup_on_low_space: 空间不足时是否自动清理最旧备份。
            max_retries: 创建失败的重试次数。
        """
        self.db_path = Path(db_path)
        self.backup_dir = (
            Path(backup_dir) if backup_dir else self.db_path.parent / "backups"
        )
        self.backup_dir.mkdir(parents=True, exist_ok=True)
        self.keep_days = keep_days
        self.keep_count = keep_count
        self.encrypt = encrypt
        self.auto_cleanup_on_low_space = auto_cleanup_on_low_space
        self.max_retries = max_retries

    # ---- 创建 ----

    def create_backup(
        self,
        *,
        note: str = "",
        encrypt: bool | None = None,
        cancel_check: CancelCheck | None = None,
        retry_base_delay: float = 0.5,
    ) -> BackupInfo:
        """创建一个原子备份（含校验和、失败重试、空间检查）。

        流程：快照数据库 -> 计算校验和 -> （可选加密）-> 写入临时文件
        -> 校验 -> 原子重命名为最终 .apexbackup。中断不会留下损坏的成品文件。

        Args:
            note: 备份备注。
            encrypt: 覆盖默认加密设置。
            cancel_check: 返回 True 时中止操作（用于批量取消）。
            retry_base_delay: 重试基础间隔（秒），按次递增。

        Returns:
            新备份的 :class:`BackupInfo`。

        Raises:
            BackupCreateError: 多次重试后仍失败。
            InsufficientSpaceError: 空间不足且无法清理。
            BackupCancelledError: 被取消。
        """
        if not self.db_path.exists():
            raise BackupCreateError(
                f"源数据库不存在：{self.db_path}。修复建议：确认数据库路径。"
            )
        use_encrypt = self.encrypt if encrypt is None else encrypt

        last_error: Exception | None = None
        for attempt in range(1, self.max_retries + 1):
            _check_cancel(cancel_check)
            try:
                return self._do_create(note=note, encrypt=use_encrypt, cancel_check=cancel_check)
            except InsufficientSpaceError:
                raise  # 空间问题重试无意义
            except Exception as exc:  # noqa: BLE001 - 汇总后重试
                last_error = exc
                if attempt < self.max_retries:
                    time.sleep(retry_base_delay * attempt)  # 间隔递增
        raise BackupCreateError(
            f"备份创建失败（已重试 {self.max_retries} 次）：{last_error}。\n"
            f"修复建议：检查磁盘空间与目录权限。"
        )

    def _do_create(
        self, *, note: str, encrypt: bool, cancel_check: CancelCheck | None
    ) -> BackupInfo:
        db_bytes = self._snapshot_db()
        checksum = sha256_hex(db_bytes)
        self._ensure_space(needed=len(db_bytes) * 2)
        _check_cancel(cancel_check)

        payload = _encrypt(db_bytes) if encrypt else db_bytes
        member = DB_MEMBER_ENC if encrypt else DB_MEMBER

        meta = BackupMetadata(
            created_at=datetime.now().isoformat(timespec="seconds"),
            schema_version=self._schema_version(),
            checksum_sha256=checksum,
            encrypted=encrypt,
            note=note,
            stats=self._collect_stats(),
        )

        filename = _timestamp_name() + BACKUP_SUFFIX
        final_path = self.backup_dir / filename

        # 原子写：先写临时文件，校验通过后 os.replace。
        fd, tmp_name = tempfile.mkstemp(dir=str(self.backup_dir), suffix=".tmp")
        os.close(fd)
        tmp_path = Path(tmp_name)
        try:
            with zipfile.ZipFile(tmp_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
                zf.writestr(member, payload)
                zf.writestr(META_MEMBER, json.dumps(meta.to_dict(), ensure_ascii=False, indent=2))
            _check_cancel(cancel_check)
            if not verify_backup(tmp_path):
                raise BackupCreateError("新建备份自检未通过（校验和不匹配）。")
            os.replace(tmp_path, final_path)
        finally:
            if tmp_path.exists():
                tmp_path.unlink()

        return self._info_for(final_path, meta)

    def _snapshot_db(self) -> bytes:
        """用 SQLite 在线备份 API 生成一致性快照，返回数据库字节。"""
        tmp = self.backup_dir / f".snapshot-{uuid.uuid4().hex}.db"
        src = sqlite3.connect(str(self.db_path))
        dst = sqlite3.connect(str(tmp))
        try:
            with dst:
                src.backup(dst)
        finally:
            src.close()
            dst.close()
        try:
            return tmp.read_bytes()
        finally:
            if tmp.exists():
                tmp.unlink()

    def _schema_version(self) -> int:
        conn = sqlite3.connect(str(self.db_path))
        try:
            row = conn.execute("PRAGMA user_version").fetchone()
            return int(row[0]) if row else 0
        finally:
            conn.close()

    def _collect_stats(self) -> dict[str, Any]:
        """采集数据量统计（题目数 + 文件大小），写入元数据供恢复预览。"""
        stats: dict[str, Any] = {"db_size_bytes": self.db_path.stat().st_size}
        conn = sqlite3.connect(str(self.db_path))
        try:
            try:
                row = conn.execute("SELECT COUNT(*) FROM questions").fetchone()
                stats["questions"] = int(row[0]) if row else 0
            except sqlite3.Error:
                stats["questions"] = 0
        finally:
            conn.close()
        return stats

    # ---- 列表 / 删除 / 重命名 ----

    def list_backups(self) -> list[BackupInfo]:
        """列出全部备份（按创建时间倒序）。"""
        infos: list[BackupInfo] = []
        for path in self.backup_dir.glob(f"*{BACKUP_SUFFIX}"):
            try:
                meta = read_metadata(path)
            except (zipfile.BadZipFile, KeyError, json.JSONDecodeError, ValueError):
                continue  # 跳过无法解析的损坏文件
            infos.append(self._info_for(path, meta))
        infos.sort(key=lambda i: i.created_at, reverse=True)
        return infos

    def get_backup(self, name_or_path: str | Path) -> BackupInfo:
        """按文件名或路径获取备份信息。"""
        path = self._resolve(name_or_path)
        return self._info_for(path, read_metadata(path))

    def delete_backup(self, name_or_path: str | Path) -> bool:
        """删除一个备份文件。"""
        path = self._resolve(name_or_path)
        path.unlink()
        return True

    def rename_backup(self, name_or_path: str | Path, new_name: str) -> Path:
        """重命名备份文件（自动补 .apexbackup 后缀）。"""
        path = self._resolve(name_or_path)
        if not new_name.endswith(BACKUP_SUFFIX):
            new_name += BACKUP_SUFFIX
        target = self.backup_dir / new_name
        os.replace(path, target)
        return target

    def export_backup(self, name_or_path: str | Path, destination: Path | str) -> Path:
        """把备份复制到其他位置（如 U 盘）。"""
        path = self._resolve(name_or_path)
        dest = Path(destination)
        if dest.is_dir():
            dest = dest / path.name
        shutil.copy2(path, dest)
        return dest

    # ---- 清理 / 空间 ----

    def cleanup(self) -> int:
        """按 keep_days + keep_count 规则清理旧备份，返回删除数量。

        规则：先按时间排序，保留最近 keep_count 个；其余中超过 keep_days
        天的删除。两条规则取并集，确保「至少留 N 个」且「不留太老的」。
        """
        infos = self.list_backups()  # 已按时间倒序
        if not infos:
            return 0
        cutoff = time.time() - self.keep_days * 86400
        removed = 0
        for idx, info in enumerate(infos):
            if idx < self.keep_count:
                continue  # 最近 keep_count 个无条件保留
            if _created_epoch(info) < cutoff:
                Path(info.path).unlink(missing_ok=True)
                removed += 1
        return removed

    def _ensure_space(self, *, needed: int) -> None:
        """确保备份目录所在磁盘有足够空间，不足时按配置清理或报错。"""
        free = shutil.disk_usage(self.backup_dir).free
        if free >= needed:
            return
        if self.auto_cleanup_on_low_space:
            self._delete_oldest_until(needed=needed)
            free = shutil.disk_usage(self.backup_dir).free
            if free >= needed:
                return
        raise InsufficientSpaceError(
            f"磁盘空间不足：需要约 {needed} 字节，仅剩 {free} 字节。\n"
            f"修复建议：清理磁盘空间，或删除部分旧备份。"
        )

    def _delete_oldest_until(self, *, needed: int) -> None:
        infos = sorted(self.list_backups(), key=lambda i: i.created_at)  # 旧->新
        for info in infos:
            if shutil.disk_usage(self.backup_dir).free >= needed:
                return
            Path(info.path).unlink(missing_ok=True)

    # ---- 统计 ----

    def stats(self) -> dict[str, Any]:
        """备份概览：数量、总大小、最新备份时间、下次备份倒计时所需信息。"""
        infos = self.list_backups()
        total_size = sum(i.size_bytes for i in infos)
        return {
            "count": len(infos),
            "total_size_bytes": total_size,
            "latest_at": infos[0].created_at if infos else None,
            "encrypted_count": sum(1 for i in infos if i.encrypted),
        }

    # ---- 内部工具 ----

    def _resolve(self, name_or_path: str | Path) -> Path:
        path = Path(name_or_path)
        if not path.is_absolute() and not path.exists():
            path = self.backup_dir / path.name
        if not path.exists():
            raise BackupNotFoundError(f"找不到备份：{name_or_path}。")
        return path

    def _info_for(self, path: Path, meta: BackupMetadata) -> BackupInfo:
        return BackupInfo(
            path=str(path),
            filename=path.name,
            created_at=meta.created_at,
            size_bytes=path.stat().st_size,
            schema_version=meta.schema_version,
            encrypted=meta.encrypted,
            note=meta.note,
            checksum_sha256=meta.checksum_sha256,
            stats=meta.stats,
        )


def _timestamp_name() -> str:
    return "backup-" + datetime.now().strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:6]


def _created_epoch(info: BackupInfo) -> float:
    try:
        return datetime.fromisoformat(info.created_at).timestamp()
    except ValueError:
        return 0.0


def _check_cancel(cancel_check: CancelCheck | None) -> None:
    from .exceptions import BackupCancelledError

    if cancel_check is not None and cancel_check():
        raise BackupCancelledError("操作已被取消。")


def _encrypt(db_bytes: bytes) -> bytes:
    from apex_crypto import derive_key, encrypt_bytes

    return encrypt_bytes(db_bytes, derive_key())
