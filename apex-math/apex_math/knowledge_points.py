"""知识点讲解模块 - 高中数学知识点详解。

包含每个知识点的：
- 定义和概念
- 核心公式
- 典型例题
- 易错点
- 解题技巧
"""

from __future__ import annotations

from typing import Any


# 知识点数据库
KNOWLEDGE_POINTS = {
    # ─── 函数与导数 ────────────────────────────────────────────────
    "function_basics": {
        "id": "function_basics",
        "name": "函数的概念与表示",
        "category": "函数与导数",
        "difficulty": 1,
        "icon": "📊",
        "summary": "函数是高中数学的核心概念，描述两个变量之间的对应关系。",
        "content": {
            "definition": "设A、B是非空的数集，如果按照某种确定的对应关系f，使对于集合A中的任意一个数x，在集合B中都有唯一确定的数f(x)和它对应，那么就称f: A→B为从集合A到集合B的一个函数。",
            "key_points": [
                "定义域：自变量x的取值范围",
                "值域：函数值y的取值范围",
                "对应关系：函数的核心，决定了x如何映射到y",
                "函数三要素：定义域、值域、对应关系",
            ],
            "representations": [
                "解析法：用数学表达式表示，如 f(x) = x²",
                "列表法：用表格表示",
                "图像法：用坐标系中的图像表示",
            ],
            "common_domains": [
                "分式：分母不为零",
                "偶次根式：被开方数非负",
                "对数：真数大于零",
                "正切函数：角不等于 kπ + π/2",
                "零次幂：底数不为零",
            ],
            "examples": [
                {
                    "title": "求函数定义域",
                    "problem": "求函数 f(x) = √(x-1) + 1/(x-2) 的定义域。",
                    "solution": "要使函数有意义，需要满足：\n1. x - 1 ≥ 0 ⇒ x ≥ 1\n2. x - 2 ≠ 0 ⇒ x ≠ 2\n\n所以定义域为 [1, 2) ∪ (2, +∞)",
                    "difficulty": 1,
                },
            ],
            "common_mistakes": [
                "忽略定义域的限制条件",
                "求值域时不考虑定义域",
                "认为两个函数只要表达式相同就是同一函数",
            ],
            "tips": [
                "求定义域时，先列出所有限制条件，再取交集",
                "判断同一函数，必须定义域和对应关系都相同",
                "实际问题中，定义域还要考虑实际意义",
            ],
        },
        "related_knowledge": ["function_properties", "function_operations"],
    },

    "function_properties": {
        "id": "function_properties",
        "name": "函数的基本性质",
        "category": "函数与导数",
        "difficulty": 2,
        "icon": "📈",
        "summary": "函数的单调性、奇偶性、周期性是研究函数的重要工具。",
        "content": {
            "monotonicity": {
                "definition": "设函数f(x)的定义域为I，区间D⊆I。如果对于D内的任意两个自变量x₁, x₂，当x₁ < x₂时，都有f(x₁) < f(x₂)，那么就说函数f(x)在区间D上是增函数。",
                "key_points": [
                    "单调性是局部性质，要指明区间",
                    "证明单调性常用定义法或导数法",
                    "增函数+增函数=增函数",
                    "复合函数：同增异减",
                ],
            },
            "odd_even": {
                "definition": "如果对于函数f(x)的定义域内任意一个x，都有f(-x) = f(x)，那么函数f(x)就叫做偶函数。如果都有f(-x) = -f(x)，就叫做奇函数。",
                "key_points": [
                    "奇偶函数的定义域关于原点对称（必要条件）",
                    "奇函数图像关于原点对称",
                    "偶函数图像关于y轴对称",
                    "奇±奇=奇，偶±偶=偶，奇×奇=偶，奇×偶=奇",
                ],
            },
            "periodicity": {
                "definition": "对于函数f(x)，如果存在一个非零常数T，使得当x取定义域内的每一个值时，f(x+T) = f(x)都成立，那么就把函数y = f(x)叫做周期函数。",
                "key_points": [
                    "周期不唯一，若T是周期，则nT也是周期",
                    "最小正周期是所有周期中最小的正数",
                    "f(x+a) = f(x-a) ⇒ 周期为2a",
                    "f(x+a) = -f(x) ⇒ 周期为2a",
                ],
            },
            "examples": [
                {
                    "title": "判断函数奇偶性",
                    "problem": "判断函数 f(x) = x³ + x 的奇偶性。",
                    "solution": "定义域：R，关于原点对称。\n\nf(-x) = (-x)³ + (-x) = -x³ - x = -(x³ + x) = -f(x)\n\n所以 f(x) 是奇函数。",
                    "difficulty": 1,
                },
                {
                    "title": "利用单调性比较大小",
                    "problem": "已知 f(x) 在 R 上是增函数，比较 f(a²+1) 与 f(a) 的大小。",
                    "solution": "因为 a² + 1 - a = a² - a + 1 = (a - 1/2)² + 3/4 > 0\n所以 a² + 1 > a\n\n又因为 f(x) 是增函数，所以 f(a²+1) > f(a)",
                    "difficulty": 2,
                },
            ],
            "common_mistakes": [
                "判断奇偶性时忘记先看定义域是否关于原点对称",
                "把单调性理解为整个定义域上的性质",
                "周期函数一定有最小正周期（错误，如常函数）",
            ],
            "tips": [
                "判断奇偶性三步：定义域→对称→计算f(-x)",
                "抽象函数单调性常用定义法证明",
                "奇偶性+周期性可以推出更多性质",
            ],
        },
        "related_knowledge": ["function_basics", "derivative_applications"],
    },

    "derivative_basics": {
        "id": "derivative_basics",
        "name": "导数的概念与运算",
        "category": "函数与导数",
        "difficulty": 3,
        "icon": "📐",
        "summary": "导数是函数的瞬时变化率，是研究函数性质的强大工具。",
        "content": {
            "definition": "函数y = f(x)在x = x₀处的导数：\nf'(x₀) = lim(Δx→0) [f(x₀+Δx) - f(x₀)] / Δx",
            "geometric_meaning": "函数在某点的导数等于该点切线的斜率。",
            "physical_meaning": "位移对时间的导数是速度，速度对时间的导数是加速度。",
            "basic_formulas": [
                "(C)' = 0",
                "(xⁿ)' = nxⁿ⁻¹",
                "(eˣ)' = eˣ",
                "(aˣ)' = aˣ ln a",
                "(ln x)' = 1/x",
                "(logₐx)' = 1/(x ln a)",
                "(sin x)' = cos x",
                "(cos x)' = -sin x",
            ],
            "operation_rules": [
                "(u ± v)' = u' ± v'",
                "(uv)' = u'v + uv'",
                "(u/v)' = (u'v - uv') / v²",
                "复合函数：y'_x = y'_u · u'_x（链式法则）",
            ],
            "examples": [
                {
                    "title": "求导数",
                    "problem": "求函数 f(x) = x³ - 2x² + 3x - 1 的导数。",
                    "solution": "f'(x) = (x³)' - (2x²)' + (3x)' - (1)'\n     = 3x² - 4x + 3 - 0\n     = 3x² - 4x + 3",
                    "difficulty": 1,
                },
                {
                    "title": "求切线方程",
                    "problem": "求曲线 y = x² 在点 (1, 1) 处的切线方程。",
                    "solution": "y' = 2x\n在 x = 1 处，切线斜率 k = y'|_{x=1} = 2\n\n切线方程：y - 1 = 2(x - 1)\n即 y = 2x - 1",
                    "difficulty": 2,
                },
            ],
            "common_mistakes": [
                "导数公式记错，特别是三角函数的导数符号",
                "复合函数求导时漏掉某一层",
                "商的导数公式分子顺序搞反",
            ],
            "tips": [
                "求导前先化简，可能会简单很多",
                "复合函数求导要从外到内，一层一层来",
                "切线方程问题注意是\"在某点\"还是\"过某点\"",
            ],
        },
        "related_knowledge": ["function_properties", "derivative_applications"],
    },

    "derivative_applications": {
        "id": "derivative_applications",
        "name": "导数的应用",
        "category": "函数与导数",
        "difficulty": 4,
        "icon": "🎯",
        "summary": "利用导数研究函数的单调性、极值、最值，是高考的重点和难点。",
        "content": {
            "monotonicity": {
                "method": "在某个区间内，如果f'(x) > 0，那么函数y = f(x)在这个区间内单调递增；如果f'(x) < 0，那么函数y = f(x)在这个区间内单调递减。",
                "steps": [
                    "求定义域",
                    "求导数f'(x)",
                    "求f'(x) = 0的根",
                    "用根划分区间，判断各区间内f'(x)的符号",
                    "写出单调区间",
                ],
            },
            "extrema": {
                "definition": "函数在某点附近有定义，且该点函数值比附近都大（小），则称该点为极大（小）值点。",
                "necessary_condition": "f'(x₀) = 0 是x₀为极值点的必要不充分条件。",
                "first_derivative_test": "x₀两侧导数异号，则x₀是极值点。左正右负为极大，左负右正为极小。",
                "second_derivative_test": "f'(x₀) = 0 且 f''(x₀) < 0 为极大值，f''(x₀) > 0 为极小值。",
            },
            "max_min": {
                "method": "求函数在闭区间[a, b]上的最值：\n1. 求f(x)在(a, b)内的极值\n2. 求端点函数值f(a), f(b)\n3. 比较，最大的是最大值，最小的是最小值",
            },
            "optimization": {
                "description": "实际问题中的最值问题，关键是建立目标函数。",
                "steps": [
                    "设变量，建立函数关系",
                    "确定定义域",
                    "求导数，找极值点",
                    "判断是最大值还是最小值",
                    "结合实际意义作答",
                ],
            },
            "examples": [
                {
                    "title": "求单调区间",
                    "problem": "求函数 f(x) = x³ - 3x² + 2 的单调区间。",
                    "solution": "定义域：R\nf'(x) = 3x² - 6x = 3x(x - 2)\n\n令f'(x) = 0，得 x = 0 或 x = 2\n\n当 x < 0 时，f'(x) > 0，f(x) 递增\n当 0 < x < 2 时，f'(x) < 0，f(x) 递减\n当 x > 2 时，f'(x) > 0，f(x) 递增\n\n所以，递增区间：(-∞, 0) 和 (2, +∞)\n递减区间：(0, 2)",
                    "difficulty": 2,
                },
                {
                    "title": "求极值",
                    "problem": "求函数 f(x) = x³ - 3x 的极值。",
                    "solution": "f'(x) = 3x² - 3 = 3(x + 1)(x - 1)\n令f'(x) = 0，得 x = -1 或 x = 1\n\nx < -1 时，f'(x) > 0\n-1 < x < 1 时，f'(x) < 0\nx > 1 时，f'(x) > 0\n\n所以，x = -1 是极大值点，极大值 f(-1) = 2\nx = 1 是极小值点，极小值 f(1) = -2",
                    "difficulty": 2,
                },
            ],
            "common_mistakes": [
                "认为导数为0的点一定是极值点",
                "求最值时忘记比较端点值",
                "实际问题中忽略定义域的限制",
            ],
            "tips": [
                "含参数的导数问题，注意分类讨论",
                "极值是局部概念，最值是全局概念",
                "恒成立问题常转化为最值问题",
            ],
        },
        "related_knowledge": ["derivative_basics", "inequality_proof"],
    },

    # ─── 三角函数 ────────────────────────────────────────────────
    "trig_functions": {
        "id": "trig_functions",
        "name": "三角函数的图像与性质",
        "category": "三角函数",
        "difficulty": 2,
        "icon": "🌊",
        "summary": "正弦、余弦、正切函数的图像和性质是三角函数的基础。",
        "content": {
            "sine": {
                "function": "y = sin x",
                "domain": "R",
                "range": "[-1, 1]",
                "period": "2π",
                "parity": "奇函数",
                "monotonicity": "在[-π/2 + 2kπ, π/2 + 2kπ]上递增，在[π/2 + 2kπ, 3π/2 + 2kπ]上递减",
                "symmetry": "关于x = π/2 + kπ对称，关于(kπ, 0)中心对称",
            },
            "cosine": {
                "function": "y = cos x",
                "domain": "R",
                "range": "[-1, 1]",
                "period": "2π",
                "parity": "偶函数",
                "monotonicity": "在[2kπ - π, 2kπ]上递增，在[2kπ, 2kπ + π]上递减",
                "symmetry": "关于x = kπ对称，关于(π/2 + kπ, 0)中心对称",
            },
            "tangent": {
                "function": "y = tan x",
                "domain": "{x | x ≠ π/2 + kπ}",
                "range": "R",
                "period": "π",
                "parity": "奇函数",
                "monotonicity": "在每个周期内都是增函数",
                "asymptotes": "x = π/2 + kπ",
            },
            "asinx_form": {
                "description": "y = Asin(ωx + φ) 的图像与性质",
                "amplitude": "|A| 为振幅",
                "period": "T = 2π/|ω|",
                "frequency": "f = 1/T = |ω|/(2π)",
                "phase": "ωx + φ 为相位，φ 为初相",
                "transformations": [
                    "相位变换：y = sin(x + φ)",
                    "周期变换：y = sin(ωx)",
                    "振幅变换：y = Asin x",
                    "平移变换：y = sin x + k",
                ],
            },
            "examples": [
                {
                    "title": "求三角函数周期",
                    "problem": "求函数 y = 2sin(3x + π/4) 的周期、振幅、初相。",
                    "solution": "振幅 A = 2\n周期 T = 2π/3\n初相 φ = π/4",
                    "difficulty": 1,
                },
                {
                    "title": "求单调区间",
                    "problem": "求函数 y = sin(2x - π/3) 的单调递增区间。",
                    "solution": "令 -π/2 + 2kπ ≤ 2x - π/3 ≤ π/2 + 2kπ\n\n-π/2 + π/3 + 2kπ ≤ 2x ≤ π/2 + π/3 + 2kπ\n-π/6 + 2kπ ≤ 2x ≤ 5π/6 + 2kπ\n-π/12 + kπ ≤ x ≤ 5π/12 + kπ\n\n所以递增区间为 [-π/12 + kπ, 5π/12 + kπ] (k ∈ Z)",
                    "difficulty": 2,
                },
            ],
            "common_mistakes": [
                "求周期时忘记取绝对值",
                "求单调区间时直接套用sin x的区间，忘记复合函数",
                "图像变换的顺序搞反",
            ],
            "tips": [
                "求单调区间用整体代换法",
                "图像变换：先平移后伸缩，与先伸缩后平移，平移量不同",
                "五点法作图：找一个周期内的五个关键点",
            ],
        },
        "related_knowledge": ["trig_identities", "triangle_solving"],
    },

    # ─── 数列 ────────────────────────────────────────────────
    "arithmetic_sequence": {
        "id": "arithmetic_sequence",
        "name": "等差数列",
        "category": "数列",
        "difficulty": 2,
        "icon": "🔢",
        "summary": "等差数列是最基本的数列类型，后项减前项等于常数。",
        "content": {
            "definition": "如果一个数列从第2项起，每一项与它的前一项的差等于同一个常数，那么这个数列就叫做等差数列。这个常数叫做等差数列的公差，通常用字母d表示。",
            "formulas": {
                "general": "aₙ = a₁ + (n - 1)d = aₘ + (n - m)d",
                "sum": "Sₙ = n(a₁ + aₙ)/2 = na₁ + n(n - 1)d/2",
                "mid": "2A = a + b（A是a与b的等差中项）",
            },
            "properties": [
                "若 m + n = p + q，则 aₘ + aₙ = aₚ + a_q",
                "aₙ = aₘ + (n - m)d",
                "Sₙ, S₂ₙ - Sₙ, S₃ₙ - S₂ₙ 也成等差数列",
                "若项数为2n，则 S偶 - S奇 = nd，S奇/S偶 = aₙ/aₙ₊₁",
                "若项数为2n-1，则 S奇 - S偶 = aₙ，S奇/S偶 = n/(n-1)",
            ],
            "judgment": [
                "定义法：aₙ₊₁ - aₙ = d（常数）",
                "中项法：2aₙ₊₁ = aₙ + aₙ₊₂",
                "通项法：aₙ = an + b（一次函数形式）",
                "前n项和法：Sₙ = an² + bn（无常数项的二次函数）",
            ],
            "examples": [
                {
                    "title": "等差数列基本计算",
                    "problem": "等差数列{aₙ}中，a₁ = 2，d = 3，求a₁₀和S₁₀。",
                    "solution": "a₁₀ = a₁ + 9d = 2 + 9×3 = 29\n\nS₁₀ = 10(a₁ + a₁₀)/2 = 5×(2 + 29) = 155\n\n或 S₁₀ = 10a₁ + 10×9×d/2 = 20 + 135 = 155",
                    "difficulty": 1,
                },
                {
                    "title": "等差数列性质应用",
                    "problem": "等差数列{aₙ}中，a₃ + a₇ = 10，求S₉。",
                    "solution": "因为 a₁ + a₉ = a₃ + a₇ = 10\n（等差数列下标和性质）\n\n所以 S₉ = 9(a₁ + a₉)/2 = 9×10/2 = 45",
                    "difficulty": 2,
                },
            ],
            "common_mistakes": [
                "通项公式记错，把n-1写成n",
                "求和公式记错，忘记除以2",
                "性质应用时下标和计算错误",
            ],
            "tips": [
                "等差数列的基本量是a₁和d，很多问题都可以转化为这两个量",
                "巧妙运用性质可以简化计算",
                "前n项和的最值问题，可以用二次函数或找变号项",
            ],
        },
        "related_knowledge": ["geometric_sequence", "sequence_sum"],
    },

    "geometric_sequence": {
        "id": "geometric_sequence",
        "name": "等比数列",
        "category": "数列",
        "difficulty": 2,
        "icon": "📐",
        "summary": "等比数列后项与前项的比等于常数，是指数增长的模型。",
        "content": {
            "definition": "如果一个数列从第2项起，每一项与它的前一项的比等于同一个常数，那么这个数列就叫做等比数列。这个常数叫做等比数列的公比，通常用字母q表示。",
            "formulas": {
                "general": "aₙ = a₁qⁿ⁻¹ = aₘqⁿ⁻ᵐ",
                "sum": "Sₙ = a₁(1 - qⁿ)/(1 - q) = (a₁ - aₙq)/(1 - q)  (q ≠ 1)\nSₙ = na₁  (q = 1)",
                "mid": "G² = ab（G是a与b的等比中项）",
            },
            "properties": [
                "若 m + n = p + q，则 aₘ · aₙ = aₚ · a_q",
                "aₙ = aₘ · qⁿ⁻ᵐ",
                "Sₙ, S₂ₙ - Sₙ, S₃ₙ - S₂ₙ 也成等比数列（q ≠ -1）",
                "等比数列各项同号或正负交替",
            ],
            "judgment": [
                "定义法：aₙ₊₁/aₙ = q（常数）",
                "中项法：aₙ₊₁² = aₙ · aₙ₊₂",
                "通项法：aₙ = c · qⁿ（指数形式）",
            ],
            "examples": [
                {
                    "title": "等比数列基本计算",
                    "problem": "等比数列{aₙ}中，a₁ = 1，q = 2，求a₅和S₅。",
                    "solution": "a₅ = a₁q⁴ = 1×2⁴ = 16\n\nS₅ = a₁(1 - q⁵)/(1 - q) = (1 - 32)/(1 - 2) = 31",
                    "difficulty": 1,
                },
                {
                    "title": "等比数列性质应用",
                    "problem": "等比数列{aₙ}中，a₃ · a₅ = 16，求a₄。",
                    "solution": "因为 a₄² = a₃ · a₅ = 16\n（等比中项性质）\n\n所以 a₄ = ±4",
                    "difficulty": 2,
                },
            ],
            "common_mistakes": [
                "求和时忘记讨论q = 1的情况",
                "等比中项有两个值，容易漏掉负的",
                "等比数列各项不能为0",
            ],
            "tips": [
                "等比数列的基本量是a₁和q",
                "遇到等比数列求和，先看q是否等于1",
                "等比数列的问题常取对数转化为等差数列",
            ],
        },
        "related_knowledge": ["arithmetic_sequence", "sequence_sum"],
    },

    # ─── 立体几何 ────────────────────────────────────────────────
    "space_geometry_basics": {
        "id": "space_geometry_basics",
        "name": "空间几何体",
        "category": "立体几何",
        "difficulty": 2,
        "icon": "🧊",
        "summary": "认识常见的空间几何体，掌握它们的结构特征和表面积、体积公式。",
        "content": {
            "polyhedra": {
                "prism": {
                    "name": "棱柱",
                    "definition": "有两个面互相平行，其余各面都是四边形，并且每相邻两个四边形的公共边都互相平行。",
                    "properties": [
                        "侧棱都相等，侧面是平行四边形",
                        "两个底面与平行于底面的截面是全等的多边形",
                        "直棱柱的侧棱垂直于底面",
                        "正棱柱是底面为正多边形的直棱柱",
                    ],
                },
                "pyramid": {
                    "name": "棱锥",
                    "definition": "有一个面是多边形，其余各面都是有一个公共顶点的三角形。",
                    "properties": [
                        "侧面都是三角形",
                        "正棱锥底面是正多边形，顶点在底面的射影是底面中心",
                        "正棱锥的高、斜高、侧棱构成直角三角形",
                    ],
                },
            },
            "solids_of_revolution": {
                "cylinder": {
                    "name": "圆柱",
                    "definition": "以矩形的一边所在直线为旋转轴，其余三边旋转形成的面所围成的旋转体。",
                    "formulas": "V = πr²h\nS侧 = 2πrh\nS全 = 2πr(r + h)",
                },
                "cone": {
                    "name": "圆锥",
                    "definition": "以直角三角形的一条直角边所在直线为旋转轴，其余两边旋转形成的面所围成的旋转体。",
                    "formulas": "V = (1/3)πr²h\nS侧 = πrl\nS全 = πr(r + l)\n（l为母线长）",
                },
                "sphere": {
                    "name": "球",
                    "definition": "以半圆的直径所在直线为旋转轴，半圆面旋转一周形成的旋转体。",
                    "formulas": "V = (4/3)πR³\nS = 4πR²",
                },
            },
            "examples": [
                {
                    "title": "求球的体积和表面积",
                    "problem": "已知球的半径为3，求它的体积和表面积。",
                    "solution": "体积 V = (4/3)πR³ = (4/3)π×27 = 36π\n\n表面积 S = 4πR² = 4π×9 = 36π",
                    "difficulty": 1,
                },
                {
                    "title": "圆锥的基本计算",
                    "problem": "圆锥的底面半径为3，高为4，求它的体积和侧面积。",
                    "solution": "母线长 l = √(r² + h²) = √(9 + 16) = 5\n\n体积 V = (1/3)πr²h = (1/3)π×9×4 = 12π\n\n侧面积 S侧 = πrl = π×3×5 = 15π",
                    "difficulty": 2,
                },
            ],
            "common_mistakes": [
                "体积公式记错，圆锥和棱锥忘记乘1/3",
                "表面积和侧面积混淆",
                "球的表面积公式记错",
            ],
            "tips": [
                "旋转体的问题，画出轴截面往往很有帮助",
                "组合体的体积和表面积，注意重叠部分",
                "球的切接问题，找截面是关键",
            ],
        },
        "related_knowledge": ["line_plane_relations", "space_vectors"],
    },

    # ─── 解析几何 ────────────────────────────────────────────────
    "conic_sections": {
        "id": "conic_sections",
        "name": "圆锥曲线",
        "category": "平面解析几何",
        "difficulty": 4,
        "icon": "🥚",
        "summary": "椭圆、双曲线、抛物线统称为圆锥曲线，是解析几何的核心内容。",
        "content": {
            "ellipse": {
                "definition": "平面内与两个定点F₁、F₂的距离之和等于常数（大于|F₁F₂|）的点的轨迹叫做椭圆。",
                "standard_equation": "x²/a² + y²/b² = 1 (a > b > 0)",
                "key_elements": [
                    "长轴长 2a，短轴长 2b",
                    "焦距 2c，c² = a² - b²",
                    "离心率 e = c/a，0 < e < 1",
                    "准线 x = ±a²/c",
                ],
                "properties": [
                    "椭圆上任意一点到两焦点距离之和为2a",
                    "焦半径：|PF₁| = a + ex₀，|PF₂| = a - ex₀",
                    "通径长 2b²/a",
                ],
            },
            "hyperbola": {
                "definition": "平面内与两个定点F₁、F₂的距离之差的绝对值等于常数（小于|F₁F₂|）的点的轨迹叫做双曲线。",
                "standard_equation": "x²/a² - y²/b² = 1",
                "key_elements": [
                    "实轴长 2a，虚轴长 2b",
                    "焦距 2c，c² = a² + b²",
                    "离心率 e = c/a，e > 1",
                    "渐近线 y = ±(b/a)x",
                ],
                "properties": [
                    "双曲线上任意一点到两焦点距离之差的绝对值为2a",
                    "焦半径：右支 |PF₁| = ex₀ + a，|PF₂| = ex₀ - a",
                    "通径长 2b²/a",
                ],
            },
            "parabola": {
                "definition": "平面内与一个定点F和一条定直线l（l不经过点F）距离相等的点的轨迹叫做抛物线。",
                "standard_equation": "y² = 2px (p > 0)",
                "key_elements": [
                    "焦点 F(p/2, 0)",
                    "准线 x = -p/2",
                    "离心率 e = 1",
                ],
                "properties": [
                    "抛物线上任意一点到焦点距离等于到准线距离",
                    "焦半径：|PF| = x₀ + p/2",
                    "通径长 2p",
                ],
            },
            "common_methods": [
                "定义法：利用圆锥曲线的定义解题",
                "待定系数法：设方程，求参数",
                "点差法：处理中点弦问题",
                "韦达定理法：联立方程，利用根与系数关系",
            ],
            "examples": [
                {
                    "title": "求椭圆标准方程",
                    "problem": "已知椭圆的长轴长为10，焦距为6，求椭圆的标准方程。",
                    "solution": "由题意：2a = 10 ⇒ a = 5\n2c = 6 ⇒ c = 3\n\nb² = a² - c² = 25 - 9 = 16\n\n所以椭圆的标准方程为：\nx²/25 + y²/16 = 1",
                    "difficulty": 1,
                },
                {
                    "title": "双曲线渐近线",
                    "problem": "求双曲线 x²/9 - y²/16 = 1 的渐近线方程。",
                    "solution": "方法一：公式法\n渐近线方程为 y = ±(b/a)x = ±(4/3)x\n\n方法二：令方程右边为0\nx²/9 - y²/16 = 0 ⇒ y = ±(4/3)x",
                    "difficulty": 2,
                },
            ],
            "common_mistakes": [
                "椭圆和双曲线中a、b、c的关系搞混",
                "求离心率时范围记错",
                "抛物线的焦点和准线位置记错",
            ],
            "tips": [
                "圆锥曲线问题，先看焦点在哪个轴上",
                "涉及焦点的问题，优先考虑定义",
                "直线与圆锥曲线问题，联立方程后注意判别式",
            ],
        },
        "related_knowledge": ["line_equation", "circle_equation"],
    },

    # ─── 概率统计 ────────────────────────────────────────────────
    "probability_basics": {
        "id": "probability_basics",
        "name": "概率基础",
        "category": "概率统计",
        "difficulty": 2,
        "icon": "🎲",
        "summary": "概率是描述随机事件发生可能性大小的数值，古典概型是基础。",
        "content": {
            "basic_concepts": [
                "必然事件：在一定条件下必然发生的事件，概率为1",
                "不可能事件：在一定条件下不可能发生的事件，概率为0",
                "随机事件：在一定条件下可能发生也可能不发生的事件",
                "基本事件：一次试验中可能出现的每一个基本结果",
            ],
            "classical_probability": {
                "definition": "具有以下两个特征的概率模型称为古典概型：\n1. 试验中所有可能出现的基本事件只有有限个\n2. 每个基本事件出现的可能性相等",
                "formula": "P(A) = 事件A包含的基本事件数 / 基本事件总数",
            },
            "probability_properties": [
                "0 ≤ P(A) ≤ 1",
                "P(必然事件) = 1",
                "P(不可能事件) = 0",
                "P(Ā) = 1 - P(A)（对立事件）",
            ],
            "addition_rule": {
                "mutually_exclusive": "若事件A与事件B互斥，则 P(A∪B) = P(A) + P(B)",
                "general": "P(A∪B) = P(A) + P(B) - P(A∩B)",
            },
            "conditional_probability": {
                "definition": "在事件A发生的条件下，事件B发生的概率，记作P(B|A)",
                "formula": "P(B|A) = P(AB) / P(A)",
            },
            "multiplication_rule": {
                "independent": "若A、B相互独立，则 P(AB) = P(A)·P(B)",
                "general": "P(AB) = P(A)·P(B|A)",
            },
            "examples": [
                {
                    "title": "古典概型",
                    "problem": "掷一枚均匀的骰子，求出现点数大于4的概率。",
                    "solution": "基本事件总数：6（1, 2, 3, 4, 5, 6）\n有利事件数：2（5, 6）\n\nP = 2/6 = 1/3",
                    "difficulty": 1,
                },
                {
                    "title": "条件概率",
                    "problem": "已知某家庭有两个孩子，其中一个是男孩，求另一个也是男孩的概率。",
                    "solution": "两个孩子的所有可能：(男男), (男女), (女男), (女女)，共4种\n已知其中一个是男孩，排除(女女)，剩3种可能\n另一个也是男孩的情况：(男男)，1种\n\n所以 P = 1/3",
                    "difficulty": 3,
                },
            ],
            "common_mistakes": [
                "认为概率为0的事件就是不可能事件",
                "互斥和独立的概念混淆",
                "条件概率的公式记错",
            ],
            "tips": [
                "古典概型要确保每个基本事件等可能",
                "复杂问题可以用枚举法或排列组合",
                "至少、至多问题，考虑对立事件可能更简单",
            ],
        },
        "related_knowledge": ["permutation_combination", "probability_distributions"],
    },
}


