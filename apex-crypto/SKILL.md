---
name: apex-crypto
description: Project Apex 加密工具。加密/解密敏感字符串与文件、设备密钥派生、SHA256 完整性校验、密钥文件导出导入与备份恢复。当任务涉及加密用户隐私数据、计算/校验哈希、或管理加密密钥时使用。
---

# apex-crypto

## 何时使用

- 加密/解密用户隐私数据（答案、笔记、费曼输出、API Key）
- 计算或校验 SHA256（去重、完整性验证）
- 导出/导入设备密钥（换电脑、重装系统时的备份恢复）
- 加密健康检查

## 核心 API

| 函数 | 说明 |
|------|------|
| `encrypt_string / decrypt_string` | 字符串加解密（base64 文本，便于入库） |
| `encrypt_bytes / decrypt_bytes` | 字节级 AES-256-GCM 加解密 |
| `derive_key()` | 从设备指纹派生 256 位密钥 |
| `sha256_hex / sha256_file / verify_sha256` | 哈希与完整性校验 |
| `export_key_file / import_key_file` | 口令保护的 `.apexkey` 密钥备份 |
| `encryption_health_check` | 批量验证密文可解密性 |

## 约束

- 密钥必须 32 字节（AES-256），统一用 `derive_key()` 生成。
- GCM 自带认证：密钥错误或数据被篡改时解密抛 `DecryptionError`，绝不静默。
- 加密失败/解密失败都抛明确异常，不会返回错误数据。
