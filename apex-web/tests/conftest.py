"""apex-web 测试：API 路由、中间件、核心逻辑。"""

from __future__ import annotations

import sys
import os
import tempfile

# 测试数据隔离：必须在任何 apex 模块导入前设置 APEX_DATA_DIR——apex_config
# 首次加载时读取该变量决定 data_dir。不隔离的话，测试会直接读写项目
# .apex-data（用户真实数据）：注册 testadmin 污染账号表，且真实库首账号是
# 用户本人 → testadmin 落为学生 → 所有管理员用例 403。
os.environ.setdefault("APEX_TEST_DATA_DIR_CREATED", "")
if not os.environ.get("APEX_TEST_DATA_DIR_CREATED"):
    _test_dir = tempfile.mkdtemp(prefix="apex-web-test-")
    os.environ["APEX_DATA_DIR"] = _test_dir
    os.environ["APEX_TEST_DATA_DIR_CREATED"] = _test_dir

# 确保 workspace 包可导入
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pytest

@pytest.fixture(autouse=True)
def mock_cockpit_completion(monkeypatch):
    """自动 Mock AI 训练舱的 LLM 调用，避免单元测试时真的去调 API 或本地 Ollama。"""
    from apex_web.core.cockpit import AIRouter
    
    def mock_complete(self, decision, prompt, *, system, temperature, use_cache=True, timeout=None):
        if "topic" in prompt or "出题" in prompt or "高考数学" in prompt:
            return "已知函数 $f(x) = x^2 + ax$，求 $a$ 的值。", "思考过程：这是一道二次函数的题目。"
        return "回答正确！", "思考过程：解答步骤正确。"
        
    monkeypatch.setattr(AIRouter, "_complete", mock_complete)

