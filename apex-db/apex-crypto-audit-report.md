# Project Apex 代码审计报告

> 审计范围：`apex-db` 模块 + `apex-crypto` 模块  
> 审计时间：2026-07-16  
> 审计人员：Agnes-2.0-Flash（子代理）

---

## 一、apex-db 模块审计报告

### 1.1 架构概览

| 文件 | 职责 | 行数 |
|------|------|------|
| `database.py` | 连接管理、建表、事务、初始化 | ~400 |
| `models.py` | Dataclass 模型定义 + row→model 转换 | ~350 |
| `migration.py` | Schema 版本迁移 | ~120 |
| `indexes.py` | 索引定义 + FTS5 触发器 | ~60 |
| `repair.py` | 数据库修复/重建 | ~80 |
| `crud/_engine.py` | CRUD 通用引擎 | ~100 |
| `crud/questions.py` | 题目 CRUD | ~80 |
| `crud/solutions.py` | 解法 CRUD | ~60 |
| `crud/attempts.py` | 作答记录 CRUD | ~60 |
| `crud/memory.py` | FSRS 记忆状态 CRUD | ~70 |
| `crud/knowledge.py` | 知识点标签 CRUD | ~80 |
| `crud/knowledge_points.py` | 知识点图谱 CRUD | ~90 |
| `crud/links.py` | 双向链接 CRUD | ~100 |
| `crud/gamify.py` | 游戏化数据 CRUD | ~110 |
| `crud/jobs.py` | 后台任务 CRUD | ~70 |
| `crud/reviews.py` | 复盘总结 CRUD | ~70 |

### 1.2 数据库连接管理

**✅ 优点：**
- v5.9 线程本地连接池设计合理，`_ThreadDB` 为每个线程维护独立连接
- 读写分离架构清晰：写连接带 `RLock` 保护，只读连接使用 `mode=ro` URI
- WAL 模式开启，支持并发读不阻塞写
- `busy_timeout = 5000ms` 防止瞬时锁冲突
- `foreign_keys = ON` 强制外键约束

**⚠️ 问题（中等严重）：**

| # | 问题 | 位置 | 严重度 |
|---|------|------|--------|
| DB-1 | **`check_same_thread=False` 但 `query_one/query_all` 又用 `_write_lock` 串行化**：注释说"单进程单 worker"，但 `_create_conn` 里写连接也设置了 `check_same_thread=False`，这意味着多个线程可能同时调用 `write_conn` 属性。虽然 `query_one/query_all` 用 `RLock` 保护了，但直接访问 `td.write_conn.execute()` 的路径（如 `repair.py` 中的 `_copy_rows`）没有锁保护。 | `database.py:_create_conn` | 中 |
| DB-2 | **`_global_cache` 是模块级字典，多线程环境下读写不加锁**：`_get_thread_db` 虽然用了 `_global_lock`，但 `_global_cache` 在 `Database.__init__` 之后可能被多个线程同时调用 `_ensure_thread_db`，在缓存未命中时写入字典的操作本身不是原子的。 | `database.py:_get_thread_db` | 低 |
| DB-3 | **`set_user_version` 未参数化**：`f"PRAGMA user_version = {int(version)}"` 虽然用了 `int()` 做了类型转换，但如果 `version` 参数被外部恶意传入，理论上可以注入。 | `database.py:set_user_version` | 低 |

**❌ Bug（高严重）：**

