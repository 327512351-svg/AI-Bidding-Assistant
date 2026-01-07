from __future__ import annotations

import math
from pathlib import Path
from typing import List

from src.knowledge_base.vector_store import VectorStore
from src.utils.file_parser import clean_text, split_text


def _toy_embedding(texts: List[str]) -> List[List[float]]:
    """
    纯本地、无外部依赖的 embedding：
    用关键字符计数构造 3 维向量，并做归一化，适配 cosine space。
    """
    vecs: List[List[float]] = []
    keys = ("标", "书", "投")
    for t in texts:
        v = [float(t.count(k)) for k in keys]
        norm = math.sqrt(sum(x * x for x in v)) or 1.0
        vecs.append([x / norm for x in v])
    return vecs


def test_parse_split_store_retrieve(tmp_path: Path) -> None:
    store = VectorStore(persist_dir=tmp_path / "chroma", collection_name="test", embedding_function=_toy_embedding)

    raw = "项目要求：必须提供投标文件与标书目录。\n评分标准：标书结构完整性。"
    text = clean_text(raw)
    chunks = split_text(text, chunk_size=50, chunk_overlap=10)
    assert chunks

    store.add_texts(texts=chunks, metadatas=[{"source": "unit"} for _ in chunks], ids=[f"c{i}" for i in range(len(chunks))])
    results = store.similarity_search("标书", k=3)
    assert results
    assert any("标书" in r.text for r in results)


