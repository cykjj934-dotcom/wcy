"""内置经典题库。

覆盖新高考 7 大核心模块（含三角函数），难度分布大致 简单/中等/困难 ≈ 3:5:2。
重点题含 2-3 种解法，并带正确的分类与知识点/标签关联，作为开箱即用的初始题库。
所有题面/答案/解析中的数学表达式均用 ``$...$`` 包裹，确保前端 Markdown 正确渲染（不乱码）。
"""

from __future__ import annotations

from typing import Any, Callable

from apex_db import Database
from apex_db.crud import knowledge as knowledge_crud
from apex_db.crud import questions as questions_crud
from apex_db.crud import solutions as solutions_crud
from apex_db.models import Question, Solution, infer_question_type

# 每题字段：content/answer/category/sub_category/difficulty/is_classic/
# is_mother_question/knowledge(名称列表，须为知识树叶子名)/tags(须为系统标签)/solutions
PRESET_QUESTIONS: list[dict[str, Any]] = [
    # ================== 基础工具 ==================
    {"content": r"已知集合 $A=\{x\mid x^2-3x+2=0\}$，$B=\{1,2,3\}$，求 $A\cap B$。",
     "answer": r"$\{1,2\}$", "category": "基础工具", "sub_category": "集合",
     "difficulty": 0.2, "is_classic": True, "knowledge": ["集合的运算"],
     "tags": ["基础题", "课本例题"],
     "solutions": [{"method_name": "直接求解", "method_type": "通用解", "is_optimal": True,
                    "content": r"解方程得 $A=\{1,2\}$，与 $B$ 取交集得 $\{1,2\}$。"}]},
    {"content": r"判断「$x>2$」是「$x>1$」的什么条件。",
     "answer": "充分不必要条件", "category": "基础工具", "sub_category": "常用逻辑用语",
     "difficulty": 0.3, "is_classic": True, "knowledge": ["充分条件与必要条件"],
     "tags": ["易错题"],
     "solutions": [{"method_name": "集合包含法", "method_type": "通用解", "is_optimal": True,
                    "content": r"$\{x\mid x>2\}\subsetneq\{x\mid x>1\}$，故为充分不必要条件。"}]},
    {"content": r"写出命题「$\forall x\in\mathbb{R},\,x^2\ge 0$」的否定。",
     "answer": r"$\exists x\in\mathbb{R},\,x^2<0$", "category": "基础工具",
     "sub_category": "常用逻辑用语", "difficulty": 0.3, "knowledge": ["全称量词与存在量词"],
     "tags": ["基础题", "易错题"],
     "solutions": [{"method_name": "量词否定法则", "method_type": "通用解", "is_optimal": True,
                    "content": r"全称命题的否定为存在命题，且把结论取反：$\exists x\in\mathbb{R},\,x^2<0$。"}]},
    {"content": r"计算复数 $\dfrac{1+i}{1-i}$。",
     "answer": r"$i$", "category": "基础工具", "sub_category": "复数",
     "difficulty": 0.3, "is_classic": True, "knowledge": ["复数的四则运算"],
     "tags": ["基础题"],
     "solutions": [{"method_name": "分母实数化", "method_type": "通用解", "is_optimal": True,
                    "content": r"$\dfrac{1+i}{1-i}=\dfrac{(1+i)^2}{(1-i)(1+i)}=\dfrac{2i}{2}=i$。"}]},
    {"content": r"求复数 $z=3+4i$ 的模 $|z|$。",
     "answer": "5", "category": "基础工具", "sub_category": "复数",
     "difficulty": 0.2, "knowledge": ["复数的几何意义"], "tags": ["送分题"],
     "solutions": [{"method_name": "模长公式", "method_type": "通用解", "is_optimal": True,
                    "content": r"$|z|=\sqrt{3^2+4^2}=5$。"}]},
    {"content": r"已知 $\vec a=(1,2),\ \vec b=(2,-1)$，求 $\vec a\cdot\vec b$ 并判断夹角。",
     "answer": "0，互相垂直", "category": "基础工具", "sub_category": "平面向量基础",
     "difficulty": 0.3, "is_classic": True, "knowledge": ["平面向量数量积"],
     "tags": ["基础题"],
     "solutions": [{"method_name": "坐标法", "method_type": "通用解", "is_optimal": True,
                    "content": r"$\vec a\cdot\vec b=1\times2+2\times(-1)=0$，故 $\vec a\perp\vec b$。"}]},

    # ================== 函数与导数（含三角函数）==================
    {"content": r"判断函数 $f(x)=x^3+x$ 的奇偶性与单调性。",
     "answer": r"奇函数，在 $\mathbb{R}$ 上单调递增", "category": "函数与导数",
     "sub_category": "函数概念与性质", "difficulty": 0.4, "is_classic": True,
     "knowledge": ["函数的奇偶性", "函数的单调性"], "tags": ["基础题", "高考真题"],
     "solutions": [
         {"method_name": "定义法", "method_type": "通用解", "is_optimal": True,
          "content": r"$f(-x)=-x^3-x=-f(x)$，为奇函数；任取 $x_1<x_2$ 作差可证递增。"},
         {"method_name": "导数法", "method_type": "最优解", "is_optimal": False,
          "content": r"$f'(x)=3x^2+1>0$ 恒成立，故在 $\mathbb{R}$ 上单调递增。"},
     ]},
    {"content": r"求函数 $f(x)=\lg(x-1)$ 的定义域。",
     "answer": r"$(1,+\infty)$", "category": "函数与导数", "sub_category": "函数概念与性质",
     "difficulty": 0.2, "knowledge": ["函数的定义域与值域"], "tags": ["送分题"],
     "solutions": [{"method_name": "真数大于零", "method_type": "通用解", "is_optimal": True,
                    "content": r"要求 $x-1>0$，即 $x>1$，定义域为 $(1,+\infty)$。"}]},
    {"content": r"已知 $f(x)$ 为定义在 $\mathbb{R}$ 上的偶函数，且在 $[0,+\infty)$ 上递增，比较 $f(-2)$ 与 $f(3)$。",
     "answer": r"$f(-2)<f(3)$", "category": "函数与导数", "sub_category": "函数概念与性质",
     "difficulty": 0.5, "is_classic": True, "is_mother_question": True,
     "knowledge": ["函数的奇偶性", "函数的单调性"], "tags": ["好题", "数形结合"],
     "solutions": [{"method_name": "偶函数转化", "method_type": "通用解", "is_optimal": True,
                    "content": r"由偶函数 $f(-2)=f(2)$，再由 $[0,+\infty)$ 上递增得 $f(2)<f(3)$。"}]},
    {"content": r"比较 $a=\log_2 3,\ b=\log_3 2,\ c=\tfrac{1}{2}$ 的大小。",
     "answer": r"$b<c<a$ 中需逐一判断（$a>1>b$，再比较 $b,c$）",
     "category": "函数与导数", "sub_category": "基本初等函数", "difficulty": 0.6,
     "knowledge": ["对数函数"], "tags": ["中档题", "易错题"],
     "solutions": [{"method_name": "与中间值比较", "method_type": "通用解", "is_optimal": True,
                    "content": r"$a=\log_2 3>1$；$b=\log_3 2<1$；用 $1$ 与 $\tfrac12$ 作中间值分别界定。"}]},
    {"content": r"化简 $\sin x+\sqrt{3}\cos x$ 为一个正弦型函数。",
     "answer": r"$2\sin\!\left(x+\tfrac{\pi}{3}\right)$", "category": "函数与导数",
     "sub_category": "三角函数", "difficulty": 0.5, "is_classic": True, "is_mother_question": True,
     "knowledge": ["和差角与二倍角公式"], "tags": ["好题", "高考真题"],
     "solutions": [{"method_name": "辅助角公式", "method_type": "最优解", "is_optimal": True,
                    "content": r"$=2\!\left(\tfrac12\sin x+\tfrac{\sqrt3}{2}\cos x\right)=2\sin\!\left(x+\tfrac{\pi}{3}\right)$。"}]},
    {"content": r"在 $\triangle ABC$ 中，$a=2,\ b=\sqrt{3},\ A=\tfrac{\pi}{3}$，求角 $B$。",
     "answer": r"$B=\tfrac{\pi}{3}$（由正弦定理并讨论）",
     "category": "函数与导数", "sub_category": "三角函数", "difficulty": 0.6,
     "knowledge": ["解三角形"], "tags": ["中档题", "易错题"],
     "solutions": [{"method_name": "正弦定理", "method_type": "通用解", "is_optimal": True,
                    "content": r"$\dfrac{a}{\sin A}=\dfrac{b}{\sin B}\Rightarrow\sin B=\dfrac{\sqrt3}{2}\cdot\dfrac{\sin(\pi/3)}{1}$，再据 $b<a$ 取锐角。"}]},
    {"content": r"已知 $\sin\alpha=\tfrac{3}{5}$（$\alpha$ 为锐角），求 $\cos 2\alpha$。",
     "answer": r"$\tfrac{7}{25}$", "category": "函数与导数", "sub_category": "三角函数",
     "difficulty": 0.4, "knowledge": ["三角恒等变换"], "tags": ["基础题"],
     "solutions": [{"method_name": "二倍角公式", "method_type": "通用解", "is_optimal": True,
                    "content": r"$\cos2\alpha=1-2\sin^2\alpha=1-\dfrac{18}{25}=\dfrac{7}{25}$。"}]},
    {"content": r"求 $f(x)=2\sin\!\left(2x+\tfrac{\pi}{6}\right)$ 的最小正周期与单调递增区间。",
     "answer": r"周期 $\pi$；增区间 $\left[k\pi-\tfrac{\pi}{3},\,k\pi+\tfrac{\pi}{6}\right],k\in\mathbb{Z}$",
     "category": "函数与导数", "sub_category": "三角函数", "difficulty": 0.6,
     "is_mother_question": True, "knowledge": ["正弦型函数的图象与性质"],
     "tags": ["中档题", "高考真题"],
     "solutions": [{"method_name": "整体代换", "method_type": "最优解", "is_optimal": True,
                    "content": r"$T=\dfrac{2\pi}{2}=\pi$；令 $-\tfrac{\pi}{2}+2k\pi\le 2x+\tfrac{\pi}{6}\le\tfrac{\pi}{2}+2k\pi$ 解出。"}]},
    {"content": r"求曲线 $y=e^x$ 在点 $(0,1)$ 处的切线方程。",
     "answer": r"$y=x+1$", "category": "函数与导数", "sub_category": "导数的运算",
     "difficulty": 0.4, "knowledge": ["导数的概念与几何意义"], "tags": ["基础题"],
     "solutions": [{"method_name": "导数即斜率", "method_type": "通用解", "is_optimal": True,
                    "content": r"$y'=e^x$，在 $x=0$ 处斜率 $k=1$，切线 $y-1=1\cdot(x-0)$，即 $y=x+1$。"}]},
    {"content": r"求 $f(x)=x^3-3x$ 的极值。",
     "answer": r"极大值 $f(-1)=2$，极小值 $f(1)=-2$",
     "category": "函数与导数", "sub_category": "导数的应用", "difficulty": 0.6,
     "is_classic": True, "is_mother_question": True,
     "knowledge": ["导数与极值最值", "导数与函数单调性"], "tags": ["好题", "高考真题"],
     "solutions": [
         {"method_name": "求导列表", "method_type": "通用解", "is_optimal": True,
          "content": r"$f'(x)=3x^2-3=0\Rightarrow x=\pm1$，列表判号得极大值 $2$、极小值 $-2$。"},
         {"method_name": "图象辅助", "method_type": "巧解", "is_optimal": False,
          "content": r"三次函数先增后减再增，结合 $f(-1),f(1)$ 直接读出极值。"},
     ]},
    {"content": r"求 $f(x)=e^x-x$ 的最小值。",
     "answer": "1", "category": "函数与导数", "sub_category": "导数的应用",
     "difficulty": 0.5, "knowledge": ["导数与极值最值"], "tags": ["中档题"],
     "solutions": [{"method_name": "求导", "method_type": "通用解", "is_optimal": True,
                    "content": r"$f'(x)=e^x-1=0\Rightarrow x=0$，且左减右增，最小值 $f(0)=1$。"}]},
    {"content": r"若 $f(x)=x^2-a\ln x$ 在 $(0,+\infty)$ 上单调递增，求 $a$ 的取值范围。",
     "answer": r"$a\le 0$", "category": "函数与导数", "sub_category": "导数的应用",
     "difficulty": 0.8, "is_classic": True, "knowledge": ["恒成立与能成立问题"],
     "tags": ["压轴题", "分离参数"],
     "solutions": [{"method_name": "分离参数", "method_type": "最优解", "is_optimal": True,
                    "content": r"$f'(x)=2x-\dfrac{a}{x}\ge0$ 在 $(0,+\infty)$ 恒成立，即 $a\le 2x^2$ 的下确界 $0$，故 $a\le0$。"}]},
    {"content": r"讨论 $f(x)=x^2-2a x+1$ 在区间 $[0,2]$ 上的最小值（按 $a$ 分类）。",
     "answer": r"$a<0$ 时 $f_{\min}=1$；$0\le a\le 2$ 时 $f_{\min}=1-a^2$；$a>2$ 时 $f_{\min}=5-4a$",
     "category": "函数与导数", "sub_category": "导数的应用", "difficulty": 0.85,
     "is_mother_question": True, "knowledge": ["导数中的含参讨论"],
     "tags": ["压轴题", "分类讨论"],
     "solutions": [{"method_name": "对称轴分类", "method_type": "最优解", "is_optimal": True,
                    "content": r"对称轴 $x=a$，按 $a$ 与区间 $[0,2]$ 的相对位置分三类取最小。"}]},

    # ================== 数列与不等式 ==================
    {"content": r"等差数列 $\{a_n\}$ 中 $a_1=1,\ d=2$，求 $S_{10}$。",
     "answer": "100", "category": "数列与不等式", "sub_category": "数列",
     "difficulty": 0.3, "is_classic": True, "knowledge": ["等差数列"], "tags": ["基础题"],
     "solutions": [{"method_name": "求和公式", "method_type": "通用解", "is_optimal": True,
                    "content": r"$S_{10}=10a_1+\dfrac{10\times9}{2}d=10+90=100$。"}]},
    {"content": r"等比数列 $\{a_n\}$ 中 $a_1=2,\ q=3$，求 $a_4$。",
     "answer": "54", "category": "数列与不等式", "sub_category": "数列",
     "difficulty": 0.3, "knowledge": ["等比数列"], "tags": ["基础题"],
     "solutions": [{"method_name": "通项公式", "method_type": "通用解", "is_optimal": True,
                    "content": r"$a_4=a_1q^3=2\times27=54$。"}]},
    {"content": r"已知 $a_1=1,\ a_{n+1}=2a_n+1$，求通项 $a_n$。",
     "answer": r"$a_n=2^{n}-1$", "category": "数列与不等式", "sub_category": "数列",
     "difficulty": 0.6, "is_mother_question": True, "knowledge": ["数列的递推与通项"],
     "tags": ["中档题", "整体代换"],
     "solutions": [{"method_name": "构造等比", "method_type": "最优解", "is_optimal": True,
                    "content": r"两边加 $1$：$a_{n+1}+1=2(a_n+1)$，故 $\{a_n+1\}$ 等比，$a_n+1=2^n$。"}]},
    {"content": r"求 $\displaystyle\sum_{k=1}^{n} k\cdot 2^k$。",
     "answer": r"$(n-1)2^{n+1}+2$", "category": "数列与不等式", "sub_category": "数列",
     "difficulty": 0.7, "is_classic": True, "is_mother_question": True,
     "knowledge": ["错位相减法求和"], "tags": ["压轴题", "高考真题"],
     "solutions": [{"method_name": "错位相减", "method_type": "最优解", "is_optimal": True,
                    "content": r"设 $S=\sum k2^k$，计算 $2S-S$ 错位相减化简即得。"}]},
    {"content": r"求 $\displaystyle\sum_{k=1}^{n}\frac{1}{k(k+1)}$。",
     "answer": r"$\dfrac{n}{n+1}$", "category": "数列与不等式", "sub_category": "数列",
     "difficulty": 0.6, "knowledge": ["裂项相消法求和"], "tags": ["好题"],
     "solutions": [{"method_name": "裂项相消", "method_type": "最优解", "is_optimal": True,
                    "content": r"$\dfrac{1}{k(k+1)}=\dfrac1k-\dfrac1{k+1}$，相消得 $1-\dfrac1{n+1}=\dfrac{n}{n+1}$。"}]},
    {"content": r"已知 $x>0$，求 $x+\dfrac{1}{x}$ 的最小值。",
     "answer": "2", "category": "数列与不等式", "sub_category": "不等式",
     "difficulty": 0.4, "is_classic": True, "knowledge": ["基本(均值)不等式"],
     "tags": ["基础题", "易错题"],
     "solutions": [{"method_name": "均值不等式", "method_type": "最优解", "is_optimal": True,
                    "content": r"$x+\dfrac1x\ge2\sqrt{x\cdot\dfrac1x}=2$，当且仅当 $x=1$ 取等。"}]},
    {"content": r"解不等式 $x^2-5x+6<0$。",
     "answer": r"$(2,3)$", "category": "数列与不等式", "sub_category": "不等式",
     "difficulty": 0.3, "knowledge": ["一元二次不等式"], "tags": ["送分题"],
     "solutions": [{"method_name": "因式分解", "method_type": "通用解", "is_optimal": True,
                    "content": r"$(x-2)(x-3)<0\Rightarrow 2<x<3$。"}]},

    # ================== 立体几何 ==================
    {"content": r"正方体 $ABCD\text{-}A_1B_1C_1D_1$ 中，求异面直线 $AC$ 与 $BD_1$ 所成角的余弦值。",
     "answer": r"$\dfrac{\sqrt6}{6}$（设棱长为 $1$）",
     "category": "立体几何", "sub_category": "空间向量与立体几何", "difficulty": 0.7,
     "is_classic": True, "is_mother_question": True, "knowledge": ["异面直线所成角"],
     "tags": ["压轴题", "数形结合"],
     "solutions": [
         {"method_name": "建系向量法", "method_type": "最优解", "is_optimal": True,
          "content": r"设棱长 $1$ 建立坐标系，用 $\cos\theta=\dfrac{|\vec{AC}\cdot\vec{BD_1}|}{|\vec{AC}||\vec{BD_1}|}$ 计算。"},
         {"method_name": "平移找角", "method_type": "通用解", "is_optimal": False,
          "content": r"平移直线构造平面角，再用余弦定理求解。"},
     ]},
    {"content": r"证明：若直线 $l$ 垂直于平面 $\alpha$ 内两条相交直线，则 $l\perp\alpha$。",
     "answer": "（线面垂直判定定理）", "category": "立体几何", "sub_category": "空间位置关系",
     "difficulty": 0.5, "knowledge": ["直线与平面垂直"], "tags": ["证明题", "课本例题"],
     "solutions": [{"method_name": "判定定理", "method_type": "通用解", "is_optimal": True,
                    "content": r"由线面垂直判定定理：直线垂直于平面内两条相交直线，则垂直于该平面。"}]},
    {"content": r"球的半径为 $3$，求其表面积与体积。",
     "answer": r"表面积 $36\pi$，体积 $36\pi$", "category": "立体几何",
     "sub_category": "空间几何体", "difficulty": 0.3, "knowledge": ["空间几何体的表面积与体积"],
     "tags": ["送分题"],
     "solutions": [{"method_name": "公式法", "method_type": "通用解", "is_optimal": True,
                    "content": r"$S=4\pi r^2=36\pi$，$V=\dfrac{4}{3}\pi r^3=36\pi$。"}]},
    {"content": r"棱长为 $1$ 的正方体的外接球半径为多少？",
     "answer": r"$\dfrac{\sqrt3}{2}$", "category": "立体几何", "sub_category": "空间几何体",
     "difficulty": 0.7, "is_mother_question": True, "knowledge": ["外接球与内切球"],
     "tags": ["压轴题", "易错题"],
     "solutions": [{"method_name": "体对角线", "method_type": "最优解", "is_optimal": True,
                    "content": r"外接球直径等于体对角线 $\sqrt3$，故 $R=\dfrac{\sqrt3}{2}$。"}]},
    {"content": r"在正方体中建立坐标系，求平面 $A_1BD$ 与底面所成二面角的余弦值。",
     "answer": r"$\dfrac{\sqrt3}{3}$（设棱长为 $1$）", "category": "立体几何",
     "sub_category": "空间向量与立体几何", "difficulty": 0.8, "knowledge": ["二面角"],
     "tags": ["压轴题"],
     "solutions": [{"method_name": "法向量法", "method_type": "最优解", "is_optimal": True,
                    "content": r"分别求两平面法向量，$\cos\theta=\dfrac{|\vec n_1\cdot\vec n_2|}{|\vec n_1||\vec n_2|}$。"}]},

    # ================== 平面解析几何 ==================
    {"content": r"求过点 $(1,2)$ 且与直线 $2x-y+1=0$ 平行的直线方程。",
     "answer": r"$2x-y=0$", "category": "平面解析几何", "sub_category": "直线与圆",
     "difficulty": 0.3, "knowledge": ["直线的方程"], "tags": ["基础题"],
     "solutions": [{"method_name": "斜率相同", "method_type": "通用解", "is_optimal": True,
                    "content": r"平行则斜率为 $2$，点斜式 $y-2=2(x-1)$，化简得 $2x-y=0$。"}]},
    {"content": r"求圆心为 $(1,-2)$、半径为 $3$ 的圆的标准方程。",
     "answer": r"$(x-1)^2+(y+2)^2=9$", "category": "平面解析几何", "sub_category": "直线与圆",
     "difficulty": 0.2, "knowledge": ["圆的方程"], "tags": ["送分题"],
     "solutions": [{"method_name": "标准式", "method_type": "通用解", "is_optimal": True,
                    "content": r"$(x-a)^2+(y-b)^2=r^2$，代入得 $(x-1)^2+(y+2)^2=9$。"}]},
    {"content": r"椭圆 $\dfrac{x^2}{25}+\dfrac{y^2}{9}=1$ 的离心率 $e$ 为多少？",
     "answer": r"$e=\dfrac{4}{5}$", "category": "平面解析几何", "sub_category": "圆锥曲线",
     "difficulty": 0.4, "is_classic": True, "knowledge": ["离心率问题"],
     "tags": ["中档题", "高考真题"],
     "solutions": [{"method_name": "离心率定义", "method_type": "通用解", "is_optimal": True,
                    "content": r"$a=5,\ b=3,\ c=\sqrt{a^2-b^2}=4$，$e=\dfrac{c}{a}=\dfrac{4}{5}$。"}]},
    {"content": r"求双曲线 $\dfrac{x^2}{9}-\dfrac{y^2}{16}=1$ 的渐近线方程。",
     "answer": r"$y=\pm\dfrac{4}{3}x$", "category": "平面解析几何", "sub_category": "圆锥曲线",
     "difficulty": 0.4, "knowledge": ["双曲线"], "tags": ["中档题"],
     "solutions": [{"method_name": "渐近线公式", "method_type": "通用解", "is_optimal": True,
                    "content": r"渐近线为 $\dfrac{x^2}{9}-\dfrac{y^2}{16}=0$，即 $y=\pm\dfrac{4}{3}x$。"}]},
    {"content": r"抛物线 $y^2=4x$ 的焦点坐标与准线方程。",
     "answer": r"焦点 $(1,0)$，准线 $x=-1$", "category": "平面解析几何",
     "sub_category": "圆锥曲线", "difficulty": 0.4, "knowledge": ["抛物线"], "tags": ["基础题"],
     "solutions": [{"method_name": "标准形式", "method_type": "通用解", "is_optimal": True,
                    "content": r"$y^2=2px$ 中 $2p=4,\ p=2$，焦点 $\left(\tfrac{p}{2},0\right)=(1,0)$，准线 $x=-1$。"}]},
    {"content": r"椭圆 $\dfrac{x^2}{4}+y^2=1$ 与直线 $y=x+m$ 相交于两点，求弦中点的轨迹方程。",
     "answer": r"$x+4y=0$（在椭圆内部）", "category": "平面解析几何",
     "sub_category": "圆锥曲线综合", "difficulty": 0.8, "is_classic": True,
     "is_mother_question": True, "knowledge": ["弦长与面积"], "tags": ["压轴题", "高考真题"],
     "solutions": [
         {"method_name": "联立韦达", "method_type": "最优解", "is_optimal": True,
          "content": r"联立后用韦达定理表示中点坐标，消去参数 $m$ 得轨迹。"},
         {"method_name": "点差法", "method_type": "巧解", "is_optimal": False,
          "content": r"两交点代入相减得中点坐标与斜率关系 $\dfrac{x_0}{4}+y_0\cdot 1=0$。"},
     ]},

    # ================== 概率统计 ==================
    {"content": r"袋中有 $3$ 红 $2$ 白共 $5$ 球，任取 $2$ 球，求恰好 $1$ 红 $1$ 白的概率。",
     "answer": r"$\dfrac{3}{5}$", "category": "概率统计", "sub_category": "概率",
     "difficulty": 0.4, "is_classic": True, "knowledge": ["古典概型"],
     "tags": ["基础题", "高考真题"],
     "solutions": [{"method_name": "古典概型", "method_type": "通用解", "is_optimal": True,
                    "content": r"$P=\dfrac{C_3^1C_2^1}{C_5^2}=\dfrac{6}{10}=\dfrac{3}{5}$。"}]},
    {"content": r"已知 $P(A)=0.6,\ P(B\mid A)=0.5$，求 $P(AB)$。",
     "answer": "0.3", "category": "概率统计", "sub_category": "概率",
     "difficulty": 0.5, "knowledge": ["条件概率"], "tags": ["中档题"],
     "solutions": [{"method_name": "乘法公式", "method_type": "通用解", "is_optimal": True,
                    "content": r"$P(AB)=P(A)P(B\mid A)=0.6\times0.5=0.3$。"}]},
    {"content": r"某工厂甲、乙两条线各产 $\tfrac12$，次品率分别 $2\%,3\%$，求随机一件为次品的概率。",
     "answer": "0.025", "category": "概率统计", "sub_category": "概率",
     "difficulty": 0.6, "is_mother_question": True, "knowledge": ["全概率公式"],
     "tags": ["中档题", "陷阱题"],
     "solutions": [{"method_name": "全概率公式", "method_type": "最优解", "is_optimal": True,
                    "content": r"$P=\tfrac12\times0.02+\tfrac12\times0.03=0.025$。"}]},
    {"content": r"随机变量 $X\sim B(10,\,0.4)$，求 $E(X)$ 与 $D(X)$。",
     "answer": r"$E(X)=4,\ D(X)=2.4$", "category": "概率统计",
     "sub_category": "随机变量及其分布", "difficulty": 0.5,
     "knowledge": ["二项分布", "期望与方差"], "tags": ["中档题"],
     "solutions": [{"method_name": "二项分布公式", "method_type": "通用解", "is_optimal": True,
                    "content": r"$E(X)=np=4$，$D(X)=np(1-p)=10\times0.4\times0.6=2.4$。"}]},
    {"content": r"$X\sim N(100,\,5^2)$，求 $P(95<X<105)$（约值）。",
     "answer": r"约 $0.6827$", "category": "概率统计", "sub_category": "随机变量及其分布",
     "difficulty": 0.5, "knowledge": ["正态分布"], "tags": ["中档题", "考前必看"],
     "solutions": [{"method_name": "3σ 原则", "method_type": "通用解", "is_optimal": True,
                    "content": r"$(95,105)=(\mu-\sigma,\mu+\sigma)$，故概率约 $0.6827$。"}]},

    # ================== 推理与证明 ==================
    {"content": r"用数学归纳法证明：$1+2+\cdots+n=\dfrac{n(n+1)}{2}$。",
     "answer": "（数学归纳法两步）", "category": "推理与证明", "sub_category": "数学归纳法",
     "difficulty": 0.6, "knowledge": ["数学归纳法的应用"], "tags": ["证明题", "课本例题"],
     "solutions": [{"method_name": "数学归纳法", "method_type": "通用解", "is_optimal": True,
                    "content": r"基例 $n=1$ 成立；设 $n=k$ 成立，则 $n=k+1$ 时左边加 $k+1$ 凑出 $\dfrac{(k+1)(k+2)}{2}$。"}]},
    {"content": r"证明：$\sqrt{2}$ 是无理数。",
     "answer": "（反证法）", "category": "推理与证明", "sub_category": "直接证明与间接证明",
     "difficulty": 0.6, "is_classic": True, "knowledge": ["反证法"], "tags": ["证明题", "经典题"],
     "solutions": [{"method_name": "反证法", "method_type": "通用解", "is_optimal": True,
                    "content": r"假设 $\sqrt2=\dfrac{p}{q}$ 为最简分数，推出 $p,q$ 同为偶数，矛盾。"}]},
    {"content": r"已知 $a,b>0$，用综合法证明 $\dfrac{a+b}{2}\ge\sqrt{ab}$。",
     "answer": "（综合法）", "category": "推理与证明", "sub_category": "直接证明与间接证明",
     "difficulty": 0.5, "knowledge": ["综合法与分析法"], "tags": ["证明题", "放缩法"],
     "solutions": [{"method_name": "综合法", "method_type": "通用解", "is_optimal": True,
                    "content": r"由 $(\sqrt a-\sqrt b)^2\ge0$ 展开整理即得 $\dfrac{a+b}{2}\ge\sqrt{ab}$。"}]},
]