| # | 问题 | 位置 | 影响 |
|---|------|------|------|
| DB-BUG-1 | **`gamify.py:add_xp` 中等级计算有整数除法和浮点精度问题**：`level = MAX(1, (total_xp + ?) / 100 + 1)` 使用了 SQL 除法 `/`，在 SQLite 中这是浮点除法。如果 `total_xp` 很大（如 2^31），浮点精度损失可能导致等级计算错误。应该用整数除法 `(total_xp + ?) / 100`（SQLite 的 `/` 对整数是整数除法，但加了 `+1` 后变成了浮点运算）。 | `gamify.py:107` | 中 |
| DB-BUG-2 | **`gamify.py:add_xp` 先 `INSERT OR IGNORE` 再 `UPDATE`，不在同一事务中**：`db.execute("INSERT OR IGNORE...")` 和 `db.transaction()` 是分开的。如果在两者之间有其他操作，可能导致 `id=1` 的行被意外删除后 `UPDATE` 静默失败（rowcount=0）。 | `gamify.py:103-112` | 低 |
| DB-BUG-3 | **`_engine.py:insert` 中列名用了反引号 `` `column` ``，SQLite 反引号不是标准做法**：SQLite 使用双引号 `""` 或方括号 `[]` 作为标识符定界符。反引号在 SQLite 中被解释为按位异或运算符（`` `a` `b` `` = `a XOR b`），虽然单标识符不带空格时反引号会被当作字符串字面量解析，但这是一种危险的编码习惯，在其他数据库上会直接出错。 | `_engine.py:73` | 中 |

### 1.3 事务处理

**✅ 优点：**
- `transaction()` 上下文管理器实现标准（BEGIN → yield → COMMIT/ROLLBACK）
- 迁移事务将版本更新放在同一事务内，失败则整体回滚
- 大部分 CRUD 操作在事务内执行

**⚠️ 问题：**

| # | 问题 | 位置 | 严重度 |
|---|------|------|--------|
| TX-1 | **`query_one`/`query_all` 在 `_write_lock` 内执行读操作**：这意味着读操作也阻塞了写操作。在 WAL 模式下本可以让读操作并发执行，但当前实现所有操作都串行化在写锁内，降低了并发性能。 | `database.py:query_one/query_all` | 低（性能） |
| TX-2 | **`_engine.py` 中的 `update_fields`/`delete_by_id` 各自开启独立事务**：如果一个业务逻辑需要更新多个表（如 `knowledge.py:link_question` 同时更新 `question_knowledge` 和 `knowledge_tags`），调用方需要自己在事务中调用，容易遗漏。 | `_engine.py:update_fields/delete_by_id` | 中 |
| TX-3 | **`memory.py:upsert` 先查询再更新，非原子操作**：如果两个并发调用同时发现记录不存在，都会走 INSERT 路径，可能触发 UNIQUE 约束冲突。 | `memory.py:38-47` | 低 |

### 1.4 迁移逻辑

**✅ 优点：**
- 迁移注册表设计清晰，按版本顺序执行
- 每个迁移函数都是幂等的（检查列是否存在再操作）
- 迁移失败自动回滚，不留下半截 schema
- v4 迁移使用启发式规则纠正题型标注，很有创意

**⚠️ 问题：**

| # | 问题 | 位置 | 严重度 |
|---|------|------|--------|
| MIG-1 | **`MIGRATIONS` 列表中没有 v1 迁移**：如果数据库是从更早的版本（v0）升级上来，`current=0`，第一个迁移目标是 v2，会跳过 v1 的逻辑。虽然当前 v1 可能没有特殊迁移逻辑，但这是一个隐含假设。 | `migration.py:MIGRATIONS` | 低 |
| MIG-2 | **`_v3_question_types` 和 `_v4_reclassify_question_types` 中 `ALTER TABLE ADD COLUMN` 的 `NOT NULL DEFAULT` 在 SQLite 中的兼容性**：SQLite 对 `ALTER TABLE ADD COLUMN ... NOT NULL DEFAULT 'fill'` 的支持依赖于特定版本。在较旧的 SQLite 版本中可能需要额外处理。 | `migration.py:_v3_question_types` | 低 |
| MIG-3 | **迁移函数直接操作 `sqlite3.Connection`，但 `db.transaction()` 返回的也是 Connection**：如果迁移函数内部又调用了 `db.transaction()`，会导致嵌套事务（SAVEPOINT），行为可能不符合预期。 | `migration.py:migrate` | 低 |

### 1.5 CRUD 操作

