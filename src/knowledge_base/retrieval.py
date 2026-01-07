from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from config.settings import settings
from src.knowledge_base.vector_store import SearchResult, VectorStore
from src.utils.metadata import normalize_filters


@dataclass(frozen=True)
class RetrievedCase:
    result: SearchResult
    winning_factors: List[str]


class KnowledgeRetriever:
    def __init__(self, vector_store: Optional[VectorStore] = None) -> None:
        self.vector_store = vector_store or VectorStore()

    def retrieve(
        self,
        query: str,
        *,
        k: Optional[int] = None,
        filters: Optional[Dict[str, Any]] = None,
    ) -> List[RetrievedCase]:
        k = k or settings.top_k_retrieval
        results = self.vector_store.similarity_search(query, k=k, where=normalize_filters(filters))
        out: List[RetrievedCase] = []
        for r in results:
            out.append(RetrievedCase(result=r, winning_factors=extract_winning_factors(r.text)))
        return out


def extract_winning_factors(text: str) -> List[str]:
    """
    中标要素提取（baseline）：
    - 抽取包含“优势/亮点/经验/资质/团队/响应/案例/交付/风险”等关键词的句子或行
    后续可升级为：结构化要素分类 + LLM 归纳 + 评分映射。
    """
    if not text.strip():
        return []

    lines = [ln.strip() for ln in re.split(r"[\n\r]+", text) if ln.strip()]
    kws = ("优势", "亮点", "经验", "资质", "团队", "响应", "案例", "交付", "风险", "保障", "承诺", "安全", "合规")

    picked: List[str] = []
    for ln in lines:
        if any(k in ln for k in kws):
            picked.append(ln)

    # 进一步对超长行做截断，避免后续 prompt 过长
    compact: List[str] = []
    for ln in picked:
        compact.append(ln[:300])

    # 去重但保持顺序
    seen = set()
    uniq: List[str] = []
    for ln in compact:
        if ln not in seen:
            seen.add(ln)
            uniq.append(ln)
    return uniq[:50]


