"""高中数学公式大全。

按知识点分类的高中数学公式手册，支持搜索和分类浏览。
"""

from __future__ import annotations

from typing import Any


# ═══════════════════════════════════════
#  公式数据
# ═══════════════════════════════════════

FORMULAS = {
    # 集合与逻辑
    "set_logic": {
        "name": "集合与常用逻辑用语",
        "category": "基础",
        "formulas": [
            {
                "id": "set_intersection",
                "name": "交集",
                "formula": "$A \\cap B = \\{x \\mid x \\in A \\text{ 且 } x \\in B\\}$",
                "description": "由所有既属于集合A又属于集合B的元素所组成的集合",
                "example": "若 $A=\\{1,2,3\\}, B=\\{2,3,4\\}$，则 $A \\cap B = \\{2,3\\}$",
            },
            {
                "id": "set_union",
                "name": "并集",
                "formula": "$A \\cup B = \\{x \\mid x \\in A \\text{ 或 } x \\in B\\}$",
                "description": "由所有属于集合A或属于集合B的元素所组成的集合",
                "example": "若 $A=\\{1,2,3\\}, B=\\{2,3,4\\}$，则 $A \\cup B = \\{1,2,3,4\\}$",
            },
            {
                "id": "set_complement",
                "name": "补集",
                "formula": "$\\complement_U A = \\{x \\mid x \\in U \\text{ 且 } x \\notin A\\}$",
                "description": "全集U中不属于集合A的所有元素组成的集合",
                "example": "若 $U=\\{1,2,3,4,5\\}, A=\\{1,2\\}$，则 $\\complement_U A = \\{3,4,5\\}$",
            },
            {
                "id": "de_morgan",
                "name": "德摩根定律",
                "formula": "$\\complement_U(A \\cap B) = \\complement_U A \\cup \\complement_U B$; $\\complement_U(A \\cup B) = \\complement_U A \\cap \\complement_U B$",
                "description": "交集的补集等于补集的并集，并集的补集等于补集的交集",
                "example": "",
            },
            {
                "id": "sufficient_condition",
                "name": "充分条件",
                "formula": "若 $p \\Rightarrow q$，则 $p$ 是 $q$ 的充分条件",
                "description": "有p必有q，p成立足以保证q成立",
                "example": "$x>2$ 是 $x>0$ 的充分条件",
            },
            {
                "id": "necessary_condition",
                "name": "必要条件",
                "formula": "若 $q \\Rightarrow p$，则 $p$ 是 $q$ 的必要条件",
                "description": "无p必无q，p成立是q成立必不可少的",
                "example": "$x>0$ 是 $x>2$ 的必要条件",
            },
        ],
    },

    # 函数
    "functions": {
        "name": "函数",
        "category": "函数",
        "formulas": [
            {
                "id": "function_definition",
                "name": "函数定义",
                "formula": "$f: A \\to B$, $y = f(x)$",
                "description": "设A、B是非空的数集，如果按照某种确定的对应关系f，使对于集合A中的任意一个数x，在集合B中都有唯一确定的数f(x)和它对应",
                "example": "$f(x) = x^2$",
            },
            {
                "id": "function_domain",
                "name": "定义域",
                "formula": "使函数有意义的自变量x的取值范围",
                "description": "分母不为零、偶次根号下非负、对数真数大于零等",
                "example": "$f(x)=\\dfrac{1}{x}$ 的定义域是 $x \\neq 0$",
            },
            {
                "id": "function_range",
                "name": "值域",
                "formula": "函数值y的取值范围",
                "description": "函数在定义域上所有函数值组成的集合",
                "example": "$f(x)=x^2$ 的值域是 $[0, +\\infty)$",
            },
            {
                "id": "function_odd",
                "name": "奇函数",
                "formula": "$f(-x) = -f(x)$",
                "description": "图像关于原点对称，定义域关于原点对称",
                "example": "$f(x) = x^3$ 是奇函数",
            },
            {
                "id": "function_even",
                "name": "偶函数",
                "formula": "$f(-x) = f(x)$",
                "description": "图像关于y轴对称，定义域关于原点对称",
                "example": "$f(x) = x^2$ 是偶函数",
            },
            {
                "id": "function_inverse",
                "name": "反函数",
                "formula": "$y = f^{-1}(x) \\Leftrightarrow x = f(y)$",
                "description": "原函数与反函数的图像关于直线y=x对称",
                "example": "$y=2x$ 的反函数是 $y=\\dfrac{x}{2}$",
            },
        ],
    },

    # 基本初等函数
    "elementary_functions": {
        "name": "基本初等函数",
        "category": "函数",
        "formulas": [
            {
                "id": "exponential_func",
                "name": "指数函数",
                "formula": "$y = a^x$ ($a > 0$, $a \\neq 1$)",
                "description": "定义域R，值域(0,+∞)，过定点(0,1)",
                "example": "$y = 2^x$, $y = \\left(\\dfrac{1}{2}\\right)^x$",
            },
            {
                "id": "exponential_properties",
                "name": "指数运算性质",
                "formula": "$a^m \\cdot a^n = a^{m+n}$; $a^m \\div a^n = a^{m-n}$; $(a^m)^n = a^{mn}$; $(ab)^n = a^n b^n$",
                "description": "指数运算法则",
                "example": "$2^3 \\times 2^2 = 2^5 = 32$",
            },
            {
                "id": "logarithmic_func",
                "name": "对数函数",
                "formula": "$y = \\log_a x$ ($a > 0$, $a \\neq 1$)",
                "description": "定义域(0,+∞)，值域R，过定点(1,0)",
                "example": "$y = \\log_2 x$, $y = \\ln x$",
            },
            {
                "id": "logarithmic_properties",
                "name": "对数运算性质",
                "formula": "$\\log_a(MN) = \\log_a M + \\log_a N$; $\\log_a(M/N) = \\log_a M - \\log_a N$; $\\log_a M^n = n \\cdot \\log_a M$",
                "description": "对数运算法则",
                "example": "$\\log_2(8 \\times 4) = \\log_2 8 + \\log_2 4 = 3 + 2 = 5$",
            },
            {
                "id": "change_base",
                "name": "换底公式",
                "formula": "$\\log_a b = \\dfrac{\\log_c b}{\\log_c a}$",
                "description": "可以将任意底数的对数转换为以c为底的对数",
                "example": "$\\log_2 3 = \\dfrac{\\ln 3}{\\ln 2}$",
            },
            {
                "id": "power_func",
                "name": "幂函数",
                "formula": "$y = x^\\alpha$ ($\\alpha$ 为常数)",
                "description": "底数是自变量，指数是常数",
                "example": "$y = x^2$, $y = x^3$, $y = \\sqrt{x}$",
            },
        ],
    },

    # 三角函数
    "trigonometry": {
        "name": "三角函数",
        "category": "三角函数",
        "formulas": [
            {
                "id": "sin_def",
                "name": "正弦定义",
                "formula": "$\\sin \\alpha = \\dfrac{y}{r}$",
                "description": "在直角三角形中，锐角的正弦等于对边与斜边的比",
                "example": "$\\sin 30^\\circ = \\dfrac{1}{2}$",
            },
            {
                "id": "cos_def",
                "name": "余弦定义",
                "formula": "$\\cos \\alpha = \\dfrac{x}{r}$",
                "description": "在直角三角形中，锐角的余弦等于邻边与斜边的比",
                "example": "$\\cos 60^\\circ = \\dfrac{1}{2}$",
            },
            {
                "id": "tan_def",
                "name": "正切定义",
                "formula": "$\\tan \\alpha = \\dfrac{y}{x}$",
                "description": "在直角三角形中，锐角的正切等于对边与邻边的比",
                "example": "$\\tan 45^\\circ = 1$",
            },
            {
                "id": "pythagorean_identity",
                "name": "同角三角函数基本关系",
                "formula": "$\\sin^2 \\alpha + \\cos^2 \\alpha = 1$; $\\tan \\alpha = \\dfrac{\\sin \\alpha}{\\cos \\alpha}$",
                "description": "平方关系和商数关系",
                "example": "",
            },
            {
                "id": "induction_formulas",
                "name": "诱导公式",
                "formula": "$\\sin(\\pi - \\alpha) = \\sin \\alpha$; $\\cos(\\pi - \\alpha) = -\\cos \\alpha$; $\\sin(-\\alpha) = -\\sin \\alpha$; $\\cos(-\\alpha) = \\cos \\alpha$",
                "description": "奇变偶不变，符号看象限",
                "example": "$\\sin(180^\\circ - 30^\\circ) = \\sin 30^\\circ = 1/2$",
            },
            {
                "id": "sin_addition",
                "name": "两角和与差的正弦",
                "formula": "$\\sin(\\alpha + \\beta) = \\sin \\alpha \\cos \\beta + \\cos \\alpha \\sin \\beta$; $\\sin(\\alpha - \\beta) = \\sin \\alpha \\cos \\beta - \\cos \\alpha \\sin \\beta$",
                "description": "正弦的和角公式与差角公式",
                "example": "$\\sin 75^\\circ = \\sin(45^\\circ + 30^\\circ)$",
            },
            {
                "id": "cos_addition",
                "name": "两角和与差的余弦",
                "formula": "$\\cos(\\alpha + \\beta) = \\cos \\alpha \\cos \\beta - \\sin \\alpha \\sin \\beta$; $\\cos(\\alpha - \\beta) = \\cos \\alpha \\cos \\beta + \\sin \\alpha \\sin \\beta$",
                "description": "余弦的和角公式与差角公式",
                "example": "$\\cos 15^\\circ = \\cos(45^\\circ - 30^\\circ)$",
            },
            {
                "id": "double_angle",
                "name": "二倍角公式",
                "formula": "$\\sin 2\\alpha = 2 \\sin \\alpha \\cos \\alpha$; $\\cos 2\\alpha = \\cos^2 \\alpha - \\sin^2 \\alpha = 2\\cos^2 \\alpha - 1 = 1 - 2\\sin^2 \\alpha$; $\\tan 2\\alpha = \\dfrac{2\\tan \\alpha}{1 - \\tan^2 \\alpha}$",
                "description": "二倍角的正弦、余弦、正切公式",
                "example": "$\\sin 60^\\circ = 2 \\sin 30^\\circ \\cos 30^\\circ$",
            },
            {
                "id": "sine_theorem",
                "name": "正弦定理",
                "formula": "$\\dfrac{a}{\\sin A} = \\dfrac{b}{\\sin B} = \\dfrac{c}{\\sin C} = 2R$",
                "description": "在任意三角形中，各边和它所对角的正弦的比相等，等于外接圆直径",
                "example": "",
            },
            {
                "id": "cosine_theorem",
                "name": "余弦定理",
                "formula": "$a^2 = b^2 + c^2 - 2bc \\cos A$; $b^2 = a^2 + c^2 - 2ac \\cos B$; $c^2 = a^2 + b^2 - 2ab \\cos C$",
                "description": "三角形任何一边的平方等于其他两边平方的和减去这两边与它们夹角的余弦的积的两倍",
                "example": "",
            },
            {
                "id": "triangle_area_sin",
                "name": "三角形面积公式",
                "formula": "$S = \\dfrac{1}{2} ab \\sin C = \\dfrac{1}{2} bc \\sin A = \\dfrac{1}{2} ac \\sin B$",
                "description": "已知两边及其夹角求三角形面积",
                "example": "",
            },
        ],
    },

    # 数列
    "sequences": {
        "name": "数列",
        "category": "数列",
        "formulas": [
            {
                "id": "arithmetic_seq",
                "name": "等差数列通项公式",
                "formula": "$a_n = a_1 + (n-1)d$",
                "description": "a₁为首项，d为公差，n为项数",
                "example": "首项为1，公差为2的等差数列：$a_n = 1 + 2(n-1) = 2n-1$",
            },
            {
                "id": "arithmetic_sum",
                "name": "等差数列前n项和",
                "formula": "$S_n = \\dfrac{n(a_1+a_n)}{2} = na_1 + \\dfrac{n(n-1)d}{2}$",
                "description": "等差数列的前n项和公式",
                "example": "$1+2+3+\\cdots+100 = \\dfrac{100 \\times 101}{2} = 5050$",
            },
            {
                "id": "arithmetic_mid",
                "name": "等差中项",
                "formula": "$A = \\dfrac{a+b}{2}$",
                "description": "若a,A,b成等差数列，则A叫做a与b的等差中项",
                "example": "",
            },
            {
                "id": "geometric_seq",
                "name": "等比数列通项公式",
                "formula": "$a_n = a_1 \\cdot q^{n-1}$",
                "description": "a₁为首项，q为公比，n为项数",
                "example": "首项为1，公比为2的等比数列：$a_n = 2^{n-1}$",
            },
            {
                "id": "geometric_sum",
                "name": "等比数列前n项和",
                "formula": "$S_n = \\dfrac{a_1(1-q^n)}{1-q} \\; (q \\neq 1)$; $S_n = na_1 \\; (q=1)$",
                "description": "等比数列的前n项和公式",
                "example": "$1+2+4+8+\\cdots+2^{n-1} = 2^n - 1$",
            },
            {
                "id": "geometric_mid",
                "name": "等比中项",
                "formula": "$G = \\pm \\sqrt{ab}$",
                "description": "若a,G,b成等比数列，则G叫做a与b的等比中项",
                "example": "",
            },
        ],
    },

    # 不等式
    "inequalities": {
        "name": "不等式",
        "category": "不等式",
        "formulas": [
            {
                "id": "am_gm",
                "name": "基本不等式（均值不等式）",
                "formula": "$a + b \\ge 2\\sqrt{ab}$ ($a, b > 0$)，当且仅当 $a = b$ 时取等号",
                "description": "两个正数的算术平均数大于等于它们的几何平均数",
                "example": "$x + \\dfrac{1}{x} \\ge 2$ ($x > 0$)",
            },
            {
                "id": "am_gm_3",
                "name": "三元均值不等式",
                "formula": "$a + b + c \\ge 3\\sqrt[3]{abc}$ ($a, b, c > 0$)，当且仅当 $a = b = c$ 时取等号",
                "description": "三个正数的算术平均数大于等于它们的几何平均数",
                "example": "",
            },
            {
                "id": "cauchy",
                "name": "柯西不等式",
                "formula": "$(a^2+b^2)(c^2+d^2) \\ge (ac+bd)^2$",
                "description": "二维形式的柯西不等式",
                "example": "",
            },
            {
                "id": "triangle_inequality",
                "name": "绝对值三角不等式",
                "formula": "$|a| - |b| \\le |a \\pm b| \\le |a| + |b|$",
                "description": "绝对值的三角不等式",
                "example": "",
            },
        ],
    },

    # 立体几何
    "solid_geometry": {
        "name": "立体几何",
        "category": "几何",
        "formulas": [
            {
                "id": "prism_volume",
                "name": "棱柱体积",
                "formula": "$V = S_\\text{底} \\cdot h$",
                "description": "棱柱的体积等于底面积乘以高",
                "example": "",
            },
            {
                "id": "pyramid_volume",
                "name": "棱锥体积",
                "formula": "$V = \\dfrac{1}{3} S_\\text{底} \\cdot h$",
                "description": "棱锥的体积等于底面积乘以高的三分之一",
                "example": "",
            },
            {
                "id": "cylinder_volume",
                "name": "圆柱体积",
                "formula": "$V = \\pi r^2 h$",
                "description": "圆柱的体积等于底面积乘以高",
                "example": "",
            },
            {
                "id": "cone_volume",
                "name": "圆锥体积",
                "formula": "$V = \\dfrac{1}{3} \\pi r^2 h$",
                "description": "圆锥的体积等于底面积乘以高的三分之一",
                "example": "",
            },
            {
                "id": "sphere_volume",
                "name": "球的体积",
                "formula": "$V = \\dfrac{4}{3} \\pi R^3$",
                "description": "球的体积公式",
                "example": "",
            },
            {
                "id": "sphere_surface",
                "name": "球的表面积",
                "formula": "$S = 4\\pi R^2$",
                "description": "球的表面积公式",
                "example": "",
            },
        ],
    },

    # 平面解析几何
    "analytic_geometry": {
        "name": "平面解析几何",
        "category": "几何",
        "formulas": [
            {
                "id": "distance_formula",
                "name": "两点间距离公式",
                "formula": "$|AB| = \\sqrt{(x_2-x_1)^2 + (y_2-y_1)^2}$",
                "description": "平面上两点A(x₁,y₁)和B(x₂,y₂)之间的距离",
                "example": "",
            },
            {
                "id": "midpoint_formula",
                "name": "中点坐标公式",
                "formula": "$M\\left(\\dfrac{x_1+x_2}{2},\\; \\dfrac{y_1+y_2}{2}\\right)$",
                "description": "线段AB的中点M的坐标",
                "example": "",
            },
            {
                "id": "slope_formula",
                "name": "斜率公式",
                "formula": "$k = \\dfrac{y_2-y_1}{x_2-x_1} = \\tan \\alpha$",
                "description": "过两点的直线的斜率，α为倾斜角",
                "example": "",
            },
            {
                "id": "line_point_slope",
                "name": "直线点斜式",
                "formula": "$y - y_0 = k(x - x_0)$",
                "description": "已知直线过点(x₀,y₀)且斜率为k",
                "example": "",
            },
            {
                "id": "line_slope_intercept",
                "name": "直线斜截式",
                "formula": "$y = kx + b$",
                "description": "已知直线斜率为k，在y轴上的截距为b",
                "example": "",
            },
            {
                "id": "line_general",
                "name": "直线一般式",
                "formula": "$Ax + By + C = 0$",
                "description": "直线的一般式方程",
                "example": "",
            },
            {
                "id": "point_line_distance",
                "name": "点到直线距离",
                "formula": "$d = \\dfrac{|Ax_0 + By_0 + C|}{\\sqrt{A^2 + B^2}}$",
                "description": "点(x₀,y₀)到直线Ax+By+C=0的距离",
                "example": "",
            },
            {
                "id": "circle_standard",
                "name": "圆的标准方程",
                "formula": "$(x-a)^2 + (y-b)^2 = r^2$",
                "description": "圆心为(a,b)，半径为r的圆的方程",
                "example": "",
            },
            {
                "id": "circle_general",
                "name": "圆的一般方程",
                "formula": "$x^2 + y^2 + Dx + Ey + F = 0$ ($D^2+E^2-4F>0$)",
                "description": "圆的一般式方程",
                "example": "",
            },
            {
                "id": "ellipse_standard",
                "name": "椭圆标准方程",
                "formula": "$\\dfrac{x^2}{a^2} + \\dfrac{y^2}{b^2} = 1$ ($a>b>0$)",
                "description": "焦点在x轴上的椭圆标准方程",
                "example": "",
            },
            {
                "id": "ellipse_properties",
                "name": "椭圆性质",
                "formula": "长轴 $2a$，短轴 $2b$，焦距 $2c$，$c^2 = a^2 - b^2$，离心率 $e = \\dfrac{c}{a}$ ($0<e<1$)",
                "description": "椭圆的基本性质",
                "example": "",
            },
            {
                "id": "hyperbola_standard",
                "name": "双曲线标准方程",
                "formula": "$\\dfrac{x^2}{a^2} - \\dfrac{y^2}{b^2} = 1$ ($a>0, b>0$)",
                "description": "焦点在x轴上的双曲线标准方程",
                "example": "",
            },
            {
                "id": "hyperbola_properties",
                "name": "双曲线性质",
                "formula": "实轴 $2a$，虚轴 $2b$，焦距 $2c$，$c^2 = a^2 + b^2$，离心率 $e = \\dfrac{c}{a}$ ($e>1$)，渐近线 $y = \\pm \\dfrac{b}{a}x$",
                "description": "双曲线的基本性质",
                "example": "",
            },
            {
                "id": "parabola_standard",
                "name": "抛物线标准方程",
                "formula": "$y^2 = 2px$ ($p>0$)",
                "description": "开口向右的抛物线标准方程，焦点(p/2,0)，准线x=-p/2",
                "example": "",
            },
        ],
    },

    # 导数
    "derivatives": {
        "name": "导数及其应用",
        "category": "微积分",
        "formulas": [
            {
                "id": "derivative_def",
                "name": "导数定义",
                "formula": "$f'(x_0) = \\lim_{\\Delta x \\to 0} \\dfrac{f(x_0+\\Delta x) - f(x_0)}{\\Delta x}$",
                "description": "函数在x₀处的导数，即函数在该点处的瞬时变化率",
                "example": "",
            },
            {
                "id": "derivative_geometric",
                "name": "导数几何意义",
                "formula": "$k = f'(x_0)$",
                "description": "函数y=f(x)在点x₀处的导数就是曲线在该点处切线的斜率",
                "example": "",
            },
            {
                "id": "derivative_constant",
                "name": "常数的导数",
                "formula": "$C' = 0$ ($C$ 为常数)",
                "description": "常数的导数为零",
                "example": "$5' = 0$",
            },
            {
                "id": "derivative_power",
                "name": "幂函数的导数",
                "formula": "$(x^n)' = n x^{n-1}$",
                "description": "幂函数的求导公式",
                "example": "$(x^3)' = 3x^2$",
            },
            {
                "id": "derivative_sin",
                "name": "正弦函数的导数",
                "formula": "$(\\sin x)' = \\cos x$",
                "description": "正弦函数的导数是余弦函数",
                "example": "",
            },
            {
                "id": "derivative_cos",
                "name": "余弦函数的导数",
                "formula": "$(\\cos x)' = -\\sin x$",
                "description": "余弦函数的导数是负的正弦函数",
                "example": "",
            },
            {
                "id": "derivative_exp",
                "name": "指数函数的导数",
                "formula": "$(e^x)' = e^x$; $(a^x)' = a^x \\ln a$",
                "description": "指数函数的求导公式",
                "example": "",
            },
            {
                "id": "derivative_ln",
                "name": "对数函数的导数",
                "formula": "$(\\ln x)' = \\dfrac{1}{x}$; $(\\log_a x)' = \\dfrac{1}{x \\ln a}$",
                "description": "对数函数的求导公式",
                "example": "",
            },
            {
                "id": "derivative_sum",
                "name": "和差的导数",
                "formula": "$[f(x) \\pm g(x)]' = f'(x) \\pm g'(x)$",
                "description": "两个函数和或差的导数等于它们导数的和或差",
                "example": "",
            },
            {
                "id": "derivative_product",
                "name": "积的导数",
                "formula": "$[f(x) \\cdot g(x)]' = f'(x)g(x) + f(x)g'(x)$",
                "description": "两个函数乘积的导数",
                "example": "",
            },
            {
                "id": "derivative_quotient",
                "name": "商的导数",
                "formula": "$\\left[\\dfrac{f(x)}{g(x)}\\right]' = \\dfrac{f'(x)g(x) - f(x)g'(x)}{g^2(x)}$",
                "description": "两个函数商的导数",
                "example": "",
            },
            {
                "id": "derivative_chain",
                "name": "复合函数求导（链式法则）",
                "formula": "$y'_x = y'_u \\cdot u'_x$",
                "description": "复合函数对自变量的导数等于已知函数对中间变量的导数乘以中间变量对自变量的导数",
                "example": "",
            },
            {
                "id": "monotonicity",
                "name": "函数单调性与导数",
                "formula": "$f'(x) > 0 \\Rightarrow f(x)$ 单调递增; $f'(x) < 0 \\Rightarrow f(x)$ 单调递减",
                "description": "在某个区间内，导数的符号决定函数的单调性",
                "example": "",
            },
            {
                "id": "extremum",
                "name": "函数极值",
                "formula": "$f'(x_0) = 0$ 且左右导数异号 $\\Rightarrow x_0$ 是极值点",
                "description": "导数为零的点不一定是极值点，需要判断左右导数符号是否改变",
                "example": "",
            },
        ],
    },

    # 积分
    "integrals": {
        "name": "积分",
        "category": "微积分",
        "formulas": [
            {
                "id": "indefinite_integral",
                "name": "不定积分定义",
                "formula": "$\\int f(x) \\, dx = F(x) + C$",
                "description": "函数f(x)的全体原函数叫做f(x)的不定积分，C为积分常数",
                "example": "",
            },
            {
                "id": "integral_power",
                "name": "幂函数积分",
                "formula": "$\\int x^n \\, dx = \\dfrac{x^{n+1}}{n+1} + C$ ($n \\neq -1$)",
                "description": "幂函数的积分公式",
                "example": "$\\int x^2 \\, dx = \\dfrac{x^3}{3} + C$",
            },
            {
                "id": "integral_1_x",
                "name": "1/x的积分",
                "formula": "$\\int \\dfrac{1}{x} \\, dx = \\ln|x| + C$",
                "description": "1/x的积分是自然对数",
                "example": "",
            },
            {
                "id": "integral_exp",
                "name": "指数函数积分",
                "formula": "$\\int e^x \\, dx = e^x + C$; $\\int a^x \\, dx = \\dfrac{a^x}{\\ln a} + C$",
                "description": "指数函数的积分公式",
                "example": "",
            },
            {
                "id": "integral_sin",
                "name": "正弦函数积分",
                "formula": "$\\int \\sin x \\, dx = -\\cos x + C$",
                "description": "正弦函数的积分",
                "example": "",
            },
            {
                "id": "integral_cos",
                "name": "余弦函数积分",
                "formula": "$\\int \\cos x \\, dx = \\sin x + C$",
                "description": "余弦函数的积分",
                "example": "",
            },
            {
                "id": "definite_integral",
                "name": "定积分定义",
                "formula": "$\\int_a^b f(x) \\, dx = \\lim_{n \\to \\infty} \\sum_{i=1}^n f(\\xi_i) \\Delta x$",
                "description": "定积分是积分和的极限",
                "example": "",
            },
            {
                "id": "newton_leibniz",
                "name": "牛顿-莱布尼茨公式",
                "formula": "$\\int_a^b f(x) \\, dx = F(b) - F(a)$",
                "description": "微积分基本定理，定积分等于原函数在上下限处的函数值之差",
                "example": "$\\int_0^1 x^2 \\, dx = \\left[ \\dfrac{x^3}{3} \\right]_0^1 = \\dfrac{1}{3}$",
            },
            {
                "id": "integral_geometry",
                "name": "定积分几何意义",
                "formula": "$S = \\int_a^b f(x) \\, dx$",
                "description": "由曲线y=f(x)、直线x=a、x=b和x轴围成的曲边梯形的面积",
                "example": "",
            },
        ],
    },

    # 概率统计
    "probability_stats": {
        "name": "概率与统计",
        "category": "概率统计",
        "formulas": [
            {
                "id": "classical_prob",
                "name": "古典概型",
                "formula": "$P(A) = \\dfrac{m}{n}$",
                "description": "事件A包含的基本事件数m除以基本事件总数n",
                "example": "掷骰子出现偶数点的概率 $= 3/6 = 1/2$",
            },
            {
                "id": "mutually_exclusive",
                "name": "互斥事件概率加法",
                "formula": "$P(A \\cup B) = P(A) + P(B)$",
                "description": "若A、B互斥，则并事件的概率等于概率之和",
                "example": "",
            },
            {
                "id": "opposite_event",
                "name": "对立事件概率",
                "formula": "$P(\\bar{A}) = 1 - P(A)$",
                "description": "对立事件的概率之和为1",
                "example": "",
            },
            {
                "id": "independent_events",
                "name": "相互独立事件概率乘法",
                "formula": "$P(AB) = P(A) \\cdot P(B)$",
                "description": "若A、B相互独立，则交事件的概率等于概率之积",
                "example": "",
            },
            {
                "id": "conditional_prob",
                "name": "条件概率",
                "formula": "$P(A \\mid B) = \\dfrac{P(AB)}{P(B)}$",
                "description": "在事件B发生的条件下，事件A发生的概率",
                "example": "",
            },
            {
                "id": "binomial_dist",
                "name": "二项分布",
                "formula": "$P(X=k) = C_n^k \\, p^k (1-p)^{n-k}$",
                "description": "n次独立重复试验中，事件A恰好发生k次的概率",
                "example": "",
            },
            {
                "id": "binomial_expectation",
                "name": "二项分布期望方差",
                "formula": "$E(X) = np$; $D(X) = np(1-p)$",
                "description": "二项分布的期望和方差",
                "example": "",
            },
            {
                "id": "normal_dist",
                "name": "正态分布",
                "formula": "$f(x) = \\dfrac{1}{\\sigma \\sqrt{2\\pi}} \\, e^{-\\frac{(x-\\mu)^2}{2\\sigma^2}}$",
                "description": "正态分布的概率密度函数，μ为均值，σ为标准差",
                "example": "",
            },
            {
                "id": "normal_3sigma",
                "name": "3σ原则",
                "formula": "$P(\\mu-\\sigma < X < \\mu+\\sigma) \\approx 68.3\\%$; $P(\\mu-2\\sigma < X < \\mu+2\\sigma) \\approx 95.4\\%$; $P(\\mu-3\\sigma < X < \\mu+3\\sigma) \\approx 99.7\\%$",
                "description": "正态分布中，几乎所有数据都落在3σ范围内",
                "example": "",
            },
            {
                "id": "mean_formula",
                "name": "平均数",
                "formula": "$\\bar{x} = \\dfrac{x_1+x_2+\\cdots+x_n}{n}$",
                "description": "算术平均数",
                "example": "",
            },
            {
                "id": "variance_formula",
                "name": "方差",
                "formula": "$s^2 = \\dfrac{\\sum_{i=1}^n (x_i - \\bar{x})^2}{n}$",
                "description": "总体方差，衡量数据的离散程度",
                "example": "",
            },
            {
                "id": "std_dev_formula",
                "name": "标准差",
                "formula": "$s = \\sqrt{\\dfrac{\\sum_{i=1}^n (x_i - \\bar{x})^2}{n}}$",
                "description": "方差的算术平方根",
                "example": "",
            },
        ],
    },

    # 向量
    "vectors": {
        "name": "平面向量",
        "category": "向量",
        "formulas": [
            {
                "id": "vector_addition",
                "name": "向量加法",
                "formula": "$\\vec{a} + \\vec{b} = (x_1+x_2, \\, y_1+y_2)$",
                "description": "向量加法的坐标运算",
                "example": "",
            },
            {
                "id": "vector_subtraction",
                "name": "向量减法",
                "formula": "$\\vec{a} - \\vec{b} = (x_1-x_2, \\, y_1-y_2)$",
                "description": "向量减法的坐标运算",
                "example": "",
            },
            {
                "id": "vector_scalar",
                "name": "数乘向量",
                "formula": "$\\lambda \\vec{a} = (\\lambda x, \\, \\lambda y)$",
                "description": "实数与向量的积",
                "example": "",
            },
            {
                "id": "vector_dot",
                "name": "向量数量积（点积）",
                "formula": "$\\vec{a} \\cdot \\vec{b} = |\\vec{a}| \\, |\\vec{b}| \\cos \\theta = x_1 x_2 + y_1 y_2$",
                "description": "两个向量的数量积等于它们的模乘以夹角的余弦",
                "example": "",
            },
            {
                "id": "vector_magnitude",
                "name": "向量的模",
                "formula": "$|\\vec{a}| = \\sqrt{x^2 + y^2}$",
                "description": "向量的长度（模）",
                "example": "",
            },
            {
                "id": "vector_parallel",
                "name": "向量平行",
                "formula": "$\\vec{a} \\parallel \\vec{b} \\Leftrightarrow x_1 y_2 = x_2 y_1$",
                "description": "两个向量平行的充要条件",
                "example": "",
            },
            {
                "id": "vector_perpendicular",
                "name": "向量垂直",
                "formula": "$\\vec{a} \\perp \\vec{b} \\Leftrightarrow \\vec{a} \\cdot \\vec{b} = 0 \\Leftrightarrow x_1 x_2 + y_1 y_2 = 0$",
                "description": "两个向量垂直的充要条件是数量积为零",
                "example": "",
            },
            {
                "id": "vector_angle",
                "name": "向量夹角公式",
                "formula": "$\\cos \\theta = \\dfrac{\\vec{a} \\cdot \\vec{b}}{|\\vec{a}| \\, |\\vec{b}|}$",
                "description": "两个向量夹角的余弦值",
                "example": "",
            },
        ],
    },

    # 复数
    "complex_numbers": {
        "name": "复数",
        "category": "复数",
        "formulas": [
            {
                "id": "complex_def",
                "name": "复数定义",
                "formula": "$z = a + bi$ ($a, b \\in \\mathbb{R}$)",
                "description": "a为实部，b为虚部，i为虚数单位，i²=-1",
                "example": "$z = 3 + 4i$",
            },
            {
                "id": "complex_addition",
                "name": "复数加法",
                "formula": "$(a+bi) + (c+di) = (a+c) + (b+d)i$",
                "description": "实部与实部相加，虚部与虚部相加",
                "example": "",
            },
            {
                "id": "complex_subtraction",
                "name": "复数减法",
                "formula": "$(a+bi) - (c+di) = (a-c) + (b-d)i$",
                "description": "实部与实部相减，虚部与虚部相减",
                "example": "",
            },
            {
                "id": "complex_multiplication",
                "name": "复数乘法",
                "formula": "$(a+bi)(c+di) = (ac-bd) + (ad+bc)i$",
                "description": "按多项式乘法展开，将i²换成-1",
                "example": "",
            },
            {
                "id": "complex_conjugate",
                "name": "共轭复数",
                "formula": "$\\bar{z} = a - bi$",
                "description": "实部相等，虚部互为相反数的两个复数",
                "example": "$z=3+4i$ 的共轭是 $\\bar{z}=3-4i$",
            },
            {
                "id": "complex_modulus",
                "name": "复数的模",
                "formula": "$|z| = \\sqrt{a^2 + b^2}$",
                "description": "复数的模（绝对值）",
                "example": "$|3+4i| = 5$",
            },
            {
                "id": "complex_division",
                "name": "复数除法",
                "formula": "$\\dfrac{a+bi}{c+di} = \\dfrac{ac+bd}{c^2+d^2} + \\dfrac{bc-ad}{c^2+d^2}i$",
                "description": "分子分母同乘分母的共轭复数",
                "example": "",
            },
        ],
    },
}


