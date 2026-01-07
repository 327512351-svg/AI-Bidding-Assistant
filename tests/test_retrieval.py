from __future__ import annotations

from src.knowledge_base.retrieval import extract_winning_factors


def test_extract_winning_factors_basic() -> None:
    text = "我们的优势是响应快\n无关行\n提供案例证明\n团队经验丰富"
    factors = extract_winning_factors(text)
    assert any("优势" in x for x in factors)
    assert any("案例" in x for x in factors)
    assert any("团队" in x for x in factors)