**✅ 优点：**
- `_engine.py` 通用引擎减少了大量样板代码
- 所有表名/列名都经过 `_validate_identifier` 校验，防止 SQL 注入
- `from_row` 函数正确处理了 SQLite 的 0/1 → Python bool 转换
- 各 CRUD 模块职责清晰，按实体拆分

**⚠️ 问题：**

| # | 问题 | 位置 | 严重度 |
|---|------|------|--------|
| CR-1 | **`_engine.py:list_rows` 中 `order_by` 参数未校验**：`_validate_identifier` 只校验了表名，但没有校验 `order_by` 子句。如果 `order_by` 传入恶意字符串（如 `"id DESC; DROP TABLE questions"`），会导致 SQL 注入。 | `_engine.py:list_rows` | **高** |
| CR-2 | **`_engine.py:count` 中 `where` 参数未校验**：同样存在 SQL 注入风险。 | `_engine.py:count` | **高** |
| CR-3 | **`repair.py:_copy_rows` 中表名未校验**：`f"INSERT OR IGNORE INTO {table}..."` 直接使用循环变量，如果 `target.table_names()` 返回了被污染的表名，会注入 SQL。 | `repair.py:_copy_rows` | 低（表名来自 sqlite_master，可信） |
| CR-4 | **`knowledge.py:knowledge_for_question` 中 `from_row` 是动态导入**：`from ..models import from_row` 放在函数体内而非文件顶部，违反了 Python 的 PEP 8 约定，且每次调用都会执行 import 语句。 | `knowledge.py:76` | 低（风格） |
| CR-5 | **`links.py:create` 抛出 `DatabaseError` 而不是更具体的异常**：自己链到自己的错误应该用自定义异常（如 `ValueError` 或专门的 `SelfLinkError`），`DatabaseError` 太泛。 | `links.py:47` | 低 |

### 1.6 索引与 FTS5

**✅ 优点：**
- 索引覆盖全面，覆盖了常见查询路径
- FTS5 触发器实现了自动同步（ai/ad/au）
- 复合索引（如 `idx_qk_question`）支持高效的多表 JOIN

**⚠️ 问题：**

| # | 问题 | 位置 | 严重度 |
|---|------|------|--------|
| IDX-1 | **FTS5 触发器中 `questions_fts_au` 有两个独立的 `INSERT` 语句**：如果第一个 INSERT 成功但第二个失败，FTS 索引和主表会不一致。应该把它们放在同一个事务中。 | `indexes.py:FTS5 triggers` | 中 |
| IDX-2 | **`idx_memory_due` 索引在 `is_due` 只有 0/1 两个值时收益有限**：低选择性索引在大多数情况下不如直接在查询中过滤 `is_due = 1 AND next_review <= ?`。 | `indexes.py` | 低 |
| IDX-3 | **缺少对 `solutions.order_index` 的索引**：`solutions.py:get_optimal` 按 `order_index` 排序但没有对应索引。 | `indexes.py` | 低 |

### 1.7 模型层

**✅ 优点：**
- 使用 `@dataclass(slots=True)` 节省内存
- `from_row` 函数处理了 bool 类型转换
- `infer_question_type` 启发式推断题型逻辑合理

**⚠️ 问题：**

| # | 问题 | 位置 | 严重度 |
|---|------|------|--------|
| MDL-1 | **`_is_bool_type` 函数对 `from __future__ import annotations` 的处理不完整**：当类型注解是字符串时只检查 `"bool"` 和 `"builtins.bool"`，但如果是 `typing.Literal[True, False]` 或其他布尔变体则无法识别。 | `models.py:_is_bool_type` | 低 |
| MDL-2 | **`FormulaVersion` dataclass 有 `mathml` 和 `sympy_expr` 字段，但建表语句中缺少这两列**：`SCHEMA_STATEMENTS` 中的 `formula_versions` 表没有 `mathml` 和 `sympy_expr` 列。 | `models.py` vs `database.py` | **高** |

---

## 二、apex-crypto 模块审计报告

### 2.1 架构概览

