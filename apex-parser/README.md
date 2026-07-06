# apex-parser

Project Apex 的 AI 题目解析器。把原始题目文本解析为结构化数据，结合 AI 深度解析、本地兜底与 apex-math 校验。

## 功能

- **单题结构化解析** `parse_question`：题干、已知条件、求解目标、答案、一/二级分类、难度、题型、知识点。
- **解答过程解析** `parse_solution`：拆分步骤、标记关键步骤与方法，并用 apex-math 逐步校验。
- **考点深度提取** `extract_knowledge_points`：核心/次要/工具性/陷阱点。
- **本地兜底解析**：API 失败时用正则 + apex-math 做基础解析（标记待人工确认），保证「至少能存题」。
- **批量解析** `parse_batch`：进度回调、自动去重、并发、失败隔离。
- **解析校验与置信度**：结构完整性 + 答案合法性 → 置信度；低质量自动标记 `needs_review`。

## 减少麻烦的设计

- 解析后自动校验，质量差的标记待审核。
- API 挂了也能用本地基础功能，不瘫痪。
- 自动去重，不浪费 API 钱。
- 批量解析有进度，失败的题有日志可排查。

## 快速上手

```python
from apex_parser import parse_question, parse_batch
from apex_deepseek import DeepSeekClient

client = DeepSeekClient()                       # 真实解析需 API Key
q = parse_question("求函数 f(x)=x^2 的导数", client)
print(q.category, q.confidence, q.needs_review)

# 无 client 时自动走本地兜底解析
q2 = parse_question("求函数 f(x)=x^2 的导数")    # source=local, needs_review=True

# 批量（带进度、自动去重）
result = parse_batch(texts, client, progress_callback=lambda p, t: print(p, t))
print(result.success_count, result.duplicate_count)
```

## 测试

```bash
uv run pytest apex-parser/tests
```
