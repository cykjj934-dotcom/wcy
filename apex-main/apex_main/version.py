"""版本管理与数据迁移。

语义化版本（MAJOR.MINOR.PATCH）、版本比较、跨版本数据迁移（迁移前自动备份、失败
自动回滚、迁移日志）、兼容策略与更新检查。
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from apex_logger import get_logger

from .exceptions import InvalidVersionError, MigrationError

_logger = get_logger("apex.main")

# 当前应用版本（第 8 批）。
APP_VERSION = "0.8.0"

_SEMVER = re.compile(r"^(\d+)\.(\d+)\.(\d+)$")


@dataclass(frozen=True, order=True, slots=True)
class Version:
    """语义化版本号。"""

    major: int
    minor: int
    patch: int

    @classmethod
    def parse(cls, text: str) -> "Version":
        """解析 ``MAJOR.MINOR.PATCH`` 字符串。

        Raises:
            InvalidVersionError: 格式非法。

        Examples:
            >>> Version.parse("1.2.3")
            Version(major=1, minor=2, patch=3)
        """
        m = _SEMVER.match((text or "").strip())
        if not m:
            raise InvalidVersionError(
                f"非法版本号：{text!r}。修复建议：使用 MAJOR.MINOR.PATCH（如 1.2.3）。"
            )
        return cls(int(m.group(1)), int(m.group(2)), int(m.group(3)))

    def __str__(self) -> str:
        return f"{self.major}.{self.minor}.{self.patch}"

    def bump_type(self, other: "Version") -> str:
        """从 self 升级到 other 的类型：major/minor/patch/none/downgrade。"""
        if other == self:
            return "none"
        if other < self:
            return "downgrade"
        if other.major != self.major:
            return "major"
        if other.minor != self.minor:
            return "minor"
        return "patch"


def compatibility_strategy(current: str, target: str) -> str:
    """给出从 current 到 target 的升级策略说明。"""
    cur, tgt = Version.parse(current), Version.parse(target)
    bump = cur.bump_type(tgt)
    return {
        "none": "版本一致，无需升级。",
        "downgrade": "目标版本更低，需回滚（数据可能不兼容，回滚前确认）。",
        "patch": "小版本升级：直接升级，数据兼容。",
        "minor": "小版本升级：直接升级，数据兼容。",
        "major": "大版本升级：需数据迁移，已提供回滚方案。",
    }[bump]


def check_update(current: str, latest: str) -> dict[str, Any]:
    """检查是否有更新。

    Returns:
        含 ``available``（是否有更新）、``type``（升级类型）、``strategy``（策略）。
    """
    cur, lat = Version.parse(current), Version.parse(latest)
    bump = cur.bump_type(lat)
    return {
        "current": str(cur), "latest": str(lat),
        "available": lat > cur, "type": bump,
        "strategy": compatibility_strategy(current, latest),
    }


@dataclass(slots=True)
class Migration:
    """一次数据迁移步骤。"""

    from_version: str
    to_version: str
    func: Callable[[Any], None]
    description: str = ""


@dataclass(slots=True)
class MigrationReport:
    """迁移执行报告。"""

    from_version: str
    to_version: str
    applied: list[str] = field(default_factory=list)
    success: bool = True
    rolled_back: bool = False
    error: str = ""
    backup_path: str | None = None


class MigrationRunner:
    """跨版本数据迁移执行器（备份 → 迁移 → 失败回滚）。"""

    def __init__(self) -> None:
        self._migrations: list[Migration] = []

    def register(
        self, from_version: str, to_version: str, func: Callable[[Any], None],
        *, description: str = "",
    ) -> None:
        """注册一条迁移。"""
        Version.parse(from_version)
        Version.parse(to_version)
        self._migrations.append(Migration(from_version, to_version, func, description))

    def plan(self, current: str, target: str) -> list[Migration]:
        """规划从 current 到 target 需依次执行的迁移（逐步迁移）。"""
        cur, tgt = Version.parse(current), Version.parse(target)
        if tgt <= cur:
            return []
        # 从当前版本起，每步找到 from==当前 的迁移，串成路径。
        by_from = {m.from_version: m for m in self._migrations}
        path: list[Migration] = []
        cursor = str(cur)
        seen: set[str] = set()
        while cursor != str(tgt) and cursor in by_from and cursor not in seen:
            seen.add(cursor)
            mig = by_from[cursor]
            path.append(mig)
            cursor = mig.to_version
        return path

    def run(
        self,
        ctx: Any,
        current: str,
        target: str,
        *,
        backup_fn: Callable[[], str] | None = None,
        rollback_fn: Callable[[str], None] | None = None,
    ) -> MigrationReport:
        """执行迁移：先备份，逐步迁移，任一步失败则回滚。

        Args:
            ctx: 传给每个迁移函数的上下文（通常是 Database）。
            current: 当前版本。
            target: 目标版本。
            backup_fn: 迁移前备份回调，返回备份路径（安全网）。
            rollback_fn: 回滚回调，收到备份路径。

        Returns:
            :class:`MigrationReport`。

        Raises:
            MigrationError: 迁移失败且无法回滚。
        """
        path = self.plan(current, target)
        report = MigrationReport(from_version=current, to_version=target)
        if not path:
            return report

        if backup_fn is not None:
            report.backup_path = backup_fn()

        for mig in path:
            try:
                mig.func(ctx)
                report.applied.append(f"{mig.from_version}→{mig.to_version}")
                _logger.info("迁移完成：%s→%s %s", mig.from_version, mig.to_version, mig.description)
            except Exception as exc:  # noqa: BLE001 - 迁移失败统一回滚
                report.success = False
                report.error = f"{mig.from_version}→{mig.to_version}: {exc}"
                _logger.error("迁移失败：%s，尝试回滚", report.error)
                if rollback_fn is not None and report.backup_path is not None:
                    rollback_fn(report.backup_path)
                    report.rolled_back = True
                    return report
                raise MigrationError(
                    f"迁移失败且无回滚方案：{report.error}。修复建议：提供 rollback_fn 或手动恢复备份。"
                ) from exc
        return report
