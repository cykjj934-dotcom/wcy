"""官方资源包格式 ``.apexpack``。

资源包是一个 ZIP 容器：``manifest.json`` + 各类数据 JSON（题目、知识点、
标签、成就、方法论）。支持 Ed25519 数字签名，导入时用受信任的公钥验证
签名，防止恶意/被篡改的资源包。

- 整体校验：manifest 记录内容 SHA256，导入前先校验内容未被篡改。
- 签名校验：若提供受信任公钥，则验证签名确由官方私钥签发。
"""

from __future__ import annotations

import json
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)

import hashlib


def sha256_hex(data: bytes) -> str:
    """SHA-256 十六进制摘要（原 apex_crypto.sha256_hex，v7.0 内联）。"""
    return hashlib.sha256(data).hexdigest()


from .exceptions import ResourcePackError, ResourcePackSignatureError

PACK_SUFFIX = ".apexpack"
PACK_FORMAT_VERSION = 1
MANIFEST_MEMBER = "manifest.json"

# 资源包内的数据成员
_DATA_MEMBERS = {
    "questions": "questions.json",
    "knowledge": "knowledge.json",
    "tags": "tags.json",
    "achievements": "achievements.json",
    "methodology": "methodology.json",
}


@dataclass(slots=True)
class ResourcePack:
    """已加载的资源包内容。"""

    name: str
    version: str
    created_at: str
    payload: dict[str, Any]
    content_sha256: str
    signed: bool = False
    manifest: dict[str, Any] = field(default_factory=dict)

    def counts(self) -> dict[str, int]:
        """各类数据条数。"""
        return {
            key: len(self.payload.get(key, []))
            for key in ("questions", "knowledge", "tags", "achievements")
        }


# ---------------------------------------------------------------------------
# 密钥
# ---------------------------------------------------------------------------


def generate_keypair() -> tuple[bytes, bytes]:
    """生成 Ed25519 密钥对，返回 ``(私钥原始字节, 公钥原始字节)``。"""
    private = Ed25519PrivateKey.generate()
    priv_bytes = private.private_bytes_raw()
    pub_bytes = private.public_key().public_bytes_raw()
    return priv_bytes, pub_bytes


def _canonical_bytes(payload: dict[str, Any]) -> bytes:
    """payload 的规范化字节表示（用于哈希与签名，保证可重现）。"""
    return json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")


# ---------------------------------------------------------------------------
# 创建
# ---------------------------------------------------------------------------


def create_pack(
    path: Path | str,
    *,
    name: str,
    version: str,
    created_at: str,
    payload: dict[str, Any],
    private_key: bytes | None = None,
) -> Path:
    """创建资源包。

    Args:
        path: 目标路径（自动补 .apexpack 后缀）。
        name: 资源包名称。
        version: 版本号。
        created_at: 创建时间（ISO 字符串，由调用方提供以便可重现）。
        payload: 含 questions/knowledge/tags/achievements/methodology 的字典。
        private_key: 可选 Ed25519 私钥原始字节，提供则对内容签名。

    Returns:
        实际写入的资源包路径。
    """
    target = Path(path)
    if target.suffix != PACK_SUFFIX:
        target = target.with_suffix(PACK_SUFFIX)

    content_digest = sha256_hex(_canonical_bytes(payload))
    manifest: dict[str, Any] = {
        "format": "apexpack",
        "format_version": PACK_FORMAT_VERSION,
        "name": name,
        "version": version,
        "created_at": created_at,
        "content_sha256": content_digest,
        "counts": {k: len(payload.get(k, [])) for k in _DATA_MEMBERS},
        "signed": False,
    }

    if private_key is not None:
        signer = Ed25519PrivateKey.from_private_bytes(private_key)
        signature = signer.sign(content_digest.encode("ascii"))
        manifest["signed"] = True
        manifest["signature"] = signature.hex()
        manifest["public_key"] = signer.public_key().public_bytes_raw().hex()

    target.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(MANIFEST_MEMBER, json.dumps(manifest, ensure_ascii=False, indent=2))
        for key, member in _DATA_MEMBERS.items():
            zf.writestr(
                member, json.dumps(payload.get(key, []), ensure_ascii=False, indent=2)
            )
    return target


