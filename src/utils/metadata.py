from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Tuple


CANONICAL_KEYS = {
    "city",
    "business",
    "customer_type",
    "industry",
    "region",
    "client",
    "project_type",
}

KEY_ALIASES = {
    "城市": "city",
    "city": "city",
    "City": "city",
    "业态": "business",
    "business": "business",
    "biz": "business",
    "客户类型": "customer_type",
    "customer_type": "customer_type",
    "行业": "industry",
    "industry": "industry",
    "区域": "region",
    "region": "region",
    "客户": "client",
    "client": "client",
    "项目类型": "project_type",
    "project_type": "project_type",
}


@dataclass(frozen=True)
class MetadataNormalizationResult:
    normalized: Dict[str, Any]
    warnings: List[str]


def normalize_metadata(meta: Dict[str, Any]) -> MetadataNormalizationResult:
    """
    元数据规范化（baseline）：
    - key 做别名映射（如 城市/city/City -> city）
    - value 做轻量清洗（去空白、去“市/省”等后缀）
    - 只对已知字段做强规范，未知字段原样保留
    """
    out: Dict[str, Any] = {}
    warnings: List[str] = []

    for k, v in (meta or {}).items():
        if v is None:
            continue

        canon = KEY_ALIASES.get(str(k), str(k))
        if canon in CANONICAL_KEYS:
            val, w = _normalize_value(canon, v)
            out[canon] = val
            warnings.extend(w)
        else:
            # 未知字段不改动，但 key 统一为 str
            out[str(k)] = v

    return MetadataNormalizationResult(normalized=out, warnings=warnings)


def normalize_filters(filters: Dict[str, Any] | None) -> Dict[str, Any] | None:
    """
    检索 where filters 规范化：只做 key 别名映射与 value 清洗，避免 where 写错字段名。
    """
    if not filters:
        return None
    res = normalize_metadata(filters)
    return res.normalized


def _normalize_value(key: str, value: Any) -> Tuple[Any, List[str]]:
    warnings: List[str] = []

    if isinstance(value, (int, float, bool)):
        return value, warnings

    s = str(value).strip()
    if not s:
        return "", warnings

    if key == "city":
        # 去除常见后缀
        for suf in ("市", "省", "自治区", "特别行政区"):
            if s.endswith(suf) and len(s) > len(suf):
                s = s[: -len(suf)]
                break
        return s, warnings

    if key in ("business", "customer_type", "industry", "region", "client", "project_type"):
        return s.replace("　", " "), warnings

    warnings.append(f"unknown_canonical_key:{key}")
    return s, warnings


