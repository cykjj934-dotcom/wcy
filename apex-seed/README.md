# apex-seed

Project Apex 的种子数据与初始化模块。预置知识点体系、经典题库、系统标签、成就定义、方法论模板，并提供初始化流程与官方资源包格式。开箱即用，第一次打开就有题可做。

## 内容

- **知识点体系**：内置高中数学三级层级树（10 个一级分类 + 二级 + 三级知识点），作为自动归类与知识图谱的基准。
- **经典题库**：覆盖全部分类的精选题，含答案、详细解析，重点题有 2-3 种解法，并带正确的分类/知识点/标签关联。
- **系统标签**：30+ 常用标签（质量/难度/方法/来源/题型/状态），不可删除，可选用。
- **成就定义**：30+ 成就（连胜/题量/分类精通/特殊），含稀有度与奖励 XP。
- **方法论模板**：各章节常用解题方法、适用场景与例题。
- **初始化流程**：检测是否需要初始化，向导式预置数据，可跳过题库导入。
- **资源包格式 `.apexpack`**：ZIP 容器（manifest + 各类数据 JSON），支持 Ed25519 数字签名验证，防止恶意包。

## 快速上手

```python
from apex_db import Database, migrate
from apex_seed import needs_initialization, run_initialization, InitOptions

db = Database("~/.apex/knowledge.db"); db.initialize(); migrate(db)

if needs_initialization(db):
    report = run_initialization(db, InitOptions(grade="高三", goal="冲刺 130"))
    print(report.details)   # {'knowledge': 49, 'tags': 31, 'achievements': 30, ...}
```

## 资源包

```python
from apex_seed import generate_keypair, create_official_pack, import_pack, verify_pack

priv, pub = generate_keypair()                 # 官方持有 priv，分发 pub
create_official_pack("apex-v1.apexpack", version="1.0", created_at="2026-06-21T00:00:00", private_key=priv)

verify_pack("apex-v1.apexpack", trusted_public_key=pub)   # 校验完整性 + 官方签名
import_pack(db, "apex-v1.apexpack", trusted_public_key=pub)
```

## 测试

```bash
uv run pytest apex-seed/tests
```
