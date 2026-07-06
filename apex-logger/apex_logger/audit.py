"""API 调用审计。

每次 AI 调用记录一条结构化审计：模型、token、耗时、费用、请求内容摘要。
审计以 JSON Lines 写入独立文件，便于后续查费用、排查问题与做用量分析。
请求内容会先脱敏再截断为摘要，绝不记录完整密钥或答案明文。
"""

from __future__ import annotations

import json
import logging
import os
import threading
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path

from .exceptions import AuditError
from .filters import SensitiveFilter
from .logger import get_logger

_DEFAULT_AUDIT_DIR = Path.home() / ".apex" / "logs"
_SUMMARY_MAX_LEN = 200
# 审计日志保留天数
_AUDIT_RETENTION_DAYS = 90
# 审计日志最大文件大小（字节），超过则轮转
_AUDIT_MAX_BYTES = 10 * 1024 * 1024  # 10MB


@dataclass(slots=True)
class APICallRecord:
    """单次 API 调用的审计记录。"""

    model: str
    tokens_in: int = 0
    tokens_out: int = 0
    reasoning_tokens: int = 0
    cost: float = 0.0
    duration_ms: float = 0.0
    success: bool = True
    request_summary: str = ""
    error: str | None = None
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())

    @property
    def total_tokens(self) -> int:
        return self.tokens_in + self.tokens_out + self.reasoning_tokens


class APIAuditor:
    """API 调用审计器，线程安全地追加写入审计日志。

    Examples:
        >>> import tempfile, pathlib
        >>> auditor = APIAuditor(audit_dir=pathlib.Path(tempfile.mkdtemp()))
        >>> rec = auditor.record(model="deepseek-reasoner", tokens_in=10, tokens_out=5, cost=0.01)
        >>> rec.total_tokens
        15
    """

    def __init__(
        self,
        *,
        audit_dir: Path | None = None,
        logger: logging.Logger | None = None,
    ) -> None:
        self._dir = Path(audit_dir) if audit_dir else _DEFAULT_AUDIT_DIR
        self._dir.mkdir(parents=True, exist_ok=True)
        self._path = self._dir / "api_audit.jsonl"
        self._logger = logger or get_logger("apex.audit")
        self._redactor = SensitiveFilter()
        self._lock = threading.Lock()

    def record(
        self,
        *,
        model: str,
        tokens_in: int = 0,
        tokens_out: int = 0,
        reasoning_tokens: int = 0,
        cost: float = 0.0,
        duration_ms: float = 0.0,
        success: bool = True,
        request_content: str = "",
        error: str | None = None,
    ) -> APICallRecord:
        """记录一次 API 调用审计。

        Args:
            model: 模型名。
            tokens_in/tokens_out/reasoning_tokens: token 统计。
            cost: 本次估算费用（元）。
            duration_ms: 耗时（毫秒）。
            success: 是否成功。
            request_content: 请求内容，会被脱敏并截断为摘要。
            error: 失败时的错误信息。

        Returns:
            写入的 :class:`APICallRecord`。

        Raises:
            AuditError: 审计文件写入失败。
        """
        summary = self._summarize(request_content)
        record = APICallRecord(
            model=model,
            tokens_in=tokens_in,
            tokens_out=tokens_out,
            reasoning_tokens=reasoning_tokens,
            cost=round(cost, 6),
            duration_ms=round(duration_ms, 2),
            success=success,
            request_summary=summary,
            error=self._redactor.redact(error) if error else None,
        )
        self._append(record)
        self._logger.info(
            "API 审计 | %s | in=%d out=%d reason=%d | %.4f元 | %.0fms | %s",
            record.model,
            record.tokens_in,
            record.tokens_out,
            record.reasoning_tokens,
            record.cost,
            record.duration_ms,
            "OK" if record.success else f"FAIL({record.error})",
        )
        return record

    def _summarize(self, content: str) -> str:
        if not content:
            return ""
        redacted = self._redactor.redact(content)
        single_line = " ".join(redacted.split())
        if len(single_line) > _SUMMARY_MAX_LEN:
            return single_line[:_SUMMARY_MAX_LEN] + "…"
        return single_line

    def _append(self, record: APICallRecord) -> None:
        line = json.dumps(asdict(record), ensure_ascii=False)
        try:
            with self._lock:
                # 检查文件大小，超过 10MB 则轮转
                if self._path.exists():
                    size = self._path.stat().st_size
                    if size > _AUDIT_MAX_BYTES:
                        self._rotate_audit_log()
                with self._path.open("a", encoding="utf-8") as handle:
                    handle.write(line + "\n")
                    handle.flush()
                    os.fsync(handle.fileno())
        except OSError as exc:
            raise AuditError(
                f"审计日志写入失败：{exc}。修复建议：检查日志目录权限与磁盘空间。"
            ) from exc

    def _rotate_audit_log(self) -> None:
        """轮转审计日志：删除最旧的，重命名当前为带日期的备份。"""
        import shutil
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        rotated = self._path.with_suffix(f".{timestamp}.jsonl")
        try:
            shutil.move(str(self._path), str(rotated))
            # 清理超过保留天数的旧日志
            cutoff = time.time() - _AUDIT_RETENTION_DAYS * 86400
            for f in self._dir.glob("api_audit.*.jsonl"):
                if f.stat().st_mtime < cutoff:
                    f.unlink()
        except OSError:
            pass  # 轮转失败不影响核心功能

    def read_all(self) -> list[APICallRecord]:
        """读取全部审计记录（用于统计/展示）。"""
        if not self._path.exists():
            return []
        records: list[APICallRecord] = []
        with self._path.open("r", encoding="utf-8") as handle:
            for raw in handle:
                raw = raw.strip()
                if not raw:
                    continue
                try:
                    records.append(APICallRecord(**json.loads(raw)))
                except (json.JSONDecodeError, TypeError):
                    continue  # 跳过损坏行，不影响整体
        return records

    def summary(self) -> dict[str, float | int]:
        """聚合审计统计：总调用数、总 token、总费用、成功率。"""
        records = self.read_all()
        total = len(records)
        if total == 0:
            return {
                "total_calls": 0,
                "total_tokens": 0,
                "total_cost": 0.0,
                "success_rate": 1.0,
            }
        success = sum(1 for r in records if r.success)
        return {
            "total_calls": total,
            "total_tokens": sum(r.total_tokens for r in records),
            "total_cost": round(sum(r.cost for r in records), 6),
            "success_rate": round(success / total, 4),
        }


@dataclass(slots=True)
class _Timer:
    start: float

    def elapsed_ms(self) -> float:
        return (time.perf_counter() - self.start) * 1000


def start_timer() -> _Timer:
    """开始计时，配合审计记录耗时使用。"""
    return _Timer(start=time.perf_counter())
