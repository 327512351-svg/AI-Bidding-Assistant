from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from config.settings import settings


class MissingDependencyError(RuntimeError):
    pass


class SentenceTransformerEmbeddingFunction:
    """
    Chroma embedding function wrapper based on sentence-transformers.
    Chroma 会调用 __call__(List[str]) -> List[List[float]].
    """

    def __init__(self, model_name: str):
        self._model_name = model_name
        try:
            from sentence_transformers import SentenceTransformer  # type: ignore
        except Exception as e:  # pragma: no cover
            raise MissingDependencyError(
                "缺少依赖 sentence-transformers，无法生成向量。请先执行：pip install -r requirements.txt"
            ) from e

        self._model = SentenceTransformer(model_name)

    def __call__(self, input: Any) -> List[List[float]]:  # noqa: A002 (chroma uses `input`)
        texts = _normalize_text_list(input)
        vecs = self._model.encode(texts, normalize_embeddings=True)
        return [v.tolist() for v in vecs]

    # Chroma EmbeddingFunction protocol（不同版本可能会调用 name()/get_config()）
    def name(self) -> str:  # pragma: no cover
        return f"sentence-transformers:{self._model_name}"

    def get_config(self) -> Dict[str, Any]:  # pragma: no cover
        return {"model_name": self._model_name}

    # 新版 chromadb 可能调用 embed_query / embed_documents
    def embed_query(self, input: Any, **_: Any) -> List[List[float]]:  # noqa: A002  # pragma: no cover
        # chromadb 可能把 query 也以 list[str] 形式传入；这里统一返回二维 embeddings
        texts = _normalize_text_list(input)
        if not texts:
            return []
        return self(texts)

    def embed_documents(self, input: List[str], **_: Any) -> List[List[float]]:  # noqa: A002  # pragma: no cover
        return self(input)


class CallableEmbeddingFunctionAdapter:
    """
    将简单 callable(List[str])->List[List[float]] 适配为 chromadb embedding function 协议。
    """

    def __init__(self, fn: Callable[[List[str]], List[List[float]]], *, name: str = "callable") -> None:
        self._fn = fn
        self._name = name

    def __call__(self, input: Any) -> List[List[float]]:  # noqa: A002
        texts = _normalize_text_list(input)
        return self._fn(texts)

    def name(self) -> str:  # pragma: no cover
        return f"callable:{self._name}"

    def get_config(self) -> Dict[str, Any]:  # pragma: no cover
        return {"adapter": "callable", "name": self._name}

    def embed_query(self, input: Any, **_: Any) -> List[List[float]]:  # noqa: A002  # pragma: no cover
        texts = _normalize_text_list(input)
        if not texts:
            return []
        return self(texts)

    def embed_documents(self, input: List[str], **_: Any) -> List[List[float]]:  # noqa: A002  # pragma: no cover
        return self(input)


def _normalize_text_list(value: Any) -> List[str]:
    """
    将 Chroma 可能传入的 input 规范为 List[str]：
    - str -> [str]
    - List[str] -> List[str]
    - List[List[str]] -> 展平为 List[str]
    - 其他 -> 尽量转成 str
    """
    if value is None:
        return []
    if isinstance(value, str):
        s = value.strip()
        return [s] if s else []
    if isinstance(value, list):
        out: List[str] = []
        for it in value:
            if it is None:
                continue
            if isinstance(it, str):
                s = it.strip()
                if s:
                    out.append(s)
            elif isinstance(it, list):
                # 只展平一层
                for it2 in it:
                    if isinstance(it2, str) and it2.strip():
                        out.append(it2.strip())
                    elif it2 is not None:
                        out.append(str(it2))
            else:
                out.append(str(it))
        return out
    return [str(value)]


@dataclass(frozen=True)
class SearchResult:
    id: str
    text: str
    metadata: Dict[str, Any]
    distance: float


class VectorStore:
    def __init__(
        self,
        *,
        persist_dir: Path | None = None,
        collection_name: str = "documents",
        embedding_model: Optional[str] = None,
        embedding_function: Optional[Callable[[List[str]], List[List[float]]]] = None,
    ) -> None:
        self.persist_dir = (persist_dir or settings.vector_db_dir).expanduser().resolve()
        self.persist_dir.mkdir(parents=True, exist_ok=True)

        embedding_model = embedding_model or settings.embeddings_model

        try:
            import chromadb  # type: ignore
        except Exception as e:  # pragma: no cover
            raise MissingDependencyError(
                "缺少依赖 chromadb，无法使用向量数据库。请先执行：pip install -r requirements.txt"
            ) from e

        self._client = chromadb.PersistentClient(path=str(self.persist_dir))
        if embedding_function is None:
            ef: Any = SentenceTransformerEmbeddingFunction(embedding_model)
        else:
            # 如果传入的是简单 callable（测试/离线场景），做协议适配
            if hasattr(embedding_function, "embed_query") and hasattr(embedding_function, "name"):
                ef = embedding_function  # type: ignore[assignment]
            else:
                ef = CallableEmbeddingFunctionAdapter(embedding_function, name=getattr(embedding_function, "__name__", "fn"))
        self._collection = self._client.get_or_create_collection(
            name=collection_name,
            embedding_function=ef,
            metadata={"hnsw:space": "cosine"},
        )

    def add_texts(
        self,
        *,
        texts: List[str],
        metadatas: Optional[List[Dict[str, Any]]] = None,
        ids: Optional[List[str]] = None,
    ) -> None:
        if not texts:
            return
        metadatas = metadatas or [{} for _ in texts]
        if len(metadatas) != len(texts):
            raise ValueError("metadatas 长度必须与 texts 一致")

        if ids is None:
            ids = [f"doc_{i}" for i in range(len(texts))]
        if len(ids) != len(texts):
            raise ValueError("ids 长度必须与 texts 一致")

        self._collection.add(documents=texts, metadatas=metadatas, ids=ids)

    def similarity_search(
        self,
        query: str,
        *,
        k: int = 5,
        where: Optional[Dict[str, Any]] = None,
    ) -> List[SearchResult]:
        if not query.strip():
            return []

        res = self._collection.query(
            query_texts=[query],
            n_results=k,
            where=where,
            include=["documents", "metadatas", "distances"],
        )

        docs = res.get("documents", [[]])[0] or []
        metas = res.get("metadatas", [[]])[0] or []
        dists = res.get("distances", [[]])[0] or []
        ids = res.get("ids", [[]])[0] or []

        out: List[SearchResult] = []
        for i in range(min(len(docs), len(metas), len(dists), len(ids))):
            out.append(SearchResult(id=str(ids[i]), text=str(docs[i]), metadata=dict(metas[i] or {}), distance=float(dists[i])))
        return out


