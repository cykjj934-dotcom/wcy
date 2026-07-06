"""设备密钥派生与密钥管理测试。"""

from __future__ import annotations

from pathlib import Path

import pytest

from apex_crypto import (
    KeyDerivationError,
    KeyFileError,
    decrypt_string,
    derive_key,
    derive_key_from_password,
    device_fingerprint,
    encrypt_string,
    encryption_health_check,
    export_key_file,
    fingerprint_digest,
    import_key_file,
    make_verification_sample,
    reset_key_marker,
    verify_key,
)


def test_derive_key_length_and_determinism() -> None:
    k1 = derive_key(fingerprint="stable-device")
    k2 = derive_key(fingerprint="stable-device")
    assert len(k1) == 32
    assert k1 == k2  # 相同指纹 -> 相同密钥


def test_different_fingerprint_different_key() -> None:
    assert derive_key(fingerprint="a") != derive_key(fingerprint="b")


def test_device_fingerprint_nonempty() -> None:
    assert device_fingerprint()
    # 摘要稳定且为 64 位十六进制
    digest = fingerprint_digest()
    assert len(digest) == 64


def test_derive_from_password() -> None:
    salt = b"0123456789abcdef"
    k1 = derive_key_from_password("hunter2", salt)
    k2 = derive_key_from_password("hunter2", salt)
    assert k1 == k2 and len(k1) == 32
    assert derive_key_from_password("other", salt) != k1


def test_password_empty_rejected() -> None:
    with pytest.raises(KeyDerivationError):
        derive_key_from_password("", b"salt")


def test_export_and_import_key_file(tmp_path: Path) -> None:
    device_key = derive_key(fingerprint="my-laptop")
    path = export_key_file(tmp_path / "backup", "backup-pass", key=device_key)
    assert path.suffix == ".apexkey"
    restored = import_key_file(path, "backup-pass")
    assert restored == device_key


def test_import_wrong_password(tmp_path: Path) -> None:
    path = export_key_file(tmp_path / "backup", "correct", key=derive_key(fingerprint="z"))
    with pytest.raises(KeyFileError):
        import_key_file(path, "wrong-password")


def test_import_missing_file(tmp_path: Path) -> None:
    with pytest.raises(KeyFileError):
        import_key_file(tmp_path / "missing.apexkey", "x")


def test_export_empty_password_rejected(tmp_path: Path) -> None:
    with pytest.raises(KeyFileError):
        export_key_file(tmp_path / "b", "", key=derive_key(fingerprint="z"))


def test_verify_key() -> None:
    key = derive_key(fingerprint="device")
    sample = encrypt_string("payload", key)
    assert verify_key(key, sample) is True
    assert verify_key(derive_key(fingerprint="other"), sample) is False


def test_encryption_health_check() -> None:
    key = derive_key(fingerprint="device")
    samples = {
        "answer": encrypt_string("42", key),
        "note": encrypt_string("hello", key),
    }
    health = encryption_health_check(samples, key=key)
    assert all(health.values())
    # 用错误密钥则全部失败
    bad = encryption_health_check(samples, key=derive_key(fingerprint="bad"))
    assert not any(bad.values())


def test_make_verification_sample_roundtrip() -> None:
    key = derive_key(fingerprint="device")
    sample = make_verification_sample(key)
    assert verify_key(key, sample)
    assert decrypt_string(sample, key)  # 不抛异常


def test_reset_key_marker(tmp_path: Path) -> None:
    (tmp_path / "device.key").write_bytes(b"cached")
    marker = reset_key_marker(tmp_path)
    assert marker.exists()
    assert not (tmp_path / "device.key").exists()
