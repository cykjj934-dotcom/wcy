"""apex-crypto — Project Apex 加密工具。

AES-256-GCM 字段级加密、设备密钥派生、SHA256 完整性校验与密钥管理。

典型用法::

    from apex_crypto import encrypt_string, decrypt_string
    token = encrypt_string("敏感数据")
    plain = decrypt_string(token)
"""

from __future__ import annotations

from .aes_gcm import decrypt_bytes, decrypt_string, encrypt_bytes, encrypt_string
from .exceptions import (
    CryptoError,
    DecryptionError,
    EncryptionError,
    IntegrityError,
    KeyDerivationError,
    KeyFileError,
)
from .hashing import (
    ensure_sha256,
    sha256_file,
    sha256_hex,
    verify_file_sha256,
    verify_sha256,
)
from .key_derivation import (
    derive_key,
    derive_key_from_password,
    device_fingerprint,
    fingerprint_digest,
)
from .utils import (
    content_id,
    encryption_health_check,
    export_key_file,
    generate_salt,
    generate_token,
    import_key_file,
    make_verification_sample,
    reset_key_marker,
    verify_key,
)

__all__ = [
    "CryptoError",
    "DecryptionError",
    "EncryptionError",
    "IntegrityError",
    "KeyDerivationError",
    "KeyFileError",
    "content_id",
    "decrypt_bytes",
    "decrypt_string",
    "derive_key",
    "derive_key_from_password",
    "device_fingerprint",
    "encrypt_bytes",
    "encrypt_string",
    "encryption_health_check",
    "ensure_sha256",
    "export_key_file",
    "fingerprint_digest",
    "generate_salt",
    "generate_token",
    "import_key_file",
    "make_verification_sample",
    "reset_key_marker",
    "sha256_file",
    "sha256_hex",
    "verify_file_sha256",
    "verify_key",
    "verify_sha256",
]

__version__ = "0.1.0"
