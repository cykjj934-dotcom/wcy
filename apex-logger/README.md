# apex-logger

Project Apex 的日志系统。分级日志、按天轮转、性能计时、API 审计、敏感信息自动过滤。

## 特性

- **统一日志器**：控制台 + 文件，按天轮转，最多保留 30 天，不会撑爆硬盘。
- **错误单独收集**：`errors.log` 只记 ERROR/CRITICAL，排查不用翻大日志。
- **敏感信息过滤**：自动脱敏 API Key、Bearer Token、邮箱、手机号，支持注册自定义敏感词（如答案）。
- **性能计时**：`@timed` 装饰器 / `measure()` 上下文 / `track_memory()` 内存监控。
- **API 审计**：记录模型、token、耗时、费用、请求摘要，JSON Lines 落盘，可聚合统计费用与成功率。

## 快速上手

```python
from apex_logger import get_logger, timed, APIAuditor

log = get_logger("apex.demo")
log.info("启动完成")           # 自动脱敏，自动轮转

@timed(label="批量处理")
def process(): ...

auditor = APIAuditor()
auditor.record(model="deepseek-reasoner", tokens_in=120, tokens_out=80, cost=0.013)
print(auditor.summary())       # {'total_calls': 1, 'total_cost': 0.013, ...}
```

## 测试

```bash
uv run pytest apex-logger/tests
```
