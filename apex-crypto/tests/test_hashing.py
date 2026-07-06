"""哈希与完整性校验测试。"""

from __future__ import annotations

from pathlib import Path

import pytest

from apex_crypto import (
    IntegrityError,
    content_id,
    ensure_sha256,
    sha256_file,
    sha256_hex,
    verify_file_sha256,
    verify_sha256,
)


def test_sha256_hex_known_vector() -> None:
    assert sha256_hex("abc") == (
        "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
    )


def test_sha256_hex_bytes_and_str_equivalent() -> None:
    assert sha256_hex("hello") == sha256_hex(b"hello")


def test_verify_sha256() -> None:
    digest = sha256_hex("data")
    assert verify_sha256("data", digest) is True
    assert verify_sha256("data", digest.upper()) is True  # 大小写无关
    assert verify_sha256("tampered", digest) is False


def test_ensure_sha256_raises_on_mismatch() -> None:
    with pytest.raises(IntegrityError):
        ensure_sha256("data", sha256_hex("other"))
    # 匹配时不抛
    ensure_sha256("data", sha256_hex("data"))


def test_sha256_file(tmp_path: Path) -> None:
    f = tmp_path / "x.txt"
    f.write_text("abc", encoding="utf-8")
    assert sha256_file(f) == sha256_hex("abc")
    assert verify_file_sha256(f, sha256_hex("abc")) is True


def test_sha256_file_missing(tmp_path: Path) -> None:
    with pytest.raises(IntegrityError):
        sha256_file(tmp_path / "nope.txt")


def test_content_id_stable_and_short() -> None:
    cid = content_id("same content")
    assert cid == content_id("same content")
    assert len(cid) == 16
    assert cid != content_id("different")
