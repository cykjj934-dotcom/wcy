"""环境完整性校验：确保配置所需目录全部存在且可写。"""

from __future__ import annotations

from pathlib import Path

from .exceptions import EnvironmentError_
from .models import AppConfig


def required_directories(config: AppConfig) -> list[Path]:
    """返回该配置依赖的所有目录（数据库所在目录 + 各功能目录）。"""
    return [
        config.data_dir,
        config.db_path.parent,
        config.backup_dir,
        config.export_dir,
        config.temp_dir,
        config.review_dir,
        config.mindmap_dir,
    ]


def ensure_environment(config: AppConfig) -> None:
    """校验并自动补全运行环境。

    会创建所有缺失目录，并验证目录可写。任意目录无法创建或不可写时
    抛出 :class:`EnvironmentError_`，错误信息包含原因与修复建议。

    Args:
        config: 待校验的应用配置。

    Raises:
        EnvironmentError_: 目录无法创建或不可写。
    """
    for directory in required_directories(config):
        try:
            directory.mkdir(parents=True, exist_ok=True)
        except OSError as exc:  # pragma: no cover - 取决于文件系统状态
            raise EnvironmentError_(
                f"无法创建目录 {directory}：{exc}。\n"
                f"修复建议：检查上级目录权限，或在配置中把 data_dir 指向有写权限的位置。"
            ) from exc

        if not _is_writable(directory):
            raise EnvironmentError_(
                f"目录 {directory} 不可写。\n"
                f"修复建议：执行 `chmod u+w {directory}` 赋予写权限，或更换 data_dir。"
            )


def _is_writable(directory: Path) -> bool:
    """通过写入临时探针文件判断目录是否真正可写。"""
    probe = directory / ".apex_write_probe"
    try:
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        return True
    except OSError:
        return False