def get_all_formulas() -> dict[str, Any]:
    """获取所有公式。"""
    categories = {}
    for key, group in FORMULAS.items():
        cat = group.get("category", "其他")
        if cat not in categories:
            categories[cat] = []
        categories[cat].append({
            "key": key,
            "name": group["name"],
            "count": len(group["formulas"]),
        })

    return {
        "formulas": FORMULAS,
        "categories": categories,
        "total_count": sum(len(g["formulas"]) for g in FORMULAS.values()),
    }


def search_formulas(query: str) -> dict[str, Any]:
    """搜索公式。"""
    query = query.lower().strip()
    if not query:
        return get_all_formulas()

    results = {}
    for key, group in FORMULAS.items():
        matched_formulas = []
        for formula in group["formulas"]:
            # 在名称、公式、描述中搜索
            if (query in formula["name"].lower() or
                query in formula["formula"].lower() or
                query in formula.get("description", "").lower()):
                matched_formulas.append(formula)

        if matched_formulas:
            results[key] = {
                **group,
                "formulas": matched_formulas,
            }

    categories = {}
    for key, group in results.items():
        cat = group.get("category", "其他")
        if cat not in categories:
            categories[cat] = []
        categories[cat].append({
            "key": key,
            "name": group["name"],
            "count": len(group["formulas"]),
        })

    return {
        "formulas": results,
        "categories": categories,
        "total_count": sum(len(g["formulas"]) for g in results.values()),
        "query": query,
    }


def get_formula_by_id(formula_id: str) -> dict[str, Any] | None:
    """根据ID获取单个公式。"""
    for group in FORMULAS.values():
        for formula in group["formulas"]:
            if formula["id"] == formula_id:
                return formula
    return None
