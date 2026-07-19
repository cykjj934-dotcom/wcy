# Project Apex 数学模块审计报告

> 审计时间：2026-07-16  
> 审计范围：apex-math（14 个 .py 文件）+ apex-math-formula（5 个 .py 文件）  
> 审计重点：SymPy 集成、数学判定逻辑、LaTeX 转换、步骤检查器、边缘情况处理

---

## 一、apex-math 模块分析

### 1.1 模块概况

| 文件 | 行数 | 职责 |
|------|------|------|
| `__init__.py` | ~60 | 包入口，统一导出 |
| `models.py` | ~120 | 数据模型与枚举（ProblemType, StepStatus, ErrorType 等） |
| `parser.py` | ~330 | LaTeX→SymPy 表达式解析器（核心） |
| `equivalence.py` | ~250 | 多维同构校验（代数+数值双轨） |
| `algebra.py` | ~90 | 代数运算（化简/展开/因式分解/解方程） |
| `calculus.py` | ~90 | 微积分运算（求导/积分/极限/泰勒级数） |
| `trigonometry.py` | ~50 | 三角运算（化简/展开/恒等判断） |
| `classifier.py` | ~85 | 题型分类器（关键词规则匹配） |
| `step_checker.py` | ~130 | 逐行推导校验器 |
| `proof_checker.py` | ~100 | AI 证明逻辑核查接口 |
| `error_diagnosis.py` | ~120 | 错误类型智能诊断 |
| `formulas.py` | ~500 | 高中数学公式库（静态字典） |
| `knowledge_points.py` | ~500 | 知识点讲解库（静态字典） |
| `exceptions.py` | ~30 | 自定义异常类 |

### 1.2 SymPy 集成评估

#### ✅ 优点

1. **解析器设计精良**（`parser.py`）
   - 不依赖 `sympy.parsing.latex`（避免 antlr 原生依赖），自研 LaTeX→SymPy 翻译链
   - 覆盖 `\frac`, `\sqrt[n]`, 三角函数幂 `\sin^2`, 对数底数 `\log_b`, 绝对值 `|...|`
   - 正确处理高中场景的特殊约定：`e` 作为离心率符号而非欧拉数，`S/N/O/Q/beta/gamma/zeta` 强制为普通符号
   - `_convert_sqrt` 对奇次根号负数取实根（符合高中教学）

2. **多维等价判定**（`equivalence.py`）
   - 代数化简（5 种策略：simplify/trigsimp/ratsimp/expand/factor）+ 数值采样（12 组随机 + 特殊值）
   - 定义域差异记录机制：`undef1`/`undef2` 标记，公共奇点不算差异
   - 置信度分级：代数证明 1.0 / 数值全通过 0.97 / 均无法确定 0.3
   - 固定随机种子（20260621）保证可重现性

3. **步骤校验器**（`step_checker.py`）
   - 区分恒等变形（`simplify(a-b)==0`）和条件方程（解集比较）
   - 续行语法支持（`=` 开头承接上一行右侧）
   - `_same_solution_set` 用比例法 + `sp.solve` 双重判定方程等价性

4. **错误诊断**（`error_diagnosis.py`）
   - 五层模式匹配：遗漏积分常数 → 符号错误 → 系数倍数错误 → 定义域错误 → 兜底计算错误
   - 对无法代数解析的答案（几何证明等）优雅降级为 AI 核查

#### ⚠️ 风险点

1. **SymPy 化简器的局限性**
   - `sp.simplify()` 并非总能证明 `diff == 0`。对于复杂表达式，即使数学上等价也可能返回非零
   - `equivalence.py` 的 `_algebraic_zero` 虽然尝试了 5 种化简策略，但缺少 `powdenest`, `powsimp`, `radsimp` 等
   - **影响**：可能导致假阴性（等价被判为不等）

2. **数值采样的理论缺陷**
   - 12 组随机采样 + 7 个特殊值（共 ~80+ 个点）无法穷尽多变量函数空间
   - 文档中已诚实标注 0.97 置信度非绝对证明，但上层调用方可能误用
   - 多变量时所有变量代入同一特殊值，采样效率偏低

