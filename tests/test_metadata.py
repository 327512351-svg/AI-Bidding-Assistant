from __future__ import annotations

from src.utils.metadata import normalize_filters, normalize_metadata


def test_normalize_metadata_keys_and_city() -> None:
    res = normalize_metadata({"城市": "上海市", "业态": "零售", "x": 1})
    assert res.normalized["city"] == "上海"
    assert res.normalized["business"] == "零售"
    assert res.normalized["x"] == 1


def test_normalize_filters_aliases() -> None:
    f = normalize_filters({"City": "北京", "biz": "零售"})
    assert f is not None
    assert f["city"] == "北京"
    assert f["business"] == "零售"


