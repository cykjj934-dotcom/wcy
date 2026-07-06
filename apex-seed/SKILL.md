---
name: apex-seed
description: Project Apex 种子数据与初始化。首次运行初始化数据库（预置知识点体系、经典题库、系统标签、成就、方法论）、查询内置数据、创建/校验/导入官方资源包（.apexpack）。当任务涉及初始化空库、加载预置内容或处理官方题库资源包时使用。
---

# apex-seed

## 何时使用

- 首次运行，需要把空数据库填充为「开箱即用」状态
- 查询内置知识点树、预置题、系统标签、成就、方法论
- 创建、校验或导入官方资源包 `.apexpack`

## 核心 API

| 名称 | 说明 |
|------|------|
| `needs_initialization(db)` / `run_initialization(db, options)` | 检测并执行初始化 |
| `seed_knowledge / seed_tags / seed_achievements / seed_questions` | 单独导入某类种子数据 |
| `get_knowledge_tree / get_preset_questions / get_system_tags / get_achievements` | 读取内置数据 |
| `create_pack / create_official_pack` | 打包资源包（可签名） |
| `verify_pack(path, trusted_public_key=...)` | 校验完整性 + 官方签名 |
| `import_pack(db, path, trusted_public_key=...)` | 验证并导入资源包 |

## 约束

- 各 seed 函数按名称去重，幂等；可重复运行不产生重复知识点/标签/成就。
- 资源包导入若提供受信任公钥则强制验签，签名不符抛 `ResourcePackSignatureError`。
- 题目可选择按一级分类导入，或跳过题库后续手动导入。