3. **`_safe_eval` 的虚部检测**
   ```python
   if numeric.is_real is False:
       im = sp.im(numeric)
       if im != 0 and abs(complex(im)) > _TOL:
           return _UNDEFINED
   ```
   - 当 `numeric` 是符号表达式（未完全数值化）时，`is_real` 可能为 `None` 而非 `False`，导致虚部检测跳过
   - 某些 SymPy 版本的 `evalf()` 返回的结果可能仍有未求值的符号成分

### 1.3 数学判定逻辑评估

#### ✅ 优秀之处

1. **分类器策略映射合理**
   - 代数/微积分/三角 → 纯 SymPy（可精确计算）
   - 不等式/应用题 → SymPy+AI（需语义理解）
   - 几何证明/构造/归纳 → 纯 AI（SymPy 无法处理）

2. **证明检查器支持可注入后端**
   - `ProofLogicBackend` Protocol 支持热插拔 AI 客户端
   - 无 AI 后端时退化到本地启发式（归纳法基例检查、反证法矛盾检查）

3. **`_resolve_symbol` 的智能变量选择**
   - 优先 `x`，多变量时要求显式指定，常数表达式报错提示

#### ⚠️ Bug 与逻辑缺陷

1. **【中危】`step_checker.py` 中 `_same_solution_set` 的除零风险**
   ```python
   ratio = sp.simplify(e1 / e2)
   ```
   - 当 `e2` 化简后为 0（即第二步本身就是 `a == a` 的恒等式）时，除法会抛出 `ZeroDivisionError`
   - 虽然被外层 `try/except` 捕获返回 `False`，但异常栈会泄露到日志

2. **【低危】`error_diagnosis.py` 中 `user + correct == 0` 的符号错误检测过于宽泛**
   - 如果 `user = x` 且 `correct = -x`，检测为符号错误是正确的
   - 但如果 `user = x + 1` 且 `correct = -x - 1`，虽然 `user + correct == 0`，但这可能不是单纯的"符号错误"，而是完全不同的解题思路

3. **【中危】`classifier.py` 中关键词匹配的顺序问题**
   - `_RULES` 列表中，`ProblemType.GEOMETRY_PROOF` 和 `ProblemType.INEQUALITY_PROOF` 都匹配"证明"关键词
   - 规则按顺序匹配，如果一道"不等式证明"题目的题干中"证明"出现在"不等式"之前，但几何关键词也出现在文本中，可能误分类
   - 不过代码中对证明类题型做了额外校验（需同时出现证明词+领域词），部分缓解了此问题

4. **【低危】`calculus.py` 中 `_symbol` 函数对无自由符号的表达式的处理**
   ```python
   if not syms:
       return sp.Symbol("x")
   ```
   - 如果用户传入常数表达式（如 `"5"`），自动选 `x` 作为积分/求导变量，但 `5` 对 `x` 求导结果为 0，这可能在语义上误导用户

### 1.4 LaTeX 转换评估

#### ✅ 亮点

1. **`parser.py` 的 LaTeX 翻译链非常完整**
   - 覆盖 `\frac`, `\dfrac`, `\tfrac`
   - `\sqrt[n]` 奇数次根号实根处理
   - `\sin^2 x` → `(sin(x))**2`
   - `\log_b x` 带底数对数
   - 绝对值 `\lvert...\rvert` 和普通 `|...|`
   - `\mathrm`, `\operatorname`, `\text` 包装命令
   - `\left`, `\right` 智能括号去除
   - 中文字符 `＝`、`（`、`）` 兼容

2. **`split_relation` 支持关系运算符拆分**
   - 正确处理 `<=`, `>=` 优先于 `=` 和 `<`, `>`
   - `_find_top_level` 在括号深度为 0 处查找，避免匹配到括号内部的运算符

#### ⚠️ 问题

