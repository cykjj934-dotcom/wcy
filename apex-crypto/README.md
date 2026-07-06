# apex-crypto

Project Apex 的加密工具模块。AES-256-GCM 字段级加密 + 设备密钥派生 + 密钥管理 + 完整性校验。

## 方案说明

不使用 SQLCipher（需要编译原生库，跨平台部署复杂），改为**字段级 AES-256-GCM 加密**：

- 敏感字段（用户答案、笔记、费曼输出、API Key）加密存储，非敏感字段明文，兼顾性能与安全。
- GCM 模式自带认证标签，能检测数据是否被篡改。
- 每次加密使用随机 96-bit IV，相同明文密文不同。

## 设备密钥

密钥基于设备指纹（主机名/平台/用户/MAC）经 PBKDF2-HMAC-SHA256（10 万次迭代）派生，
正常使用无需记忆密码。换设备时通过口令保护的 `.apexkey` 文件导入恢复。

## 快速上手

```python
from apex_crypto import encrypt_string, decrypt_string, export_key_file, import_key_file, derive_key

token = encrypt_string("敏感数据")            # 用设备密钥加密
plain = decrypt_string(token)                # 解密

# 备份密钥（换电脑时用）
key = derive_key()
export_key_file("~/my-backup.apexkey", password="备份密码", key=key)
restored = import_key_file("~/my-backup.apexkey", password="备份密码")
```

## 测试

```bash
uv run pytest apex-crypto/tests
```
