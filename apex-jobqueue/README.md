# apex-jobqueue

Project Apex 的异步任务队列。把耗时操作放到后台线程执行，UI 通过轮询刷新进度，彻底解决 Streamlit 同步 UI 卡死问题。

## 为什么需要它

Streamlit 是同步 UI 框架。在主线程里调用 DeepSeek R1 做证明核查或生成变式题，单次要 10-30 秒，整个网页会卡死转圈。apex-jobqueue 把这些操作放到 `ThreadPoolExecutor` 后台执行，立即返回 `job_id`，UI 轮询刷新进度。

## 技术选型

- **执行**：`concurrent.futures.ThreadPoolExecutor`（纯 Python，零依赖）
- **存储**：复用 apex-db 的 SQLite（独立 `job_queue` 表）
- **UI 刷新**：`st.rerun()` + 轮询
- **进度更新**：线程安全的数据库原子更新

## 快速上手

```python
from apex_jobqueue import submit_job, get_job, JobStatus

def run_proof_checker(problem, progress_callback=None, cancel_token=None):
    progress_callback(30, "正在逐行校验...")
    # ... 调用 AI ...
    progress_callback(100, "核查完成")
    return {"verdict": "正确"}

job_id = submit_job("proof_check", run_proof_checker, problem="...")  # 立即返回
job = get_job(job_id)
if job.status == JobStatus.COMPLETED:
    print(job.result_data)
```

任务函数若声明 `progress_callback` / `cancel_token` 形参，会被自动注入。

## Streamlit 集成

```python
import streamlit as st
from apex_jobqueue import submit_job, st_job_progress, JobStatus

if st.button("开始核查"):
    st.session_state.job_id = submit_job("proof_check", run_proof_checker, problem=problem)

if "job_id" in st.session_state:
    job = st_job_progress(st.session_state.job_id)  # 进度条 + 自动轮询刷新
    if job and job.status == JobStatus.COMPLETED:
        st.success("核查完成！")
        st.write(job.result_data)
```

## 队列管理

```python
from apex_jobqueue import cancel_job, retry_job, list_jobs, cleanup_old_jobs

cancel_job(job_id)            # 取消（排队中直接撤销，执行中协作式停止）
new_id = retry_job(job_id)    # 重试失败任务，返回新 job_id
list_jobs(status=JobStatus.FAILED)
cleanup_old_jobs(days=7)      # 清理 7 天前的已结束任务
```

## 测试

```bash
uv run pytest apex-jobqueue/tests
```
