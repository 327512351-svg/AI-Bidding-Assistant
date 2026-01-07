from __future__ import annotations

from src.utils.file_parser import clean_text, extract_key_sections, parse_scoring_criteria_items, split_text


def test_clean_text_basic() -> None:
    raw = "a  \t b\r\n\r\n\r\nc\u00a0d"
    out = clean_text(raw)
    assert "  " not in out
    assert "\r" not in out
    assert "\u00a0" not in out
    assert out.startswith("a b")


def test_split_text_fallback_or_langchain() -> None:
    text = "x" * 3000
    chunks = split_text(text, chunk_size=1000, chunk_overlap=100)
    assert len(chunks) >= 3
    assert all(chunks)


def test_extract_key_sections() -> None:
    text = "项目背景\n这里是背景内容\n\n评分标准\n1. 满分10分\n\n商务条款\n付款方式"
    sections = extract_key_sections(text)
    assert "project_background" in sections
    assert "scoring_criteria" in sections
    assert "commercial_terms" in sections
    assert "scoring_criteria_outline" in sections
    assert "scoring_criteria_items_json" in sections


def test_parse_scoring_criteria_items() -> None:
    items = parse_scoring_criteria_items("评分标准\n1. 团队资质（10分）\n2、案例（20分）")
    assert len(items) >= 2
    assert items[0]["id"] == "S1"
    assert items[0]["points"] in (10.0, 10)


