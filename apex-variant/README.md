# apex-variant

Project Apex 第6批 · 模块 25 —— **高质量变式题多重审核引擎**。

不是简单改数字，而是针对用户出错的**具体易错逻辑**靶向生成题干场景完全不同、考点
同源的异构变式题，真正实现举一反三、吃透考点。

## 设计原则

- **靶向变式**：针对错因生成，不是随机改数
- **场景异构**：题干场景完全不同，考察的易错逻辑同源
- **三重审核**：生成 → SymPy 求解验证 → 打磨，确保每道都是好题
- **去重防废题**：数学等价性校验，不生成换汤不换药的题

## 多智能体闭环

```
R1 出题人 ──→ SymPy 求解器 ──→ R1 打磨官
   ↑                                │
   └────────── 不通过则重生 ─────────┘
```

- **第一重**（出题人）：依据原题 + 错因 + 变式策略生成候选，AI 优先、本地兜底
- **第二重**（求解器）：`SymPySolver` 本地求解验证，有解/自洽/答案不被证伪才通过
- **第三重**（打磨官）：表述与陷阱二次优化

## 快速上手

```python
from apex_variant import VariantGenerator

gen = VariantGenerator(db, client=client)   # client 可为 None → 全程本地兜底
result = gen.generate_variants(question_id, error_type="定义域错误", count=3)

for v, q in zip(result.variants, result.qualities):
    print(v.content, "|", q.grade.value, "相似度", q.similarity_score)

print(result.stats.to_dict())               # 各重通过率
```

异步执行：

```python
job_id = gen.submit_generation_job(question_id, error_type="计算错误", count=3)
```

## 模块结构

| 文件 | 职责 |
|------|------|
| `generator.py` | 总编排 + 入库 + 库管理 + 异步 |
| `error_analyzer.py` | 错因 → 靶向变式类型 |
| `mutant_strategies.py` | 6 类变式策略 + 本地兜底生成器 |
| `multi_agent.py` | 三重审核闭环 + `SymPySolver` |
| `dedup.py` | 文本/结构/答案三路等价去重 |
| `quality_check.py` | 质量评估与分级 |
| `models.py` | 数据模型与枚举 |

## 测试

```bash
uv run pytest apex-variant/tests
```