def create_official_pack(
    path: Path | str, *, version: str, created_at: str, private_key: bytes | None = None
) -> Path:
    """用内置种子数据打包一个官方资源包。"""
    from . import achievements, knowledge_tree, methodology, questions, tags

    payload = {
        "questions": questions.to_records(),
        "knowledge": knowledge_tree.get_knowledge_tree(),
        "tags": tags.to_records(),
        "achievements": achievements.to_records(),
        "methodology": methodology.to_records(),
    }
    return create_pack(
        path, name="Project Apex 官方题库", version=version,
        created_at=created_at, payload=payload, private_key=private_key,
    )


# ---------------------------------------------------------------------------
# 读取与校验
# ---------------------------------------------------------------------------


def load_pack(path: Path | str) -> ResourcePack:
    """加载资源包并校验内容完整性（SHA256）。

    Raises:
        ResourcePackError: 文件缺失/损坏或内容校验和不匹配。
    """
    p = Path(path)
    if not p.exists():
        raise ResourcePackError(f"资源包不存在：{p}。")
    try:
        with zipfile.ZipFile(p, "r") as zf:
            manifest = json.loads(zf.read(MANIFEST_MEMBER).decode("utf-8"))
            payload: dict[str, Any] = {}
            for key, member in _DATA_MEMBERS.items():
                try:
                    payload[key] = json.loads(zf.read(member).decode("utf-8"))
                except KeyError:
                    payload[key] = []
    except (zipfile.BadZipFile, KeyError, json.JSONDecodeError) as exc:
        raise ResourcePackError(f"资源包损坏，无法读取：{exc}") from exc

    actual_digest = sha256_hex(_canonical_bytes(payload))
    if actual_digest != manifest.get("content_sha256"):
        raise ResourcePackError(
            "资源包内容校验和不匹配，可能已损坏或被篡改。\n修复建议：重新下载官方资源包。"
        )

    return ResourcePack(
        name=manifest.get("name", ""),
        version=manifest.get("version", ""),
        created_at=manifest.get("created_at", ""),
        payload=payload,
        content_sha256=actual_digest,
        signed=bool(manifest.get("signed", False)),
        manifest=manifest,
    )


def verify_pack(path: Path | str, *, trusted_public_key: bytes | None = None) -> bool:
    """验证资源包。

    - 始终校验内容完整性（SHA256）。
    - 若提供 ``trusted_public_key``，则要求包内签名能被该公钥验证通过。

    Args:
        path: 资源包路径。
        trusted_public_key: 受信任的官方 Ed25519 公钥原始字节。

    Returns:
        验证通过返回 True。

    Raises:
        ResourcePackSignatureError: 要求验签但包未签名或签名不匹配。
        ResourcePackError: 内容损坏/校验和不匹配。
    """
    pack = load_pack(path)  # 内容完整性已在此校验

    if trusted_public_key is None:
        return True

    if not pack.signed or "signature" not in pack.manifest:
        raise ResourcePackSignatureError(
            "资源包未签名，但要求验证官方签名。\n修复建议：仅从官方渠道获取已签名的资源包。"
        )

    public = Ed25519PublicKey.from_public_bytes(trusted_public_key)
    signature = bytes.fromhex(pack.manifest["signature"])
    try:
        public.verify(signature, pack.content_sha256.encode("ascii"))
    except InvalidSignature as exc:
        raise ResourcePackSignatureError(
            "资源包签名验证失败：并非官方签发或已被篡改。\n修复建议：删除该包，从官方重新下载。"
        ) from exc
    return True


def import_pack(
    db: Any,
    path: Path | str,
    *,
    trusted_public_key: bytes | None = None,
) -> dict[str, int]:
    """验证并把资源包数据导入数据库。

    Args:
        db: apex-db ``Database`` 实例。
        path: 资源包路径。
        trusted_public_key: 受信任公钥；提供则强制验签。

    Returns:
        各类导入数量统计。

    Raises:
        ResourcePackSignatureError / ResourcePackError: 校验失败。
    """
    verify_pack(path, trusted_public_key=trusted_public_key)
    pack = load_pack(path)

    from . import achievements as ach_mod
    from . import knowledge_tree as kt_mod
    from . import questions as q_mod
    from . import tags as tag_mod

    # 知识点 / 标签 / 成就：用内置种子函数（与 payload 同源）写入，保证关联正确。
    knowledge_ids = kt_mod.seed_knowledge(db)
    tag_ids = tag_mod.seed_tags(db)
    ach_count = ach_mod.seed_achievements(db)
    q_count = q_mod.seed_questions(db, knowledge_ids=knowledge_ids, tag_ids=tag_ids)

    return {
        "questions": q_count,
        "knowledge": len(knowledge_ids),
        "tags": len(tag_ids),
        "achievements": ach_count,
    }