def list_knowledge_categories() -> dict[str, Any]:
    """列出所有知识点分类。"""
    categories = {}
    for kp_id, kp in KNOWLEDGE_POINTS.items():
        cat = kp["category"]
        if cat not in categories:
            categories[cat] = []
        categories[cat].append({
            "id": kp_id,
            "name": kp["name"],
            "difficulty": kp["difficulty"],
            "icon": kp["icon"],
            "summary": kp["summary"],
        })

    return {
        "categories": categories,
        "total_count": len(KNOWLEDGE_POINTS),
    }


def get_knowledge_point(kp_id: str) -> dict[str, Any]:
    """获取知识点详情。"""
    if kp_id not in KNOWLEDGE_POINTS:
        return {"success": False, "error": f"知识点 {kp_id} 不存在"}

    kp = KNOWLEDGE_POINTS[kp_id]
    return {
        "success": True,
        **kp,
    }


def search_knowledge(keyword: str) -> dict[str, Any]:
    """搜索知识点。"""
    keyword = keyword.lower()
    results = []

    for kp_id, kp in KNOWLEDGE_POINTS.items():
        if (keyword in kp["name"].lower() or
            keyword in kp["summary"].lower() or
            keyword in kp["category"].lower()):
            results.append({
                "id": kp_id,
                "name": kp["name"],
                "category": kp["category"],
                "difficulty": kp["difficulty"],
                "icon": kp["icon"],
                "summary": kp["summary"],
            })

    return {
        "success": True,
        "keyword": keyword,
        "results": results,
        "count": len(results),
    }


def get_knowledge_by_category(category: str) -> dict[str, Any]:
    """按分类获取知识点。"""
    results = []
    for kp_id, kp in KNOWLEDGE_POINTS.items():
        if kp["category"] == category:
            results.append({
                "id": kp_id,
                "name": kp["name"],
                "difficulty": kp["difficulty"],
                "icon": kp["icon"],
                "summary": kp["summary"],
            })

    return {
        "success": True,
        "category": category,
        "results": results,
        "count": len(results),
    }
