"""高中数学公式大全模块。

包含高中数学所有重要公式，按知识点分类：
- 函数与导数
- 三角函数
- 数列
- 不等式
- 立体几何
- 平面解析几何
- 概率统计
- 平面向量
- 复数
- 排列组合与二项式定理
"""

from __future__ import annotations

from typing import Any


# 公式大全数据
FORMULA_LIBRARY = {
    # ─── 函数与导数 ────────────────────────────────────────────────
    "function_derivative": {
        "name": "函数与导数",
        "icon": "📈",
        "description": "函数性质、导数公式、微分中值定理",
        "formulas": [
            {
                "id": "func_domain",
                "name": "函数定义域",
                "formula": r"常见函数定义域：\\ \begin{cases} \dfrac{1}{f(x)} & f(x) \neq 0 \\ \sqrt{f(x)} & f(x) \geq 0 \\ \log_a f(x) & f(x) > 0 \\ \tan f(x) & f(x) \neq k\pi + \dfrac{\pi}{2} \end{cases}",
                "description": "常见函数的定义域要求",
                "category": "函数基础",
            },
            {
                "id": "func_odd_even",
                "name": "奇偶函数",
                "formula": r"奇函数：f(-x) = -f(x) \\ 偶函数：f(-x) = f(x)",
                "description": "奇偶函数的定义，奇函数图像关于原点对称，偶函数关于y轴对称",
                "category": "函数性质",
            },
            {
                "id": "func_monotonic",
                "name": "函数单调性",
                "formula": r"x_1 < x_2 \Rightarrow \begin{cases} f(x_1) < f(x_2) & 递增 \\ f(x_1) > f(x_2) & 递减 \end{cases}",
                "description": "单调性的定义",
                "category": "函数性质",
            },
            {
                "id": "derivative_def",
                "name": "导数定义",
                "formula": r"f'(x_0) = \lim_{\Delta x \to 0} \dfrac{f(x_0 + \Delta x) - f(x_0)}{\Delta x}",
                "description": "导数的定义式，表示函数在某点的瞬时变化率",
                "category": "导数基础",
            },
            {
                "id": "derivative_basic",
                "name": "基本导数公式",
                "formula": r"\begin{aligned} (C)' &= 0 \\ (x^n)' &= nx^{n-1} \\ (e^x)' &= e^x \\ (a^x)' &= a^x \ln a \\ (\ln x)' &= \dfrac{1}{x} \\ (\log_a x)' &= \dfrac{1}{x \ln a} \end{aligned}",
                "description": "常见函数的导数公式",
                "category": "导数公式",
            },
            {
                "id": "derivative_trig",
                "name": "三角函数导数",
                "formula": r"\begin{aligned} (\sin x)' &= \cos x \\ (\cos x)' &= -\sin x \\ (\tan x)' &= \sec^2 x \\ (\cot x)' &= -\csc^2 x \end{aligned}",
                "description": "三角函数的导数公式",
                "category": "导数公式",
            },
            {
                "id": "derivative_rules",
                "name": "导数运算法则",
                "formula": r"\begin{aligned} (u \pm v)' &= u' \pm v' \\ (uv)' &= u'v + uv' \\ \left(\dfrac{u}{v}\right)' &= \dfrac{u'v - uv'}{v^2} \end{aligned}",
                "description": "导数的四则运算法则",
                "category": "导数运算",
            },
            {
                "id": "chain_rule",
                "name": "复合函数求导",
                "formula": r"\dfrac{dy}{dx} = \dfrac{dy}{du} \cdot \dfrac{du}{dx}",
                "description": "链式法则，复合函数的导数等于各层导数的乘积",
                "category": "导数运算",
            },
            {
                "id": "derivative_meaning",
                "name": "导数的几何意义",
                "formula": r"切线方程：y - f(x_0) = f'(x_0)(x - x_0)",
                "description": "函数在某点的导数等于该点切线的斜率",
                "category": "导数应用",
            },
            {
                "id": "monotonic_derivative",
                "name": "单调性与导数",
                "formula": r"f'(x) > 0 \Rightarrow 递增 \\ f'(x) < 0 \Rightarrow 递减",
                "description": "利用导数判断函数单调性",
                "category": "导数应用",
            },
            {
                "id": "extrema_derivative",
                "name": "极值与导数",
                "formula": r"f'(x_0) = 0 \text{ 且两侧导数异号} \Rightarrow x_0 \text{ 是极值点}",
                "description": "极值点的必要条件和充分条件",
                "category": "导数应用",
            },
            {
                "id": "mean_value_theorem",
                "name": "拉格朗日中值定理",
                "formula": r"f(b) - f(a) = f'(\xi)(b - a), \quad \xi \in (a, b)",
                "description": "如果函数在闭区间连续、开区间可导，则存在一点的导数等于两端点连线的斜率",
                "category": "微分中值定理",
            },
        ],
    },

    # ─── 三角函数 ────────────────────────────────────────────────
    "trigonometry": {
        "name": "三角函数",
        "icon": "📐",
        "description": "三角恒等变换、三角函数图像与性质",
        "formulas": [
            {
                "id": "trig_def",
                "name": "三角函数定义",
                "formula": r"\sin \alpha = \dfrac{y}{r}, \quad \cos \alpha = \dfrac{x}{r}, \quad \tan \alpha = \dfrac{y}{x}",
                "description": "任意角三角函数的定义",
                "category": "三角函数基础",
            },
            {
                "id": "trig_identity1",
                "name": "同角三角函数关系",
                "formula": r"\sin^2 \alpha + \cos^2 \alpha = 1 \\ \tan \alpha = \dfrac{\sin \alpha}{\cos \alpha}",
                "description": "同角三角函数的基本关系式",
                "category": "三角恒等式",
            },
            {
                "id": "induction_formula",
                "name": "诱导公式",
                "formula": r"\sin(\pi \pm \alpha) = \mp \sin \alpha \\ \cos(\pi \pm \alpha) = -\cos \alpha \\ \sin\left(\dfrac{\pi}{2} \pm \alpha\right) = \cos \alpha",
                "description": "奇变偶不变，符号看象限",
                "category": "三角恒等式",
            },
            {
                "id": "sum_formula",
                "name": "和角公式",
                "formula": r"\begin{aligned} \sin(\alpha \pm \beta) &= \sin \alpha \cos \beta \pm \cos \alpha \sin \beta \\ \cos(\alpha \pm \beta) &= \cos \alpha \cos \beta \mp \sin \alpha \sin \beta \\ \tan(\alpha \pm \beta) &= \dfrac{\tan \alpha \pm \tan \beta}{1 \mp \tan \alpha \tan \beta} \end{aligned}",
                "description": "两角和与差的三角函数公式",
                "category": "三角恒等变换",
            },
            {
                "id": "double_angle",
                "name": "二倍角公式",
                "formula": r"\begin{aligned} \sin 2\alpha &= 2\sin \alpha \cos \alpha \\ \cos 2\alpha &= \cos^2 \alpha - \sin^2 \alpha \\ &= 2\cos^2 \alpha - 1 = 1 - 2\sin^2 \alpha \\ \tan 2\alpha &= \dfrac{2\tan \alpha}{1 - \tan^2 \alpha} \end{aligned}",
                "description": "二倍角的三角函数公式",
                "category": "三角恒等变换",
            },
            {
                "id": "half_angle",
                "name": "半角公式",
                "formula": r"\sin \dfrac{\alpha}{2} = \pm \sqrt{\dfrac{1 - \cos \alpha}{2}} \\ \cos \dfrac{\alpha}{2} = \pm \sqrt{\dfrac{1 + \cos \alpha}{2}}",
                "description": "半角的三角函数公式，符号由象限决定",
                "category": "三角恒等变换",
            },
            {
                "id": "sine_theorem",
                "name": "正弦定理",
                "formula": r"\dfrac{a}{\sin A} = \dfrac{b}{\sin B} = \dfrac{c}{\sin C} = 2R",
                "description": "三角形中各边与对角正弦的比相等，等于外接圆直径",
                "category": "解三角形",
            },
            {
                "id": "cosine_theorem",
                "name": "余弦定理",
                "formula": r"a^2 = b^2 + c^2 - 2bc \cos A \\ \cos A = \dfrac{b^2 + c^2 - a^2}{2bc}",
                "description": "三角形一边的平方等于另两边平方和减去两边乘积与夹角余弦的2倍",
                "category": "解三角形",
            },
            {
                "id": "triangle_area",
                "name": "三角形面积公式",
                "formula": r"S = \dfrac{1}{2}ab \sin C = \dfrac{1}{2}bc \sin A = \dfrac{1}{2}ac \sin B",
                "description": "三角形面积等于两边及其夹角正弦乘积的一半",
                "category": "解三角形",
            },
            {
                "id": "trig_period",
                "name": "三角函数周期",
                "formula": r"y = A\sin(\omega x + \varphi) \quad T = \dfrac{2\pi}{|\omega|} \\ y = A\tan(\omega x + \varphi) \quad T = \dfrac{\pi}{|\omega|}",
                "description": "三角函数的最小正周期",
                "category": "三角函数图像",
            },
        ],
    },

    # ─── 数列 ────────────────────────────────────────────────
    "sequence": {
        "name": "数列",
        "icon": "🔢",
        "description": "等差数列、等比数列、数列求和",
        "formulas": [
            {
                "id": "arithmetic_seq",
                "name": "等差数列通项",
                "formula": r"a_n = a_1 + (n - 1)d = a_m + (n - m)d",
                "description": "等差数列的通项公式，d为公差",
                "category": "等差数列",
            },
            {
                "id": "arithmetic_sum",
                "name": "等差数列求和",
                "formula": r"S_n = \dfrac{n(a_1 + a_n)}{2} = na_1 + \dfrac{n(n - 1)}{2}d",
                "description": "等差数列前n项和公式",
                "category": "等差数列",
            },
            {
                "id": "arithmetic_mid",
                "name": "等差中项",
                "formula": r"2A = a + b \quad \text{或} \quad A = \dfrac{a + b}{2}",
                "description": "a, A, b成等差数列，则A是a与b的等差中项",
                "category": "等差数列",
            },
            {
                "id": "geometric_seq",
                "name": "等比数列通项",
                "formula": r"a_n = a_1 q^{n-1} = a_m q^{n-m}",
                "description": "等比数列的通项公式，q为公比",
                "category": "等比数列",
            },
            {
                "id": "geometric_sum",
                "name": "等比数列求和",
                "formula": r"S_n = \begin{cases} na_1, & q = 1 \\ \dfrac{a_1(1 - q^n)}{1 - q} = \dfrac{a_1 - a_n q}{1 - q}, & q \neq 1 \end{cases}",
                "description": "等比数列前n项和公式",
                "category": "等比数列",
            },
            {
                "id": "geometric_mid",
                "name": "等比中项",
                "formula": r"G^2 = ab \quad \text{或} \quad G = \pm \sqrt{ab}",
                "description": "a, G, b成等比数列，则G是a与b的等比中项",
                "category": "等比数列",
            },
            {
                "id": "seq_nature",
                "name": "数列性质",
                "formula": r"m + n = p + q \Rightarrow \begin{cases} a_m + a_n = a_p + a_q & 等差 \\ a_m \cdot a_n = a_p \cdot a_q & 等比 \end{cases}",
                "description": "等差/等比数列的下标和性质",
                "category": "数列性质",
            },
            {
                "id": "sum_method",
                "name": "数列求和方法",
                "formula": r"\text{裂项相消：} \dfrac{1}{n(n+1)} = \dfrac{1}{n} - \dfrac{1}{n+1} \\ \text{错位相减：} a_n = \text{等差} \times \text{等比}",
                "description": "常见的数列求和方法",
                "category": "数列求和",
            },
        ],
    },

    # ─── 不等式 ────────────────────────────────────────────────
    "inequality": {
        "name": "不等式",
        "icon": "⚖️",
        "description": "基本不等式、绝对值不等式、线性规划",
        "formulas": [
            {
                "id": "am_gm",
                "name": "基本不等式",
                "formula": r"\dfrac{a + b}{2} \geq \sqrt{ab} \quad (a, b > 0) \\ \text{当且仅当 } a = b \text{ 时取等号}",
                "description": "算术平均数大于等于几何平均数",
                "category": "基本不等式",
            },
            {
                "id": "am_gm3",
                "name": "三元基本不等式",
                "formula": r"\dfrac{a + b + c}{3} \geq \sqrt[3]{abc} \quad (a, b, c > 0)",
                "description": "三元算术-几何均值不等式",
                "category": "基本不等式",
            },
            {
                "id": "abs_inequality",
                "name": "绝对值不等式",
                "formula": r"|a| - |b| \leq |a \pm b| \leq |a| + |b|",
                "description": "绝对值三角不等式",
                "category": "绝对值不等式",
            },
            {
                "id": "quadratic_ineq",
                "name": "一元二次不等式",
                "formula": r"ax^2 + bx + c > 0 \quad (a > 0) \\ \Delta > 0 \text{ 时，解集在两根之外} \\ \Delta < 0 \text{ 时，解集为全体实数}",
                "description": "一元二次不等式的解法",
                "category": "不等式解法",
            },
            {
                "id": "cauchy",
                "name": "柯西不等式",
                "formula": r"(a^2 + b^2)(c^2 + d^2) \geq (ac + bd)^2",
                "description": "二维柯西不等式",
                "category": "重要不等式",
            },
        ],
    },

    # ─── 立体几何 ────────────────────────────────────────────────
    "solid_geometry": {
        "name": "立体几何",
        "icon": "🧊",
        "description": "空间几何体、点线面位置关系、空间向量",
        "formulas": [
            {
                "id": "volume_cube",
                "name": "正方体体积",
                "formula": r"V = a^3, \quad S = 6a^2, \quad d = \sqrt{3}a",
                "description": "正方体的体积、表面积、体对角线",
                "category": "体积与表面积",
            },
            {
                "id": "volume_cuboid",
                "name": "长方体体积",
                "formula": r"V = abc, \quad S = 2(ab + bc + ca), \quad d = \sqrt{a^2 + b^2 + c^2}",
                "description": "长方体的体积、表面积、体对角线",
                "category": "体积与表面积",
            },
            {
                "id": "volume_sphere",
                "name": "球的体积与表面积",
                "formula": r"V = \dfrac{4}{3}\pi R^3, \quad S = 4\pi R^2",
                "description": "球的体积和表面积公式",
                "category": "体积与表面积",
            },
            {
                "id": "volume_cylinder",
                "name": "圆柱体积",
                "formula": r"V = \pi r^2 h, \quad S_{\text{侧}} = 2\pi r h",
                "description": "圆柱的体积和侧面积",
                "category": "体积与表面积",
            },
            {
                "id": "volume_cone",
                "name": "圆锥体积",
                "formula": r"V = \dfrac{1}{3}\pi r^2 h, \quad S_{\text{侧}} = \pi r l",
                "description": "圆锥的体积和侧面积，l为母线长",
                "category": "体积与表面积",
            },
            {
                "id": "volume_pyramid",
                "name": "棱锥体积",
                "formula": r"V = \dfrac{1}{3} S_{\text{底}} h",
                "description": "棱锥的体积等于底面积乘高的三分之一",
                "category": "体积与表面积",
            },
            {
                "id": "line_plane_parallel",
                "name": "线面平行判定",
                "formula": r"a \not\subset \alpha, \, b \subset \alpha, \, a \parallel b \Rightarrow a \parallel \alpha",
                "description": "如果平面外一条直线与平面内一条直线平行，则线面平行",
                "category": "位置关系",
            },
            {
                "id": "line_plane_perp",
                "name": "线面垂直判定",
                "formula": r"l \perp m, \, l \perp n, \, m \cap n = P, \, m, n \subset \alpha \Rightarrow l \perp \alpha",
                "description": "如果一条直线垂直于平面内两条相交直线，则线面垂直",
                "category": "位置关系",
            },
            {
                "id": "three_perp",
                "name": "三垂线定理",
                "formula": r"PO \perp \alpha, \, AO \text{ 是 } PA \text{ 的射影}, \, a \subset \alpha \\ a \perp AO \Leftrightarrow a \perp PA",
                "description": "平面内的直线垂直于斜线的射影，则垂直于斜线",
                "category": "位置关系",
            },
            {
                "id": "space_vector_dot",
                "name": "空间向量点积",
                "formula": r"\vec{a} \cdot \vec{b} = |\vec{a}||\vec{b}|\cos\theta = x_1x_2 + y_1y_2 + z_1z_2",
                "description": "空间向量的数量积",
                "category": "空间向量",
            },
            {
                "id": "space_vector_cross",
                "name": "空间向量叉积",
                "formula": r"\vec{a} \times \vec{b} = \begin{vmatrix} \vec{i} & \vec{j} & \vec{k} \\ x_1 & y_1 & z_1 \\ x_2 & y_2 & z_2 \end{vmatrix}",
                "description": "空间向量的叉积，结果是一个向量",
                "category": "空间向量",
            },
            {
                "id": "line_angle",
                "name": "异面直线所成角",
                "formula": r"\cos \theta = \dfrac{|\vec{a} \cdot \vec{b}|}{|\vec{a}| \cdot |\vec{b}|}, \quad \theta \in (0, \dfrac{\pi}{2}]",
                "description": "异面直线所成角的范围是(0, 90°]",
                "category": "空间角",
            },
            {
                "id": "line_plane_angle",
                "name": "线面角",
                "formula": r"\sin \theta = \dfrac{|\vec{a} \cdot \vec{n}|}{|\vec{a}| \cdot |\vec{n}|}, \quad \theta \in [0, \dfrac{\pi}{2}]",
                "description": "直线与平面所成角，n是平面法向量",
                "category": "空间角",
            },
            {
                "id": "dihedral_angle",
                "name": "二面角",
                "formula": r"|\cos \theta| = \dfrac{|\vec{n_1} \cdot \vec{n_2}|}{|\vec{n_1}| \cdot |\vec{n_2}|}, \quad \theta \in [0, \pi]",
                "description": "二面角的大小，注意判断是锐角还是钝角",
                "category": "空间角",
            },
            {
                "id": "point_plane_dist",
                "name": "点到平面距离",
                "formula": r"d = \dfrac{|\vec{PA} \cdot \vec{n}|}{|\vec{n}|}",
                "description": "点P到平面的距离，A是平面内任一点，n是法向量",
                "category": "空间距离",
            },
        ],
    },

    # ─── 平面解析几何 ────────────────────────────────────────────────
    "analytic_geometry": {
        "name": "平面解析几何",
        "icon": "📊",
        "description": "直线、圆、圆锥曲线",
        "formulas": [
            {
                "id": "line_slope",
                "name": "直线斜率",
                "formula": r"k = \tan \alpha = \dfrac{y_2 - y_1}{x_2 - x_1}",
                "description": "直线的斜率等于倾斜角的正切值",
                "category": "直线",
            },
            {
                "id": "line_equation",
                "name": "直线方程",
                "formula": r"\begin{aligned} \text{点斜式：} & y - y_0 = k(x - x_0) \\ \text{斜截式：} & y = kx + b \\ \text{两点式：} & \dfrac{y - y_1}{y_2 - y_1} = \dfrac{x - x_1}{x_2 - x_1} \\ \text{一般式：} & Ax + By + C = 0 \end{aligned}",
                "description": "直线方程的各种形式",
                "category": "直线",
            },
            {
                "id": "line_distance",
                "name": "点到直线距离",
                "formula": r"d = \dfrac{|Ax_0 + By_0 + C|}{\sqrt{A^2 + B^2}}",
                "description": "点(x₀, y₀)到直线Ax+By+C=0的距离",
                "category": "直线",
            },
            {
                "id": "line_parallel_perp",
                "name": "直线平行与垂直",
                "formula": r"l_1 \parallel l_2 \Leftrightarrow k_1 = k_2 \\ l_1 \perp l_2 \Leftrightarrow k_1 \cdot k_2 = -1",
                "description": "两直线平行和垂直的条件",
                "category": "直线",
            },
            {
                "id": "circle_equation",
                "name": "圆的方程",
                "formula": r"\text{标准式：} (x - a)^2 + (y - b)^2 = r^2 \\ \text{一般式：} x^2 + y^2 + Dx + Ey + F = 0",
                "description": "圆的标准方程和一般方程",
                "category": "圆",
            },
            {
                "id": "circle_line",
                "name": "直线与圆的位置关系",
                "formula": r"d < r \Leftrightarrow \text{相交} \\ d = r \Leftrightarrow \text{相切} \\ d > r \Leftrightarrow \text{相离}",
                "description": "根据圆心到直线的距离d与半径r的关系判断",
                "category": "圆",
            },
            {
                "id": "ellipse_def",
                "name": "椭圆定义",
                "formula": r"|PF_1| + |PF_2| = 2a \quad (2a > |F_1F_2|)",
                "description": "平面内到两定点距离之和等于定长的点的轨迹",
                "category": "椭圆",
            },
            {
                "id": "ellipse_equation",
                "name": "椭圆标准方程",
                "formula": r"\dfrac{x^2}{a^2} + \dfrac{y^2}{b^2} = 1 \quad (a > b > 0) \\ c^2 = a^2 - b^2, \quad e = \dfrac{c}{a} < 1",
                "description": "椭圆的标准方程，a为长半轴，b为短半轴，c为半焦距",
                "category": "椭圆",
            },
            {
                "id": "hyperbola_def",
                "name": "双曲线定义",
                "formula": r"||PF_1| - |PF_2|| = 2a \quad (2a < |F_1F_2|)",
                "description": "平面内到两定点距离之差的绝对值等于定长的点的轨迹",
                "category": "双曲线",
            },
            {
                "id": "hyperbola_equation",
                "name": "双曲线标准方程",
                "formula": r"\dfrac{x^2}{a^2} - \dfrac{y^2}{b^2} = 1 \\ c^2 = a^2 + b^2, \quad e = \dfrac{c}{a} > 1",
                "description": "双曲线的标准方程，渐近线：y = ±(b/a)x",
                "category": "双曲线",
            },
            {
                "id": "hyperbola_asymptote",
                "name": "双曲线渐近线",
                "formula": r"y = \pm \dfrac{b}{a}x \quad \text{或} \quad \dfrac{x^2}{a^2} - \dfrac{y^2}{b^2} = 0",
                "description": "双曲线的渐近线方程",
                "category": "双曲线",
            },
            {
                "id": "parabola_def",
                "name": "抛物线定义",
                "formula": r"|PF| = d \quad (d \text{ 为到准线距离})",
                "description": "平面内到定点和定直线距离相等的点的轨迹",
                "category": "抛物线",
            },
            {
                "id": "parabola_equation",
                "name": "抛物线标准方程",
                "formula": r"y^2 = 2px \quad (p > 0) \\ \text{焦点：} (\dfrac{p}{2}, 0), \quad \text{准线：} x = -\dfrac{p}{2}",
                "description": "开口向右的抛物线标准方程",
                "category": "抛物线",
            },
            {
                "id": "conic_eccentricity",
                "name": "离心率",
                "formula": r"e = \dfrac{c}{a} \\ \text{椭圆：} 0 < e < 1 \\ \text{双曲线：} e > 1 \\ \text{抛物线：} e = 1",
                "description": "圆锥曲线的离心率",
                "category": "圆锥曲线",
            },
            {
                "id": "focal_radius",
                "name": "焦半径公式",
                "formula": r"\text{椭圆：} |PF_1| = a + ex_0, \, |PF_2| = a - ex_0 \\ \text{抛物线：} |PF| = x_0 + \dfrac{p}{2}",
                "description": "圆锥曲线上一点到焦点的距离",
                "category": "圆锥曲线",
            },
            {
                "id": "chord_length",
                "name": "弦长公式",
                "formula": r"|AB| = \sqrt{1 + k^2} \cdot |x_1 - x_2| = \sqrt{1 + k^2} \cdot \sqrt{(x_1+x_2)^2 - 4x_1x_2}",
                "description": "直线与圆锥曲线相交的弦长公式",
                "category": "圆锥曲线",
            },
        ],
    },

    # ─── 概率统计 ────────────────────────────────────────────────
    "probability_statistics": {
        "name": "概率统计",
        "icon": "🎲",
        "description": "排列组合、概率、统计",
        "formulas": [
            {
                "id": "permutation",
                "name": "排列数",
                "formula": r"A_n^k = \dfrac{n!}{(n - k)!} = n(n - 1)(n - 2) \cdots (n - k + 1)",
                "description": "从n个不同元素中取k个的排列数",
                "category": "排列组合",
            },
            {
                "id": "combination",
                "name": "组合数",
                "formula": r"C_n^k = \dfrac{n!}{k!(n - k)!} = \dfrac{A_n^k}{k!}",
                "description": "从n个不同元素中取k个的组合数",
                "category": "排列组合",
            },
            {
                "id": "combination_nature",
                "name": "组合数性质",
                "formula": r"C_n^k = C_n^{n-k} \\ C_{n+1}^k = C_n^k + C_n^{k-1}",
                "description": "组合数的两个重要性质",
                "category": "排列组合",
            },
            {
                "id": "binomial_theorem",
                "name": "二项式定理",
                "formula": r"(a + b)^n = \sum_{k=0}^n C_n^k a^{n-k} b^k",
                "description": "二项式展开定理",
                "category": "二项式定理",
            },
            {
                "id": "binomial_general",
                "name": "二项式通项",
                "formula": r"T_{k+1} = C_n^k a^{n-k} b^k",
                "description": "二项展开式的第k+1项（通项公式）",
                "category": "二项式定理",
            },
            {
                "id": "classical_prob",
                "name": "古典概型",
                "formula": r"P(A) = \dfrac{m}{n} = \dfrac{\text{事件A包含的基本事件数}}{\text{基本事件总数}}",
                "description": "古典概型的概率计算公式",
                "category": "概率",
            },
            {
                "id": "conditional_prob",
                "name": "条件概率",
                "formula": r"P(A|B) = \dfrac{P(AB)}{P(B)}",
                "description": "在B发生的条件下A发生的概率",
                "category": "概率",
            },
            {
                "id": "bayes",
                "name": "贝叶斯公式",
                "formula": r"P(A|B) = \dfrac{P(B|A)P(A)}{P(B)}",
                "description": "贝叶斯定理，由结果推原因",
                "category": "概率",
            },
            {
                "id": "binomial_dist",
                "name": "二项分布",
                "formula": r"X \sim B(n, p) \\ P(X = k) = C_n^k p^k (1 - p)^{n-k} \\ E(X) = np, \quad D(X) = np(1 - p)",
                "description": "n次独立重复试验中成功k次的概率",
                "category": "概率分布",
            },
            {
                "id": "normal_dist",
                "name": "正态分布",
                "formula": r"X \sim N(\mu, \sigma^2) \\ f(x) = \dfrac{1}{\sqrt{2\pi}\sigma} e^{-\frac{(x-\mu)^2}{2\sigma^2}}",
                "description": "正态分布的概率密度函数",
                "category": "概率分布",
            },
            {
                "id": "normal_3sigma",
                "name": "3σ原则",
                "formula": r"P(\mu - \sigma < X < \mu + \sigma) \approx 68.3\% \\ P(\mu - 2\sigma < X < \mu + 2\sigma) \approx 95.4\% \\ P(\mu - 3\sigma < X < \mu + 3\sigma) \approx 99.7\%",
                "description": "正态分布的3σ原则",
                "category": "概率分布",
            },
            {
                "id": "expectation",
                "name": "数学期望",
                "formula": r"E(X) = \sum_{i=1}^n x_i p_i \\ E(aX + b) = aE(X) + b",
                "description": "离散型随机变量的数学期望",
                "category": "数字特征",
            },
            {
                "id": "variance",
                "name": "方差",
                "formula": r"D(X) = E[(X - E(X))^2] = \sum_{i=1}^n (x_i - E(X))^2 p_i \\ D(aX + b) = a^2 D(X)",
                "description": "随机变量的方差，反映数据的离散程度",
                "category": "数字特征",
            },
            {
                "id": "mean_formula",
                "name": "平均数",
                "formula": r"\bar{x} = \dfrac{x_1 + x_2 + \cdots + x_n}{n}",
                "description": "样本算术平均数",
                "category": "统计",
            },
            {
                "id": "variance_formula",
                "name": "样本方差",
                "formula": r"s^2 = \dfrac{1}{n - 1} \sum_{i=1}^n (x_i - \bar{x})^2",
                "description": "样本方差（除以n-1，无偏估计）",
                "category": "统计",
            },
        ],
    },

    # ─── 平面向量 ────────────────────────────────────────────────
    "vector": {
        "name": "平面向量",
        "icon": "➡️",
        "description": "向量运算、向量坐标、向量应用",
        "formulas": [
            {
                "id": "vector_add",
                "name": "向量加法",
                "formula": r"\vec{a} + \vec{b} = (x_1 + x_2, y_1 + y_2)",
                "description": "向量加法的坐标运算",
                "category": "向量运算",
            },
            {
                "id": "vector_dot",
                "name": "向量数量积",
                "formula": r"\vec{a} \cdot \vec{b} = |\vec{a}||\vec{b}|\cos\theta = x_1x_2 + y_1y_2",
                "description": "向量的数量积（点积），结果是数量",
                "category": "向量运算",
            },
            {
                "id": "vector_magnitude",
                "name": "向量的模",
                "formula": r"|\vec{a}| = \sqrt{x^2 + y^2} = \sqrt{\vec{a} \cdot \vec{a}}",
                "description": "向量的长度（模）",
                "category": "向量运算",
            },
            {
                "id": "vector_angle",
                "name": "向量夹角",
                "formula": r"\cos \theta = \dfrac{\vec{a} \cdot \vec{b}}{|\vec{a}| \cdot |\vec{b}|} = \dfrac{x_1x_2 + y_1y_2}{\sqrt{x_1^2 + y_1^2} \cdot \sqrt{x_2^2 + y_2^2}}",
                "description": "两个向量的夹角余弦值",
                "category": "向量运算",
            },
            {
                "id": "vector_parallel",
                "name": "向量平行",
                "formula": r"\vec{a} \parallel \vec{b} \Leftrightarrow x_1y_2 = x_2y_1",
                "description": "两向量平行的充要条件",
                "category": "向量关系",
            },
            {
                "id": "vector_perpendicular",
                "name": "向量垂直",
                "formula": r"\vec{a} \perp \vec{b} \Leftrightarrow \vec{a} \cdot \vec{b} = 0 \Leftrightarrow x_1x_2 + y_1y_2 = 0",
                "description": "两向量垂直的充要条件",
                "category": "向量关系",
            },
            {
                "id": "vector_projection",
                "name": "向量投影",
                "formula": r"\text{投影：} |\vec{a}|\cos\theta = \dfrac{\vec{a} \cdot \vec{b}}{|\vec{b}|}",
                "description": "向量a在向量b方向上的投影",
                "category": "向量应用",
            },
        ],
    },

    # ─── 复数 ────────────────────────────────────────────────
    "complex": {
        "name": "复数",
        "icon": "🔮",
        "description": "复数运算、复数的几何意义",
        "formulas": [
            {
                "id": "complex_def",
                "name": "复数定义",
                "formula": r"z = a + bi \quad (a, b \in \mathbb{R}) \\ \text{实部：} \text{Re}(z) = a, \quad \text{虚部：} \text{Im}(z) = b",
                "description": "复数的代数形式",
                "category": "复数基础",
            },
            {
                "id": "complex_ops",
                "name": "复数运算",
                "formula": r"\begin{aligned} (a+bi) + (c+di) &= (a+c) + (b+d)i \\ (a+bi) - (c+di) &= (a-c) + (b-d)i \\ (a+bi)(c+di) &= (ac-bd) + (ad+bc)i \end{aligned}",
                "description": "复数的四则运算",
                "category": "复数运算",
            },
            {
                "id": "complex_conjugate",
                "name": "共轭复数",
                "formula": r"\bar{z} = a - bi \\ z \cdot \bar{z} = a^2 + b^2 = |z|^2",
                "description": "复数的共轭，实部相同虚部相反",
                "category": "复数运算",
            },
            {
                "id": "complex_modulus",
                "name": "复数的模",
                "formula": r"|z| = |a + bi| = \sqrt{a^2 + b^2}",
                "description": "复数的模，即复平面上对应点到原点的距离",
                "category": "复数运算",
            },
            {
                "id": "complex_division",
                "name": "复数除法",
                "formula": r"\dfrac{a+bi}{c+di} = \dfrac{(a+bi)(c-di)}{c^2 + d^2}",
                "description": "复数除法，分子分母同乘分母的共轭复数",
                "category": "复数运算",
            },
            {
                "id": "i_powers",
                "name": "i的幂次",
                "formula": r"i^1 = i, \, i^2 = -1, \, i^3 = -i, \, i^4 = 1 \\ \text{周期为4}",
                "description": "虚数单位i的幂的周期性",
                "category": "复数性质",
            },
        ],
    },
}


