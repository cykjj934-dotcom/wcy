"""批量解析测试。"""

from __future__ import annotations

from apex_parser import parse_batch


def test_batch_local_with_progress() -> None:
    texts = ["求 x^2 的导数", "解方程 x-1=0", "已知等差数列求和"]
    progress: list[int] = []
    result = parse_batch(
        texts, progress_callback=lambda p, t: progress.append(p), max_workers=2
    )
    assert result.success_count == 3
    assert len(result.questions) == 3
    assert progress and progress[-1] == 100


def test_batch_dedup() -> None:
    texts = ["求 x^2 的导数", "求  x^2  的导数", "解方程 x-1=0"]  # 前两条规范化后相同
    result = parse_batch(texts)
    assert result.duplicate_count == 1
    # 重复项也回填了解析结果
    dup = next(i for i in result.items if i.duplicate_of is not None)
    assert dup.question is not None
    assert dup.question.category == result.items[0].question.category


def test_batch_no_dedup() -> None:
    texts = ["求 x^2 的导数", "求 x^2 的导数"]
    result = parse_batch(texts, dedup=False)
    assert result.duplicate_count == 0
    assert result.success_count == 2


def test_batch_failure_isolation(monkeypatch) -> None:
    # 让某一题解析抛异常，不应影响其它题
    import apex_parser.batch as batch_mod

    original = batch_mod.parse_question

    def flaky(text, client, **kwargs):
        if "炸" in text:
            raise RuntimeError("解析炸了")
        return original(text, client, **kwargs)

    monkeypatch.setattr(batch_mod, "parse_question", flaky)
    result = parse_batch(["正常题：求导数", "炸的题"])
    assert result.success_count == 1
    assert result.fail_count == 1
    failed = next(i for i in result.items if not i.ok and i.duplicate_of is None)
    assert "炸" in failed.error


def test_batch_concurrent_local() -> None:
    # client=None 时本地解析是纯函数，可安全并发
    texts = [f"求 x^{i} 的导数" for i in range(12)]
    result = parse_batch(texts, max_workers=4)
    assert result.success_count == 12


def test_batch_preserves_order() -> None:
    texts = ["解方程 a=0", "求导数 b", "已知数列 c"]
    result = parse_batch(texts)
    assert [i.index for i in result.items] == [0, 1, 2]


def test_batch_empty() -> None:
    result = parse_batch([])
    assert result.success_count == 0
    assert result.items == []