1. **【中危】`{` → `(` 的粗暴转换**
   ```python
   s = s.replace("{", "(").replace("}", ")")
   ```
   - 这行代码在所有 LaTeX 命令处理后执行，将剩余花括号转为圆括号
   - **问题**：如果 LaTeX 中有 `x^{2}`（上标的大括号），转换后变为 `x^(2)`，这是正确的
   - **但**：如果表达式中有 `\mathrm{abc}`，`\mathrm` 已被 `_convert_command_one_arg` 处理为 `abc`，不会有问题
   - **真正的问题**：嵌套命令如 `\sqrt{\frac{1}{2}}` 中，内层 `\frac` 处理后得到 `(1)/(2)`，外层 `\sqrt` 处理后得到 `sqrt((1)/(2))`，此时 `sqrt` 后面跟的是 `((1)/(2))`，外层 `{` 被替换为 `(` 后变成 `sqrt(((1)/(2)))` —— 多了一层括号，但 SymPy 能正确处理

2. **【低危】`implicit_multiplication_application` 的副作用**
   - 启用了隐式乘法（`2x` → `2*x`），但 `_preprocess_latex` 在 converter 中也做了同样的替换
   - 两个模块的隐式乘法处理逻辑不完全一致，可能导致同一公式在不同模块中解析结果不同

3. **【低危】`\lambda` → `lamda` 的拼写规避**
   - 因为 `lambda` 是 Python 保留字，转为 `lamda` 作为符号名
   - 这导致 `parse_expr("lamda")` 和 `parse_expr(r"\lambda")` 解析为不同符号，可能引起混淆

### 1.5 边缘情况处理

| 场景 | 处理方式 | 评价 |
|------|----------|------|
| 空表达式 | `ParseError` | ✅ 良好 |
| 多变量未指定 | 报错并要求指定 | ✅ 良好 |
| 常数表达式求导/积分 | 自动选 x | ⚠️ 可能误导 |
| 定义域边界点 | 记录但不影响等价判定 | ✅ 合理 |
| 数值巨大（>1e6） | 视为奇点噪声跳过 | ✅ 合理 |
| 双方都无定义 | 跳过不计 | ✅ 正确 |
| 一侧有定义一侧无 | 记录到 details | ✅ 供上层裁决 |
| 无法解析为代数式 | 降级为 AI 核查 | ✅ 优雅降级 |
| 积分常数 C | 特殊识别 | ✅ 实用 |

---

## 二、apex-math-formula 模块分析

### 2.1 模块概况

| 文件 | 行数 | 职责 |
|------|------|------|
| `__init__.py` | ~20 | 包入口 |
| `converter.py` | ~120 | 三格式互转门面（LaTeX/SymPy/MathML） |
| `latex_parser.py` | ~120 | LaTeX→SymPy 解析器 |
| `validator.py` | ~80 | LaTeX 语法校验与标准化 |
| `exceptions.py` | ~20 | 自定义异常 |

### 2.2 SymPy 集成评估

#### ✅ 优点

1. **门面模式清晰**：`FormulaConverter` 提供统一的 `latex_to_sympy`, `sympy_to_latex`, `latex_to_mathml`, `mathml_to_sympy`, `are_equivalent` 五个静态方法
2. **MathML 双向转换**：利用 SymPy 内置的 `mathml()` 和 `parse_mathml()`
3. **异常封装**：所有 SymPy 异常被包装为 `FormulaConvertError`/`FormulaParseError`

#### ⚠️ 问题

1. **【高危】`converter.py` 中 `are_equivalent` 过于简陋**
   ```python
   diff = sp.simplify(expr_a - expr_b)
   return diff == 0
   ```
   - 仅依赖单一 `sp.simplify` 判断等价性
   - 相比 `apex-math` 的 `equivalence.py`（5 种代数化简 + 数值采样），这个方法的准确率明显更低
   - 例如 `sin(x)**2 + cos(x)**2` 和 `1` 可能被 `sp.simplify` 判为不等

2. **【中危】`latex_parser.py` 的预处理策略与 `apex-math/parser.py` 不一致**
   - `converter.py` 依赖的 `latex_parser.py` 使用 `sp.sympify()` 而非 `sp.parse_expr()`
   - `sympify` 的转换能力弱于 `parse_expr`（缺少 `convert_xor`, `implicit_multiplication_application` 等 transformation）
   - 同一公式在两个模块中可能得到不同结果

3. **【低危】`_LATEX_CMD_MAP` 中 `\frac` 映射为空字符串**
   ```python
   r"\frac": "",
   ```
   - `\frac` 被替换为空后，依赖后续的 `}{` → `)/(` 和 `{` → `(` 转换来实现分数
   - 这种间接转换在嵌套分数或复杂表达式中容易出错