| 文件 | 职责 | 行数 |
|------|------|------|
| `aes_gcm.py` | AES-256-GCM 加密/解密 | ~80 |
| `key_derivation.py` | PBKDF2 密钥派生 + 设备指纹 | ~100 |
| `hashing.py` | SHA256 哈希 + 完整性校验 | ~60 |
| `utils.py` | 密钥文件导入/导出 + 工具函数 | ~150 |
| `exceptions.py` | 自定义异常 | ~25 |

### 2.2 AES-GCM 实现

**✅ 优点：**
- 使用 `cryptography` 库的 `AESGCM`，是业界推荐的 Python 加密库
- 每次加密使用随机 96-bit IV（`secrets.token_bytes(12)`），符合 NIST SP 800-38D 要求
- GCM 模式自带认证标签，能检测密文篡改
- 密钥长度严格校验（必须 32 字节）
- 密文长度预检（`len(blob) < IV_LENGTH + 16`）防止缓冲区溢出

**⚠️ 问题：**

| # | 问题 | 位置 | 严重度 |
|---|------|------|--------|
| AES-1 | **`encrypt_bytes` 返回 `iv || ct`，其中 `ct` 包含了 GCM tag**：`cryptography` 库的 `AESGCM.encrypt()` 返回 `ciphertext || tag`。代码注释说 "iv || ciphertext+tag"，这是正确的，但文档表述可能引起误解。 | `aes_gcm.py:44` | 低（文档） |
| AES-2 | **`associated_data` 参数在 `encrypt_string`/`decrypt_string` 中不可用**：高层 API 没有暴露 AAD 参数，但 AAD 对于绑定上下文信息（如用户 ID、时间戳）到密文非常重要。 | `aes_gcm.py:encrypt_string` | 中 |
| AES-3 | **`decrypt_bytes` 中 `InvalidTag` 异常信息泄露了内部细节**："密钥错误或数据已被篡改" 对攻击者来说提供了有用信息（区分了密钥错误和数据损坏）。更好的做法是统一返回 "解密失败"。 | `aes_gcm.py:79` | 低 |

### 2.3 密钥派生

**✅ 优点：**
- 使用 PBKDF2-HMAC-SHA256，10 万次迭代（OWASP 2024 推荐最低值）
- 设备指纹使用稳定的硬件/系统信息组合
- 提供 `derive_key_from_password` 用于密钥文件保护
- 固定盐 `_APP_SALT` 与应用绑定，防止彩虹表攻击

**⚠️ 问题：**

| # | 问题 | 位置 | 严重度 |
|---|------|------|--------|
| KD-1 | **PBKDF2 迭代次数 100,000 偏低**：OWASP 2024 对 PBKDF2 推荐至少 600,000 次迭代（针对 SHA-256）。100,000 次在现代硬件上约 10-50ms，攻击者可以用 GPU 集群大幅降低破解成本。 | `key_derivation.py:PBKDF2_ITERATIONS` | **高** |
| KD-2 | **设备指纹包含 MAC 地址（`uuid.getnode()`）**：MAC 地址在虚拟机/容器环境中可能不稳定，且在 macOS Sonoma+ 上系统会随机化 MAC。更重要的是，MAC 地址是个人可识别信息（PII），在隐私法规（GDPR/个人信息保护法）下可能需要用户同意。 | `key_derivation.py:device_fingerprint` | 中 |
| KD-3 | **`platform.version()` 在系统重装后会变化**：这意味着用户重装系统后无法派生相同的密钥，导致所有加密数据永久丢失。没有提供密钥恢复机制。 | `key_derivation.py:device_fingerprint` | **高** |
| KD-4 | **固定盐 `_APP_SALT` 硬编码在源代码中**：如果攻击者知道盐值（通常是这样），他们只需要针对这一个盐构建彩虹表。虽然 PBKDF2 本身不依赖盐的秘密性，但更好的做法是在首次使用时生成随机盐并持久化存储。 | `key_derivation.py:_APP_SALT` | 低 |
| KD-5 | **`cache_key_path` 函数定义了但从未被使用**：密钥缓存文件路径定义了但没有实际的缓存/读取逻辑。 | `key_derivation.py:cache_key_path` | 低（死代码） |

