---
name: apex-graphics
description: Project Apex 本地数学图形渲染。生成函数图像（自动标注零点/极值）、解析几何图形（圆/椭圆/抛物线/向量）、立体几何、统计图表（柱状/折线/饼图/散点/直方/箱线/热力图），并能从题目自动配图，导出 PNG/SVG。当任务需要画数学图、可视化学习数据或为题目配图时使用。
---

# apex-graphics

## 何时使用

- 画函数图像、几何图形、立体几何、统计图表
- 为题目自动生成配图（数形结合）
- 可视化学习数据（错题分布、正确率趋势、掌握度热力图）

## 核心 API

| 名称 | 说明 |
|------|------|
| `plot_function(expr)` / `plot_functions([...])` | 函数图像（自动标注关键点）/ 对比 |
| `plot_circle/ellipse/parabola/line/vectors` | 解析几何 |
| `plot_cuboid/pyramid/cylinder/sphere` | 立体几何 |
| `bar_chart/line_chart/pie_chart/scatter_plot/histogram/box_plot/heatmap` | 统计图 |
| `auto_plot(text)` | 题目配图自动生成（识别函数/圆/椭圆） |
| `to_png / to_svg / save` | 导出 |

## 约束

- 100% 本地生成，断网可用；matplotlib 用 Agg 后端（无显示、可在服务器/测试中运行）。
- 每个绘图函数返回 `PlotResult`（持有 Figure + 关键点 + meta）；用完调 `result.close()` 释放内存。
- 表达式解析复用 apex-math，支持常见 LaTeX 写法。