### 2.3 LaTeX 转换评估

#### ⚠️ 关键问题

1. **【中危】`_preprocess_latex` 的花括号→圆括号转换过于激进**
   ```python
   s = s.replace("{", "(").replace("}", ")")
   ```
   - 与 `apex-math/parser.py` 相同的问题
   - 在 `latex_parser.py` 中，这个转换发生在 `sympify` 之前，而 `sympify` 对括号的处理方式可能与 `parse_expr` 不同

2. **【低危】缺少对 `\sqrt[n]` 的处理**
   - `_LATEX_CMD_MAP` 中没有 `\sqrt[n]` 的支持
   - 虽然有 `r"\sqrt": "sqrt"`，但 `\sqrt[3]{x}` 会变成 `sqrt[3](x)`，这不是合法的 SymPy 语法
   - 需要用 `real_root(x, 3)` 或 `x**(1/3)`

3. **【低危】缺少对 `\sin^2 x` 等三角函数幂的处理**
   - 没有 `_convert_trig_powers` 类似的逻辑
   - `\sin^2(x)` 会被转为 `sin^2(x)`，`sympify` 可能无法正确解析

### 2.4 校验逻辑评估

1. **`validate_latex` 功能有限**
   - 仅检查花括号配对、空公式、美元符号配对
   - 不检查 LaTeX 命令拼写、不支持的宏、语法结构
   - 对于数学正确性不做任何校验（如除以零、负数开偶次方）

2. **`normalize_latex` 的标准化能力有限**
   - 仅处理空格和少量非标准命令
   - 不统一 `\sin` 与 `sin`、`cos` 与 `Cos` 等大小写差异
   - 不处理 `\times` 与 `\cdot` 的等价替换

---

## 三、跨模块问题

### 3.1 代码重复

| 重复内容 | apex-math | apex-math-formula |
|----------|-----------|-------------------|
| LaTeX→SymPy 解析 | `parser.py`（`latex_to_sympy_str` + `parse_expr`） | `latex_parser.py`（`_preprocess_latex` + `sympify`） |
| 异常类层次 | `exceptions.py`（MathError → ParseError/CalculationError） | `exceptions.py`（FormulaError → FormulaParseError） |
| `e` 作为符号 | 在 `_LOCAL_DICT` 中硬编码 | 在 `locals` 中硬编码 |

**建议**：两个模块的 LaTeX 解析器应统一，避免同一公式在不同模块中得到不同结果。

### 3.2 依赖耦合

- `apex-math-formula/converter.py` 中的 `latex_to_sympy` 和 `sympy_to_latex` 是从 `latex_parser.py` 导入的
- `apex-math` 不依赖 `apex-math-formula`，两者各自维护独立的解析器
- 如果未来需要合并，需要统一解析逻辑

---

## 四、评分

### apex-math 模块：**7.5 / 10**

**评分细则：**

| 维度 | 分数 | 说明 |
|------|------|------|
| SymPy 集成 | 8.5/10 | 解析器设计精良，多维等价判定优秀 |
| 数学判定逻辑 | 7.5/10 | 分类器合理，但 `_same_solution_set` 有除零风险 |
| LaTeX 转换 | 8/10 | 覆盖全面，但 `{`→`(` 转换有隐患 |
| 步骤检查器 | 7/10 | 支持续行和方程等价性检查，但边界情况处理不够健壮 |
| 错误诊断 | 7.5/10 | 五层模式匹配实用，但符号错误检测过于宽泛 |
| 边缘情况 | 7/10 | 定义域差异处理优秀，但常数表达式求导有问题 |
| 代码质量 | 8/10 | 类型注解完整，文档字符串丰富，异常处理规范 |

**主要扣分项：**
- 步骤校验器 `_same_solution_set` 的除零风险（-0.5）
- 数学判定逻辑对 SymPy 化简局限性的应对不足（-0.5）
- 常数表达式自动选变量的误导性（-0.5）
- 代码重复（parser 逻辑分散）（-0.5）

### apex-math-formula 模块：**5.5 / 10**