def list_formula_categories() -> dict[str, Any]:
    """列出所有公式分类。"""
    categories = []
    for cat_id, cat in FORMULA_LIBRARY.items():
        categories.append({
            "id": cat_id,
            "name": cat["name"],
            "icon": cat["icon"],
            "description": cat["description"],
            "formula_count": len(cat["formulas"]),
        })
    return {
        "categories": categories,
        "total_formulas": sum(len(cat["formulas"]) for cat in FORMULA_LIBRARY.values()),
    }


def get_formulas_by_category(category_id: str) -> dict[str, Any]:
    """获取指定分类的所有公式。"""
    if category_id not in FORMULA_LIBRARY:
        return {"success": False, "error": f"分类 {category_id} 不存在"}

    cat = FORMULA_LIBRARY[category_id]

    # 按子分类分组
    subcategories = {}
    for formula in cat["formulas"]:
        subcat = formula.get("category", "其他")
        if subcat not in subcategories:
            subcategories[subcat] = []
        subcategories[subcat].append(formula)

    return {
        "success": True,
        "category_id": category_id,
        "name": cat["name"],
        "icon": cat["icon"],
        "description": cat["description"],
        "formulas": cat["formulas"],
        "subcategories": subcategories,
    }


def search_formulas(keyword: str) -> dict[str, Any]:
    """搜索公式。"""
    keyword = keyword.lower()
    results = []

    for cat_id, cat in FORMULA_LIBRARY.items():
        for formula in cat["formulas"]:
            if (keyword in formula["name"].lower() or
                keyword in formula["description"].lower() or
                keyword in cat["name"].lower()):
                results.append({
                    **formula,
                    "category_id": cat_id,
                    "category_name": cat["name"],
                })

    return {
        "success": True,
        "keyword": keyword,
        "results": results,
        "count": len(results),
    }


def get_formula_by_id(formula_id: str) -> dict[str, Any]:
    """根据ID获取公式详情。"""
    for cat_id, cat in FORMULA_LIBRARY.items():
        for formula in cat["formulas"]:
            if formula["id"] == formula_id:
                return {
                    "success": True,
                    **formula,
                    "category_id": cat_id,
                    "category_name": cat["name"],
                }
    return {"success": False, "error": f"公式 {formula_id} 不存在"}
