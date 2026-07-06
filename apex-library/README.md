# apex-library

Project Apex 的题库业务层。封装数据库操作，提供高级题库管理。

## 功能

- **题目 CRUD** `add_question` / `update_question` / `delete_question`：添加可初始化 FSRS 记忆状态 + 重复检测；**软删除**（标记可恢复，不改 schema）；`get_question_detail` 聚合解法/知识点/标签/链接/记忆/作答历史。
- **筛选搜索** `search_questions`：分类/难度/标签(AND/OR)/知识点/来源/质量分/好题/日期等多条件 + 全文搜索 + 多字段排序 + 分页。
- **批量操作** `batch`：add/update/delete/tag/classify，进度回调 + 失败隔离。
- **统计** `get_library_stats`：总题数、分类分布、难度分布、正确率、新增、好题/错题数、知识点覆盖。
- **重复检测** `find_duplicates`：文本相似度 + 数学等价性（SymPy）双重检测。

## 快速上手

```python
from apex_library import add_question, search_questions, SearchFilter, get_library_stats, find_duplicates
from apex_db.models import Question

qid = add_question(db, Question(content="求 $x^2$ 的导数", answer="2x", category="导数"),
                   check_duplicate=True)
result = search_questions(db, "导数", filter=SearchFilter(category="导数", min_difficulty=0.3), page=1)
print(result.total, result.total_pages)

dups = find_duplicates(db, "求 $x^2$ 的导数")   # 文本+数学双重检测
stats = get_library_stats(db)
```

## 测试

```bash
uv run pytest apex-library/tests
```
