---
name: apex-jobqueue
description: Project Apex 异步任务队列。把耗时操作（AI 调用、批量导入、报表生成）提交到后台线程执行，立即返回 job_id；查询进度/状态、取消、重试任务，并在 Streamlit 中显示自动刷新的进度条。当任务会运行超过 1-2 秒、不能阻塞 UI 时使用。
---

# apex-jobqueue

## 何时使用

- 任何会阻塞 UI 的耗时操作（DeepSeek 调用、批量导入、知识图谱渲染等）
- 需要后台执行并向用户展示实时进度
- 需要取消、重试、列出历史任务

## 核心 API

| 名称 | 说明 |
|------|------|
| `submit_job(job_type, func, *args, **kwargs)` | 提交后台任务，立即返回 job_id |
| `get_job(job_id)` / `get_job_status(job_id)` | 查询任务/状态 |
| `st_job_progress(job_id)` | Streamlit 进度条 + 自动轮询刷新 |
| `cancel_job(job_id)` / `retry_job(job_id)` | 取消 / 重试 |
| `list_jobs(...)` / `cleanup_old_jobs(days)` | 列表 / 清理过期任务 |

## 约束

- 任务函数必须线程安全；声明 `progress_callback(percent, text)` 形参即可上报进度，声明 `cancel_token` 形参即可协作式响应取消。
- 取消对「执行中且不检查取消」的任务无法强制中止（线程限制），最终状态仍记为 cancelled。
- 重试依赖内存注册表，进程重启后旧任务无法 `retry_job`。
- 结果会以 JSON 持久化，刷新页面不丢；非 dict 返回值会被包装为 `{"value": ...}`。
