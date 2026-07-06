# apex-mindmap

Project Apex 第7批 · 模块 30 —— **思维导图生成**。

自动生成各种思维导图，可视化知识体系，帮助建立知识网络、发现知识盲区。

## 四类思维导图

- **全库**：一级分类 → 知识点 → 典型题目，显示题数/掌握度/正确率
- **分类**：某分类的详细知识点层级
- **月度**：本月新增知识点 / 已掌握 / 薄弱 / 好题精选
- **错题**：按分类组织错题，高亮错得最多的环节

## 三种导出格式

| 格式 | 用途 |
|------|------|
| Mermaid | `mindmap` 语法，可嵌入 Markdown |
| Markdown | 层级列表，可编辑复制 |
| OPML | 标准大纲，可导入 XMind/MindManager |

## 掌握度颜色编码

🟢 精通（≥80%） · 🟡 一般（60-80%） · 🔴 薄弱（<60%） · ⚪ 未知

## 快速上手

```python
from apex_mindmap import MindmapGenerator

gen = MindmapGenerator(db)
mm = gen.full()                       # 全库思维导图
print(gen.export(mm, "mermaid"))      # 导出 Mermaid 源码
gen.save(mm, "knowledge.opml")        # 保存 OPML（按后缀推断格式）

mistakes = gen.mistakes()             # 错题分布
print(gen.export(mistakes, "markdown"))
```

## 模块结构

| 文件 | 职责 |
|------|------|
| `generator.py` | 统一入口 + 导出/保存 |
| `full_map.py` / `category_map.py` / `monthly_map.py` / `mistake_map.py` | 四类导图构建 |
| `builders.py` | 共享节点构建（掌握度/正确率/题数） |
| `formats/{mermaid,markdown,opml}.py` | 三种格式渲染 |
| `models.py` | 数据模型与枚举 |

## 测试

```bash
uv run pytest apex-mindmap/tests
```
