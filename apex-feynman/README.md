# apex-feynman

Project Apex 第6批 · 模块 27 —— **两轮互动式费曼答辩模块**。

从单向批改升级为双向学术答辩。用户用通俗语言讲题，AI 不仅评分，还会针对逻辑漏洞
发起追问，只有答完追问才算真正掌握，破除「看似听懂实则一知半解」的认知误区。

## 设计原则

- **以教促学**：讲出来才是真懂
- **追问深挖**：找到理解的边界
- **结构化反馈**：知道哪好哪不好、怎么改进
- **梯度奖励**：讲得越好，奖励越高

## 两轮答辩流程

```
第1轮：用户讲解 ──→ AI 分析找薄弱点 ──→ 生成 1-3 个追问
                                              ↓
第2轮：用户回答追问 ──→ AI 综合五维评分 ──→ 结构化反馈 + 等级成就
```

## 五维评分（各 20 分，总 100）

| 维度 | 评分标准 |
|------|---------|
| 准确性 | 有没有说错概念、公式、结论 |
| 完整性 | 有没有遗漏关键步骤、前提条件 |
| 清晰度 | 逻辑清不清楚、有没有条理 |
| 简洁性 | 是不是自己的话、有没有废话套话 |
| 深度理解 | 有没有理解本质、能不能回答追问 |

## 快速上手

```python
from apex_feynman import InteractiveViva
from apex_deepseek import Problem

viva = InteractiveViva(db, client=client)        # client 可为 None → 本地兜底
session = viva.start(Problem(content="讲讲分离参数法", knowledge_points=["分离参数"]))

probes = viva.submit_explanation(session, "分离参数就是把参数移到一边然后求最值")
for p in probes:
    print(p.probe_type.value, p.question)

feedback = viva.submit_probe_answers(session, ["系数为0时不成立", "本质是把方程转化为求最值"])
print(feedback.total, feedback.grade.value, "XP", feedback.xp)
print(render_feedback_markdown(feedback))
```

## 模块结构

| 文件 | 职责 |
|------|------|
| `viva.py` | 两轮互动答辩编排 |
| `questioner.py` | 5 类追问生成（AI + 本地） |
| `scoring.py` | 五维评分 + 等级 + XP |
| `feedback.py` | 结构化反馈 + Markdown |
| `recorder.py` | 记录/趋势/雷达/薄弱维度/XP |
| `tools.py` | 提纲/公式/语音输入辅助 |
| `models.py` | 数据模型与枚举 |

## 测试

```bash
uv run pytest apex-feynman/tests
```
