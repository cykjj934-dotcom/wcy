"""数据安全：危险操作二次确认、操作日志、完整性校验。"""

from __future__ import annotations

import json
from pathlib import Path

from apex_crypto import generate_token
from apex_db import Database
from apex_db.crud import _engine as E
from apex_db.crud import reviews as reviews_crud
from apex_logger import get_logger

from .exceptions import ConfirmationRequiredError
from .models import OperationLogEntry, OperationType

_logger = get_logger("apex.backup_ui")

_OPLOG_KEY = "backup_ui:oplog"
_OPLOG_CAP = 200


class OperationGuard:
    """危险操作的二次确认令牌发放与核销（一次性）。"""

    def __init__(self) -> None:
        self._issued: set[str] = set()

    def issue(self, operation: OperationType) -> str:
        """发放一个针对某操作的确认令牌。"""
        token = f"{operation.value}:{generate_token(8)}"
        self._issued.add(token)
        return token

    def consume(self, token: str | None, operation: OperationType) -> bool:
        """核销令牌（一次性、需与操作匹配），成功返回 True。"""
        if token and token in self._issued and token.startswith(f"{operation.value}:"):
            self._issued.discard(token)
            return True
        return False

    def require(self, token: str | None, operation: OperationType) -> None:
        """要求有效确认令牌，否则抛出。

        Raises:
            ConfirmationRequiredError: 令牌缺失或不匹配。
        """
        if not self.consume(token, operation):
            raise ConfirmationRequiredError(
                f"危险操作「{operation.value}」需要二次确认。"
                f"修复建议：先调用 guard.issue(OperationType.{operation.name}) 取得令牌再传入。"
            )


def integrity_check(backup_path: Path | str) -> bool:
    """校验备份完整性（SHA256），损坏或不可读返回 False。"""
    from apex_backup import verify_backup

    try:
        return bool(verify_backup(backup_path))
    except Exception:  # noqa: BLE001 - 任何异常都视为校验未通过
        return False


def log_operation(
    db: Database, operation: OperationType, target: str, *, success: bool = True, detail: str = ""
) -> OperationLogEntry:
    """记录一条操作日志（存 system_config，附带写入审计日志）。"""
    entry = OperationLogEntry(
        timestamp=E.now_iso(), operation=operation.value, target=target,
        success=success, detail=detail,
    )
    log = _load_log(db)
    log.append(entry.to_dict())
    log = log[-_OPLOG_CAP:]
    reviews_crud.set_config(db, _OPLOG_KEY, json.dumps(log, ensure_ascii=False))
    _logger.info("备份操作：%s %s success=%s %s", operation.value, target, success, detail)
    return entry


def get_operation_log(db: Database, *, limit: int = 50) -> list[OperationLogEntry]:
    """读取操作日志（最近在前）。"""
    entries = [OperationLogEntry.from_dict(d) for d in _load_log(db)]
    entries.reverse()
    return entries[:limit]


def _load_log(db: Database) -> list[dict]:
    raw = reviews_crud.get_config(db, _OPLOG_KEY)
    if not raw:
        return []
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return []
    return data if isinstance(data, list) else []
