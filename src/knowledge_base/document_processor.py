from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence

from config.settings import settings
from src.knowledge_base.vector_store import VectorStore
from src.utils.file_parser import ParsedDocument, parse_file
from src.utils.metadata import normalize_metadata


@dataclass(frozen=True)
class IngestedDocument:
    source: str
    doc_id: str
    num_chunks: int
    metadata: Dict[str, Any]


def _stable_chunk_id(source: str, chunk_index: int) -> str:
    key = f"{source}::chunk::{chunk_index}".encode("utf-8")
    return hashlib.sha256(key).hexdigest()[:32]


class DocumentProcessor:
    def __init__(self, vector_store: Optional[VectorStore] = None) -> None:
        self.vector_store = vector_store or VectorStore()

    def ingest_file(
        self,
        file_path: str | Path,
        *,
        extra_metadata: Optional[Dict[str, Any]] = None,
    ) -> IngestedDocument:
        doc: ParsedDocument = parse_file(
            file_path,
            chunk=True,
            chunk_size=settings.chunk_size,
            chunk_overlap=settings.chunk_overlap,
        )
        if not doc.chunks:
            return IngestedDocument(
                source=str(doc.file_path),
                doc_id=_stable_chunk_id(str(doc.file_path), 0),
                num_chunks=0,
                metadata=doc.metadata,
            )

        base_meta: Dict[str, Any] = dict(doc.metadata or {})
        if extra_metadata:
            base_meta.update(extra_metadata)
        norm = normalize_metadata(base_meta)
        base_meta = norm.normalized
        if norm.warnings:
            base_meta["meta_warnings"] = norm.warnings

        texts: List[str] = []
        metadatas: List[Dict[str, Any]] = []
        ids: List[str] = []

        for i, chunk in enumerate(doc.chunks):
            texts.append(chunk)
            ids.append(_stable_chunk_id(str(doc.file_path), i))

            m = dict(base_meta)
            m.update(
                {
                    "doc_id": _stable_chunk_id(str(doc.file_path), 0),
                    "chunk_index": i,
                    "chunk_size": len(chunk),
                    "file_type": doc.file_type,
                }
            )
            metadatas.append(m)

        self.vector_store.add_texts(texts=texts, metadatas=metadatas, ids=ids)

        return IngestedDocument(
            source=str(doc.file_path),
            doc_id=_stable_chunk_id(str(doc.file_path), 0),
            num_chunks=len(texts),
            metadata=base_meta,
        )

    def ingest_directory(
        self,
        dir_path: str | Path,
        *,
        patterns: Sequence[str] = ("*.pdf", "*.docx"),
        extra_metadata: Optional[Dict[str, Any]] = None,
        recursive: bool = True,
    ) -> List[IngestedDocument]:
        root = Path(dir_path).expanduser().resolve()
        if not root.exists():
            raise FileNotFoundError(str(root))

        files = list(_iter_files(root, patterns=patterns, recursive=recursive))
        results: List[IngestedDocument] = []
        for p in files:
            results.append(self.ingest_file(p, extra_metadata=extra_metadata))
        return results


def _iter_files(root: Path, *, patterns: Sequence[str], recursive: bool) -> Iterable[Path]:
    for pat in patterns:
        if recursive:
            yield from root.rglob(pat)
        else:
            yield from root.glob(pat)