**评分细则：**

| 维度 | 分数 | 说明 |
|------|------|------|
| SymPy 集成 | 5/10 | 门面模式清晰，但 `are_equivalent` 过于简陋 |
| 数学判定逻辑 | 4/10 | 校验仅检查花括号配对，无数学正确性检查 |
| LaTeX 转换 | 5.5/10 | 覆盖基本场景，但缺少 `\sqrt[n]` 和三角幂支持 |
| 代码质量 | 7/10 | 结构清晰，异常封装规范 |
| 与 apex-math 的一致性 | 3/10 | 两套解析器逻辑不一致，是最大的问题 |

**主要扣分项：**
- 与 apex-math 的解析器不一致，同一公式可能得到不同结果（-2）
- `are_equivalent` 仅用 `sp.simplify`，远不如 apex-math 的多维判定（-1）
- 缺少 `\sqrt[n]` 和 `\sin^n` 等高中常见公式的支持（-0.5）
- 校验功能过于基础（-0.5）

---

## 五、改进建议

### 高优先级

1. **统一 LaTeX 解析器**
   - 将 `apex-math/parser.py` 的 `latex_to_sympy_str` + `parse_expr` 方案作为标准
   - `apex-math-formula/latex_parser.py` 应复用同一解析逻辑，而非使用不同的 `sympify` 方案
   - 消除两个模块之间的解析差异

2. **修复 `_same_solution_set` 的除零风险**
   ```python
   # 在 apex_math/step_checker.py 中
   if e2 == 0:
       return e1 == 0  # 两边都是恒等式
   ratio = sp.simplify(e1 / e2)
   ```

3. **增强 `are_equivalent`（apex-math-formula）**
   - 不应只依赖 `sp.simplify(diff) == 0`
   - 应复用 `apex-math/equivalence.py` 的多维判定逻辑，或至少增加 `trigsimp` 等策略

4. **`latex_parser.py` 补充 `\sqrt[n]` 和三角幂支持**
   - 添加类似 `apex-math/parser.py` 中 `_convert_sqrt` 和 `_convert_trig_powers` 的逻辑

### 中优先级

5. **扩展 `_algebraic_zero` 的化简策略**
   - 增加 `powdenest`, `powsimp`, `radsimp`, `trig_reduce` 等 SymPy 化简器
   - 减少假阴性

6. **修复常数表达式的自动变量选择**
   - 在 `calculus.py` 的 `_symbol` 和 `algebra.py` 的 `_resolve_symbol` 中，对无自由符号的表达式应报错而非自动选 `x`

7. **改进错误诊断的符号错误检测**
   - 符号错误检测应限定在单变量或简单表达式场景
   - 对多变量表达式应降级为通用"计算错误"

8. **增加单元测试覆盖边缘情况**
   - 当前代码缺乏针对边界条件的测试（如 `\sqrt[3]{-8}`, `\sin^2(x)`, 多变量方程等）

### 低优先级

9. **`normalize_latex` 增强**
   - 统一大小写（`\Sin` → `\sin`）
   - 等价命令替换（`\times` ↔ `\cdot`）
   - 支持更多非标准命令

10. **`validate_latex` 增强**
    - 检查 LaTeX 命令拼写
    - 检查 `\frac{num}{den}` 的参数数量
    - 可选：尝试解析并检查数学合法性（如分母为零）

11. **文档补充**
    - 在 `equivalence.py` 的文档中增加"何时使用 0.97 置信度结论"的注意事项
    - 在 `step_checker.py` 中增加续行语法的示例

---

## 六、总结

**apex-math** 是一个设计精良的数学判定引擎，SymPy 集成深入，多维等价判定和错误诊断逻辑成熟。主要风险在于步骤校验器的除零问题和与 apex-math-formula 的解析器不一致。

**apex-math-formula** 作为一个轻量级公式转换模块，门面模式清晰，但解析能力弱于 apex-math 的 parser，且 `are_equivalent` 过于简陋。最严重的问题是它与 apex-math 维护了两套不一致的 LaTeX 解析器，同一公式可能得到不同结果。

**建议优先解决两个模块的解析器统一问题**，这将消除最大的潜在 bug 来源。