### 2.4 哈希算法

**✅ 优点：**
- SHA256 用于完整性校验是合适的选择
- `verify_sha256` 使用 `secrets.compare_digest` 进行常量时间比较，防止时序攻击
- `sha256_file` 流式读取，适合大文件

**⚠️ 问题：**

| # | 问题 | 位置 | 严重度 |
|---|------|------|--------|
| HS-1 | **哈希仅用于完整性校验，未用于密码存储**：`hashing.py` 中的 SHA256 仅用于文件/数据完整性校验，这是正确的用途。但如果将来有人用它来存储用户密码，则严重不足（需要 Argon2/Bcrypt/Scrypt）。目前代码中没有这种用法，但建议在文档中注明"不适用于密码哈希"。 | `hashing.py` | 低（预防性） |

### 2.5 密钥管理

**✅ 优点：**
- 密钥文件导出/导入使用双层加密（设备密钥 → 口令派生密钥 → AES-GCM 加密）
- 验证 token 机制确保导入的密钥正确
- 原子写入（`_atomic_write_text`）防止写入过程中断电导致文件损坏
- `reset_key_marker` 提供密钥重置机制

**⚠️ 问题：**

| # | 问题 | 位置 | 严重度 |
|---|------|------|--------|
| KM-1 | **密钥文件 `.apexkey` 的口令保护迭代次数与设备密钥一致（100,000）**：如果用户设置了弱口令（如 "123456"），10 万次迭代的 PBKDF2 仍然可以在秒级被暴力破解。建议对密钥文件口令使用更高的迭代次数（如 600,000+）或改用 Argon2。 | `utils.py:export_key_file` | **高** |
| KM-2 | **`export_key_file` 中 `device_key` 通过 `derive_key()` 实时派生，不缓存**：每次导出都重新计算 PBKDF2（100,000 次迭代），如果设备指纹采集耗时较长（如查询 MAC 地址），会导致明显的启动延迟。 | `utils.py:export_key_file` | 低（性能） |
| KM-3 | **`reset_key_marker` 只清除了 `device.key` 缓存文件，但没有通知上层加密数据已失效**：如果上层应用不知道密钥已重置，可能会继续尝试用旧密钥解密数据，导致静默失败。 | `utils.py:reset_key_marker` | 中 |
| KM-4 | **密钥文件没有过期机制**：一旦导出，`.apexkey` 文件永久有效。建议增加版本号和过期时间字段。 | `utils.py` | 低 |

---

## 三、跨模块安全风险

| # | 问题 | 涉及模块 | 严重度 |
|---|------|----------|--------|
| SEC-1 | **加密数据未与设备指纹绑定**：`aes_gcm.py` 的 `encrypt_bytes` 没有将设备指纹作为 AAD 绑定到密文。如果设备密钥文件泄露，攻击者可以直接用它解密所有数据，而不需要知道设备指纹。 | apex-crypto | **高** |
| SEC-2 | **没有前向保密（Forward Secrecy）**：设备密钥不变，一旦泄露，所有历史加密数据均可解密。应该定期轮换密钥并重新加密数据。 | apex-crypto | 中 |
| SEC-3 | **数据库中的敏感数据（如用户答案、thought_process）未加密**：`apex_db` 的所有表都没有加密字段。如果数据库文件被窃取，所有明文数据暴露。 | apex-db | 中 |
| SEC-4 | **`_engine.py` 的 `_validate_identifier` 正则允许 `_` 开头**：SQL 标准中标识符可以以下划线开头，但某些数据库（如 SQLite）中 `_` 开头的标识符没有特殊含义，这本身不是安全问题，但如果与其他数据库混用需要注意。 | apex-db | 极低 |

---

## 四、评分

### apex-db 模块：**7.0 / 10**

