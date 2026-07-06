"""官方资源包格式与签名验证测试。"""

from __future__ import annotations

import zipfile
from pathlib import Path

import pytest

from apex_db import Database
from apex_db.crud import questions
from apex_seed import (
    ResourcePackError,
    ResourcePackSignatureError,
    create_official_pack,
    create_pack,
    generate_keypair,
    import_pack,
    load_pack,
    verify_pack,
)

_NOW = "2026-06-21T00:00:00"
_PAYLOAD = {
    "questions": [{"content": "Q1", "answer": "A1"}],
    "knowledge": [{"name": "函数"}],
    "tags": [{"name": "经典题"}],
    "achievements": [{"name": "百题斩"}],
    "methodology": {"函数": []},
}


def test_create_and_load_pack(tmp_path: Path) -> None:
    path = create_pack(
        tmp_path / "p", name="测试包", version="1.0", created_at=_NOW, payload=_PAYLOAD
    )
    assert path.suffix == ".apexpack"
    pack = load_pack(path)
    assert pack.name == "测试包"
    assert pack.counts()["questions"] == 1
    assert pack.signed is False


def test_unsigned_pack_passes_integrity(tmp_path: Path) -> None:
    path = create_pack(tmp_path / "p", name="x", version="1", created_at=_NOW, payload=_PAYLOAD)
    assert verify_pack(path) is True  # 无需公钥时只校验完整性


def test_signed_pack_verifies(tmp_path: Path) -> None:
    priv, pub = generate_keypair()
    path = create_pack(
        tmp_path / "p", name="官方", version="1", created_at=_NOW,
        payload=_PAYLOAD, private_key=priv,
    )
    pack = load_pack(path)
    assert pack.signed is True
    assert verify_pack(path, trusted_public_key=pub) is True


def test_wrong_key_rejected(tmp_path: Path) -> None:
    priv, _pub = generate_keypair()
    _other_priv, other_pub = generate_keypair()
    path = create_pack(
        tmp_path / "p", name="官方", version="1", created_at=_NOW,
        payload=_PAYLOAD, private_key=priv,
    )
    with pytest.raises(ResourcePackSignatureError):
        verify_pack(path, trusted_public_key=other_pub)


def test_unsigned_but_signature_required(tmp_path: Path) -> None:
    _priv, pub = generate_keypair()
    path = create_pack(tmp_path / "p", name="x", version="1", created_at=_NOW, payload=_PAYLOAD)
    with pytest.raises(ResourcePackSignatureError):
        verify_pack(path, trusted_public_key=pub)


def test_tampered_content_detected(tmp_path: Path) -> None:
    path = create_pack(tmp_path / "p", name="x", version="1", created_at=_NOW, payload=_PAYLOAD)
    # 重写 questions.json，使内容与 manifest 校验和不符
    import io

    buf = io.BytesIO()
    with zipfile.ZipFile(path, "r") as zin:
        names = zin.namelist()
        with zipfile.ZipFile(buf, "w") as zout:
            for name in names:
                data = zin.read(name)
                if name == "questions.json":
                    data = b'[{"content": "HACKED", "answer": "X"}]'
                zout.writestr(name, data)
    path.write_bytes(buf.getvalue())
    with pytest.raises(ResourcePackError):
        load_pack(path)


def test_load_missing_pack(tmp_path: Path) -> None:
    with pytest.raises(ResourcePackError):
        load_pack(tmp_path / "nope.apexpack")


def test_official_pack_roundtrip_and_import(tmp_path: Path, db: Database) -> None:
    priv, pub = generate_keypair()
    path = create_official_pack(tmp_path / "official", version="1.0", created_at=_NOW, private_key=priv)
    # 官方包应能用官方公钥验签
    assert verify_pack(path, trusted_public_key=pub) is True
    counts = import_pack(db, path, trusted_public_key=pub)
    assert counts["questions"] > 0
    assert counts["knowledge"] >= 40
    assert questions.count_all(db) == counts["questions"]


def test_import_pack_rejects_bad_signature(tmp_path: Path, db: Database) -> None:
    priv, _pub = generate_keypair()
    _o, other_pub = generate_keypair()
    path = create_official_pack(tmp_path / "official", version="1.0", created_at=_NOW, private_key=priv)
    with pytest.raises(ResourcePackSignatureError):
        import_pack(db, path, trusted_public_key=other_pub)
