"""联网参考（best-effort）：AI 出题前抓几条搜索摘要当命题素材。

设计约束：
  * 无任何 API Key——用 DuckDuckGo Lite 的静态 HTML（无 JS、结构稳定）。
  * trust_env=True：本机走 Clash 等系统代理可达；云服务器无代理/被墙时
    在 timeout 内失败 → 返回空列表，出题流程完全不受影响（纯增量素材）。
  * 全链路 try/except：联网永远不能把出题搞挂。
"""

from __future__ import annotations

import html as _html
import re

from apex_logger import get_logger

_logger = get_logger("apex.websearch")

_SNIPPET_RE = re.compile(r'class="result-snippet"[^>]*>(.*?)</td>', re.S)
_TAG_RE = re.compile(r"<[^>]+>")


def search_snippets(query: str, *, limit: int = 3, timeout: float = 4.0) -> list[str]:
    """返回最多 limit 条纯文本搜索摘要；任何失败返回 []。"""
    if not query.strip():
        return []
    try:
        import httpx

        resp = httpx.get(
            "https://lite.duckduckgo.com/lite/",
            params={"q": query},
            headers={"User-Agent": "Mozilla/5.0 (Macintosh) AppleWebKit/537.36"},
            timeout=timeout,
            trust_env=True,   # 有系统代理就用（本机 Clash）；没有则直连
            follow_redirects=True,
        )
        if resp.status_code != 200:
            return []
        out: list[str] = []
        for m in _SNIPPET_RE.finditer(resp.text):
            text = _html.unescape(_TAG_RE.sub("", m.group(1))).strip()
            if len(text) > 20:
                out.append(text[:300])
            if len(out) >= limit:
                break
        return out
    except Exception as exc:  # noqa: BLE001
        _logger.debug("联网参考不可用（不影响出题）：%s", exc)
        return []
