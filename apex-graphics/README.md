# apex-graphics

Project Apex 的数学图形渲染模块。100% 本地生成（断网可用），辅助数形结合理解。

## 功能

- **函数图像** `plot_function` / `plot_functions`：基本初等/三角/反三角/绝对值/多项式；自动标注零点、极值点、y 轴截距；自动调整范围；多函数对比。
- **解析几何** `plot_circle` / `plot_ellipse` / `plot_parabola` / `plot_line` / `plot_vectors`：标注焦点、顶点、离心率、圆心。
- **立体几何** `plot_cuboid` / `plot_pyramid` / `plot_cylinder` / `plot_sphere`：三维视角，附体积/表面积。
- **统计图表** `bar_chart` / `line_chart` / `pie_chart` / `scatter_plot` / `histogram` / `box_plot` / `heatmap`：错题分布、正确率趋势、掌握度热力图。
- **题目配图自动生成** `auto_plot`：解析题目表达式，函数题自动出函数图、几何题自动出几何图。
- **多格式输出** `to_png` / `to_svg` / `save`。

## 技术选型

- 静态图形：matplotlib（Agg 后端，无显示、本地、可测试）
- 符号计算：SymPy（解析表达式、求关键点）— 复用 apex-math 解析器
- 3D：matplotlib mplot3d

## 快速上手

```python
from apex_graphics import plot_function, auto_plot, to_png, save

result = plot_function("x**2 - 1")            # 自动标注零点 (±1, 0)、极小值 (0, -1)
save(result, "parabola.png")
result.close()

fig = auto_plot("画出 f(x)=sin(x) 的图像")     # 题目配图自动生成
```

## 测试

```bash
uv run pytest apex-graphics/tests
```
