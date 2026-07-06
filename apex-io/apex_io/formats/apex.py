"""Apex 原生格式（.apex）—— 完整、可选加密、可用于备份与迁移。

文件是一个 JSON 信封：``{format, version, exported_at, count, encrypted, payload}``。
``payload`` 为题目列表；加密时 ``payload`` 是 AES-256-GCM 加密后的字符串（apex-crypto）。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from apex_crypto import decrypt_string, encrypt_string
from apex_crypto.exceptions import CryptoError

from ..exceptions import DecryptError, ImportError_

FORMAT_NAME = "apex"
FORMAT_VERSION = 1


def export_apex(
    questions: list[dict[str, Any]],
    path: Path | str,
    *,
    exported_at: str,
    encrypt: bool = False,
    key: bytes | None = None,
) -> int:
    """写出 .apex 文件，返回写入字节数。

    Args:
        questions: 已序列化的题目列表。
        path: 输出路径。
        exported_at: 导出时间戳。
        encrypt: 是否加密 payload。
        key: 加密密钥；为 None 时用设备密钥。

    Returns:
        文件字节数。
    """
    if encrypt:
        payload: Any = encrypt_string(json.dumps(questions, ensure_ascii=False), key)
    else:
        payload = questions
    envelope = {
        "format": FORMAT_NAME, "version": FORMAT_VERSION, "exported_at": exported_at,
        "count": len(questions), "encrypted": encrypt, "payload": payload,
    }
    p = Path(path)
    text = json.dumps(envelope, ensure_ascii=False, indent=2)
    p.write_text(text, encoding="utf-8")
    return len(text.encode("utf-8"))


def import_apex(path: Path | str, *, key: bytes | None = None) -> list[dict[str, Any]]:
    """读取 .apex 文件，返回题目列表。

    Args:
        path: 文件路径。
        key: 解密密钥；为 None 时用设备密钥。

    Returns:
        题目列表。

    Raises:
        ImportError_: 文件格式非法。
        DecryptError: 解密失败（密钥不匹配或文件损坏）。
    """
    try:
        envelope = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ImportError_(
            f"无法读取 .apex 文件：{exc}。修复建议：确认文件存在且为合法 Apex 导出。"
        ) from exc
    if not isinstance(envelope, dict) or envelope.get("format") != FORMAT_NAME:
        raise ImportError_("不是合法的 Apex 原生格式文件。修复建议：检查文件来源与格式。")

    payload = envelope.get("payload")
    if envelope.get("encrypted"):
        try:
            payload = json.loads(decrypt_string(str(payload), key))
        except (CryptoError, json.JSONDecodeError) as exc:
            raise DecryptError(
                f"解密 .apex 失败：{exc}。修复建议：确认密钥与导出时一致、文件未损坏。"
            ) from exc
    return list(payload) if isinstance(payload, list) else []
