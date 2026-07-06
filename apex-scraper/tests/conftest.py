"""apex-scraper 测试配置。"""

import pytest


@pytest.fixture
def sample_html_se() -> str:
    """模拟 StackExchange 题目列表页 HTML。"""
    return """
    <html><body>
    <div class="s-post-summary">
        <a class="s-link">Find the derivative of f(x)=x^2</a>
        <div class="s-post-summary--content-excerpt">
            How do I find the derivative of $f(x)=x^2$ using the limit definition?
        </div>
        <div class="s-post-summary--stats-item">
            <span class="s-post-summary--stats-item-number">15</span>
        </div>
        <a class="post-tag">calculus</a>
        <a class="post-tag">derivatives</a>
    </div>
    <div class="s-post-summary">
        <a class="s-link">Solve $x^2-3x+2=0$</a>
        <div class="s-post-summary--content-excerpt">
            Solve the quadratic equation $x^2-3x+2=0$ for $x$.
        </div>
        <div class="s-post-summary--stats-item">
            <span class="s-post-summary--stats-item-number">5</span>
        </div>
        <a class="post-tag">algebra-precalculus</a>
    </div>
    </body></html>
    """


@pytest.fixture
def sample_question_dicts() -> list[dict]:
    """模拟抓取后的题目数据。"""
    return [
        {
            "content": "求函数 $f(x)=x^3-3x$ 在区间 $[-2,2]$ 上的最大值和最小值。",
            "answer": "最大值为 $2$（在 $x=-1$ 处），最小值为 $-2$（在 $x=1$ 处）",
            "category": "函数与导数",
            "difficulty": 0.6,
            "source_name": "test",
        },
        {
            "content": "计算定积分 $\\int_0^1 (x^2+2x)dx$。",
            "answer": "$\\frac{4}{3}$",
            "category": "函数与导数",
            "difficulty": 0.5,
            "source_name": "test",
        },
    ]
