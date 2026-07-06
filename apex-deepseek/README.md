# apex-deepseek

Project Apex 的教育学多智能体封装层。把 DeepSeek R1 封装成一位顶尖苏格拉底式辅导老师。

## 设计原则

- **教学效果优先**：以学习效果为导向的提示词架构。
- **成本可控**：动态认知锚定 + 价值分级，把钱花在刀刃上。
- **角色一致性**：苏格拉底导师 / 严格教授 / 变式出题人 / 费曼答辩官 / 复盘分析师，自动切换。
- **教育学理论支撑**：最近发展区、苏格拉底提问、认知负荷管理。

## 功能

- **DeepSeek R1 客户端**：非流式 / 流式 / 结构化输出；自动重试（网络、429、5xx）；用量统计与**预算超支自动拦截**。
- **教育学动态调控**：依用户水平、题目难度、错误类型、卡壳程度、学习状态动态调整提示层级与教学策略。
- **认知动态锚定**：每轮对话后规则化提取关键认知，压缩约 10:1，注入后续调用避免 AI"失忆"。
- **成本价值监测**：S/A/B 三级价值分级、B 级限流、成本仪表盘、每 100 XP 成本。
- **结果缓存**：相同（规范化）请求复用结果，省 token。

## 离线可测

客户端围绕 `Transport` 抽象设计，测试注入 `ScriptedTransport` 即可**完全离线**验证重试、计费、结构化解析、预算拦截等逻辑，无需真实网络。

## 快速上手

```python
from apex_deepseek import DeepSeekClient, AgentRole, ChatMessage, Role

client = DeepSeekClient()                      # 真实调用需配置 API Key
resp = client.chat_text("引导我求 x^2 的导数", role=AgentRole.SOCRATIC)
print(resp.content, resp.reasoning_content, resp.cost)

# 结构化输出（自动校验 + 重试）
data = client.chat_structured(
    [ChatMessage(Role.USER, "解析这道题并输出 JSON ...")],
    required_keys=["content", "answer"],
)
```

## 测试

```bash
uv run pytest apex-deepseek/tests
```
