"""Apex Web — Project Apex 的国际级深色沉浸 Web UI。

替代原有 Streamlit apex-ui，提供：
- FastAPI 后端（包装 34 个业务模块）
- 单文件 SPA 前端（无需构建，对标 Quizlet Plus / RemNote / Notion / Apple HIG）
- 默认接入本地 Ollama（纯本地推理，零外部 API）
"""

from __future__ import annotations

__version__ = "1.1.0"  # v5.4: bcrypt upgrade, FAMILIAR rating, auth hardening, LRU cache