| 维度 | 评分 | 说明 |
|------|------|------|
| 架构设计 | 8/10 | 分层清晰（database → models → crud），按实体拆分模块 |
| 连接管理 | 7/10 | 线程池 + 读写分离设计合理，但 `check_same_thread=False` 有隐患 |
| 事务处理 | 7/10 | 基本正确，但部分 upsert 非原子 |
| 迁移逻辑 | 8/10 | 幂等迁移、版本管理、自动回滚设计优秀 |
| CRUD 操作 | 6/10 | 通用引擎减少了样板代码，但 `order_by` 和 `where` 参数存在 SQL 注入漏洞 |
| 索引设计 | 8/10 | 覆盖全面，FTS5 集成良好 |
| 代码质量 | 7/10 | 类型注解完善，文档字符串详细，但有死代码和风格问题 |

**主要扣分项：**
- CR-1/CR-2：`order_by` 和 `where` 参数的 SQL 注入漏洞（-1.0）
- DB-BUG-3：反引号标识符问题（-0.5）
- MDL-2：`FormulaVersion` 模型与建表语句不一致（-0.5）

### apex-crypto 模块：**6.5 / 10**

| 维度 | 评分 | 说明 |
|------|------|------|
| AES-GCM 实现 | 8/10 | 正确使用 `cryptography` 库，IV 随机化，认证标签 |
| 密钥派生 | 5/10 | PBKDF2 迭代次数不足，设备指纹不稳定（重装系统丢失数据） |
| 哈希算法 | 8/10 | SHA256 用于完整性校验合适，常量时间比较 |
| 密钥管理 | 6/10 | 双层加密设计合理，但弱口令保护和密钥轮换缺失 |
| 代码质量 | 7/10 | 文档详细，异常层次清晰，但有死代码 |

**主要扣分项：**
- KD-1：PBKDF2 迭代次数 100,000 偏低（-1.5）
- KD-3：`platform.version()` 导致重装系统后数据永久丢失（-1.0）
- KM-1：密钥文件口令保护强度不足（-0.5）
- SEC-1：加密数据未绑定设备指纹（-0.5）

---

## 五、改进建议优先级

### 🔴 紧急（P0 — 立即修复）

1. **`_engine.py`：对 `order_by` 和 `where` 参数添加白名单校验或参数化**
   ```python
   # 方案：只允许 "column ASC/DESC" 格式
   _ORDER_BY_PATTERN = re.compile(r"^[a-zA-Z_][a-zA-Z0-9_]*(\s+(ASC|DESC))?$")
   ```

2. **`key_derivation.py`：将 PBKDF2 迭代次数提升到 600,000**
   ```python
   PBKDF2_ITERATIONS = 600_000  # OWASP 2024 推荐
   ```

3. **`key_derivation.py`：移除 `platform.version()` 或提供密钥恢复机制**
   - 选项 A：移除内核版本，使用更稳定的指纹组合
   - 选项 B：在首次使用时生成随机主密钥并持久化存储，设备指纹仅作为辅助

4. **`models.py`：修复 `FormulaVersion` 与建表语句不一致**
   - 在建表语句中添加 `mathml TEXT` 和 `sympy_expr TEXT` 列

### 🟡 重要（P1 — 本周内修复）

5. **`aes_gcm.py`：在 `encrypt_string`/`decrypt_string` 中暴露 `associated_data` 参数**

6. **`utils.py`：密钥文件口令使用更高迭代次数（≥600,000）或改用 Argon2**

7. **`aes_gcm.py`：将设备指纹作为 AAD 绑定到密文（SEC-1）**

8. **`indexes.py`：FTS5 触发器放在同一事务中（IDX-1）**

9. **`gamify.py`：`add_xp` 的等级计算改用整数运算**

### 🟢 建议（P2 — 后续迭代）

10. 添加密钥轮换机制和前向保密
11. 对数据库中敏感字段使用 apex-crypto 加密
12. 清理死代码（`cache_key_path`）
13. 添加单元测试覆盖迁移路径
14. 考虑从 PBKDF2 迁移到 Argon2id