def get_preset_questions(categories: list[str] | None = None) -> list[dict[str, Any]]:
    """返回预置题（可按一级分类过滤）。"""
    if categories is None:
        return [dict(q) for q in PRESET_QUESTIONS]
    wanted = set(categories)
    return [dict(q) for q in PRESET_QUESTIONS if q["category"] in wanted]


def difficulty_distribution() -> dict[str, int]:
    """统计预置题的难度分布（简单<0.4 / 中等 0.4-0.7 / 困难>0.7）。"""
    dist = {"简单": 0, "中等": 0, "困难": 0}
    for q in PRESET_QUESTIONS:
        d = q["difficulty"]
        if d < 0.4:
            dist["简单"] += 1
        elif d <= 0.7:
            dist["中等"] += 1
        else:
            dist["困难"] += 1
    return dist


def seed_questions(
    db: Database,
    *,
    categories: list[str] | None = None,
    knowledge_ids: dict[str, int] | None = None,
    tag_ids: dict[str, int] | None = None,
    progress_callback: Callable[[int, str], None] | None = None,
) -> int:
    """把预置题（含解法、知识点与标签关联）写入数据库。

    Args:
        db: 数据库。
        categories: 仅导入这些一级分类，None 表示全部。
        knowledge_ids: ``{知识点名: id}``，缺省时按名称即时查库。
        tag_ids: ``{标签名: id}``，缺省时按名称即时查库。
        progress_callback: 进度回调。

    Returns:
        实际导入的题目数量。
    """
    items = get_preset_questions(categories)
    total = len(items)
    count = 0
    for idx, q in enumerate(items):
        qid = questions_crud.create(
            db,
            Question(
                content=q["content"],
                answer=q["answer"],
                category=q["category"],
                sub_category=q.get("sub_category", ""),
                difficulty=float(q.get("difficulty", 0.5)),
                source="imported",
                is_classic=bool(q.get("is_classic", False)),
                is_mother_question=bool(q.get("is_mother_question", False)),
                is_premium=bool(q.get("is_classic", False)),
                # 预置题不带题型字段：证明/多问大题需推断为 solution，否则判题按填空恒判错。
                question_type=q.get("question_type") or infer_question_type(q["content"], q["answer"]),
            ),
        )
        for order, sol in enumerate(q.get("solutions", [])):
            solutions_crud.create(
                db,
                Solution(
                    question_id=qid,
                    method_name=sol["method_name"],
                    method_type=sol.get("method_type", "通用解"),
                    method_category=sol.get("method_category", ""),
                    content=sol["content"],
                    is_optimal=bool(sol.get("is_optimal", False)),
                    # 透传计算量/难度/易错（compare_methods 的速度/计算量/易错评分依赖之，
                    # 缺省全 0.5 会让多解对比无差异）。
                    computation_load=float(sol.get("computation_load", 0.5)),
                    difficulty=float(sol.get("difficulty", q.get("difficulty", 0.5))),
                    notes=sol.get("notes", ""),
                    order_index=order,
                ),
            )
        _link_knowledge(db, qid, q.get("knowledge", []), knowledge_ids)
        _link_tags(db, qid, q.get("tags", []), tag_ids)
        count += 1
        if progress_callback and total:
            progress_callback(int((idx + 1) / total * 100), f"导入题目：{q['category']}")
    return count


def _link_knowledge(
    db: Database, qid: int, names: list[str], knowledge_ids: dict[str, int] | None
) -> None:
    for name in names:
        kid = (knowledge_ids or {}).get(name)
        if kid is None:
            tag = knowledge_crud.find_by_name(db, name)
            kid = tag.id if tag else None
        if kid is not None:
            knowledge_crud.link_question(db, qid, kid)


def _link_tags(
    db: Database, qid: int, names: list[str], tag_ids: dict[str, int] | None
) -> None:
    for name in names:
        tid = (tag_ids or {}).get(name)
        if tid is None:
            row = db.query_one("SELECT id FROM tags WHERE name = ?", (name,))
            tid = int(row["id"]) if row else None
        if tid is not None:
            with db.transaction() as conn:
                conn.execute(
                    "INSERT OR IGNORE INTO question_tags (question_id, tag_id) VALUES (?, ?)",
                    (qid, tid),
                )
                conn.execute(
                    "UPDATE tags SET question_count = question_count + 1 WHERE id = ?",
                    (tid,),
                )


def to_records() -> list[dict[str, Any]]:
    """导出为可序列化记录（用于资源包/JSON）。"""
    return get_preset_questions()
