# apex-math

Project Apex 的高容错数学判定引擎。SymPy 本地精准校验 + 可注入 AI 逻辑核查双轨。

## 设计原则

- **能本地算的绝不调 AI**：代数/微积分/三角运算 SymPy 100% 兜底，零幻觉。
- **AI 只做逻辑判断**：AI 不做数值计算，只核查推导逻辑（接口可注入 apex-deepseek）。
- **多维交叉校验**：代数化简 + 随机数值 + 特殊值 + 形式归一化，避免假阳性/假阴性。

## 功能

- **表达式解析**：实用的 LaTeX→SymPy 翻译（`\frac`、`\sqrt`、`\sin^2x`、`\pi`、绝对值等），无需 antlr。
- **多维同构校验** `check_equivalence`：返回是否等价、置信度、各维度详情、反例。
- **逐行推导校验** `check_steps`：恒等变形/方程变形/化简链逐行标 ✅❌⚠️。
- **题型分类** `classify`：自动选择 纯SymPy / SymPy+AI / 纯AI 校验策略。
- **错误诊断** `diagnose`：识别遗漏常数、符号错、系数错、定义域等错误类型。
- **AI 证明核查** `check_proof_logic`：可注入 AI 后端，缺省本地启发式核查。
- 代数/微积分/三角运算：`algebra` / `calculus` / `trigonometry`。

## 快速上手

```python
from apex_math import check_equivalence, classify, diagnose, check_steps

check_equivalence("sin(x)**2 + cos(x)**2", "1").is_equivalent   # True (置信度 1.0)
classify("求 f(x)=x^3 的导数").strategy.value                     # '纯SymPy'
diagnose("x**2", "x**2 + C").error_type.value                    # '公式记错'（遗漏 +C）
check_steps(["x^2-5x+6=0", "(x-2)(x-3)=0", "x=2"])               # 逐行报告
```

## 测试

```bash
uv run pytest apex-math/tests
```
