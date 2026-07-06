"""AES-256-GCM 加解密测试。"""

from __future__ import annotations

import pytest

from apex_crypto import (
    DecryptionError,
    EncryptionError,
    decrypt_bytes,
    decrypt_string,
    derive_key,
    encrypt_bytes,
    encrypt_string,
)


def test_roundtrip_bytes() -> None:
    key = derive_key(fingerprint="test-device")
    data = b"some secret bytes \x00\x01\x02"
    blob = encrypt_bytes(data, key)
    assert decrypt_bytes(blob, key) == data


def test_roundtrip_string() -> None:
    key = derive_key(fingerprint="test-device")
    token = encrypt_string("你好，世界 hello", key)
    assert decrypt_string(token, key) == "你好，世界 hello"


def test_random_iv_makes_ciphertext_unique() -> None:
    key = derive_key(fingerprint="x")
    a = encrypt_string("same", key)
    b = encrypt_string("same", key)
    assert a != b  # 随机 IV
    assert decrypt_string(a, key) == decrypt_string(b, key) == "same"


def test_wrong_key_fails_authentication() -> None:
    key1 = derive_key(fingerprint="device-1")
    key2 = derive_key(fingerprint="device-2")
    blob = encrypt_bytes(b"data", key1)
    with pytest.raises(DecryptionError):
        decrypt_bytes(blob, key2)


def test_tamper_detection() -> None:
    key = derive_key(fingerprint="x")
    blob = bytearray(encrypt_bytes(b"important", key))
    blob[-1] ^= 0xFF  # 篡改最后一个字节（tag）
    with pytest.raises(DecryptionError):
        decrypt_bytes(bytes(blob), key)


def test_associated_data_must_match() -> None:
    key = derive_key(fingerprint="x")
    blob = encrypt_bytes(b"data", key, associated_data=b"ctx-A")
    with pytest.raises(DecryptionError):
        decrypt_bytes(blob, key, associated_data=b"ctx-B")
    assert decrypt_bytes(blob, key, associated_data=b"ctx-A") == b"data"


def test_bad_key_length_encrypt() -> None:
    with pytest.raises(EncryptionError):
        encrypt_bytes(b"x", b"short-key")


def test_bad_key_length_decrypt() -> None:
    with pytest.raises(DecryptionError):
        decrypt_bytes(b"0" * 40, b"short")


def test_corrupt_short_blob() -> None:
    key = derive_key(fingerprint="x")
    with pytest.raises(DecryptionError):
        decrypt_bytes(b"tooshort", key)


def test_decrypt_string_bad_base64() -> None:
    key = derive_key(fingerprint="x")
    with pytest.raises(DecryptionError):
        decrypt_string("!!!not-base64!!!", key)
