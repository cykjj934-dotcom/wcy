---
name: apex-math
description: Project Apex 数学判定引擎。解析 LaTeX/文本表达式、判断两个表达式是否等价（多维校验）、逐行校验解题步骤、分类题型并选校验策略、诊断错误类型、做代数/微积分/三角运算。当任务涉及校验数学答案、判等价、检查推导步骤或符号计算时使用。
---

# apex-math

## 何时使用

- 判断用户答案与标准答案是否等价（如 `sin²x+cos²x` vs `1`）
- 逐行校验解题步骤的正确性
- 判断题型并决定用 SymPy 还是 AI 校验
- 诊断错误类型、做符号运算（化简/求导/积分/解方程）

## 核心 API

| 名称 | 说明 |
|------|------|
| `parse_expression(text)` | LaTeX/文本 → SymPy 表达式 |
| `check_equivalence(a, b)` | 多维同构校验（is_equivalent/confidence/counter_example） |
| `check_steps(steps)` | 逐行推导校验报告 |
| `classify(text)` | 题型分类 + 校验策略 |
| `diagnose(user, correct)` | 错误类型诊断 |
| `check_proof_logic(ctx, steps, ai_client=...)` | AI 证明逻辑核查（可注入后端） |
| `algebra / calculus / trigonometry` | 化简/展开/因式分解/求导/积分/极限/三角 |

## 约束

- 能本地（SymPy）判定的绝不调 AI；AI 仅用于逻辑核查，不做数值计算。
- `check_equivalence` 对纯代数返回置信度 1.0；纯数值证据返回 ~0.97。
- 几何证明/构造法等本地无法判定，`classify` 会标记需 AI；`check_proof_logic` 缺省走本地启发式。
