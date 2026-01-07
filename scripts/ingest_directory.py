from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Dict, List

from src.knowledge_base.document_processor import DocumentProcessor
from src.knowledge_base.vector_store import MissingDependencyError
from src.utils.metadata import normalize_metadata


def main() -> None:
    parser = argparse.ArgumentParser(description="Ingest a directory of PDFs/DOCX into ChromaDB.")
    parser.add_argument("dir", type=str, help="Directory path")
    parser.add_argument("--recursive", action="store_true", help="Recurse into subdirectories (default: false)")
    parser.add_argument("--meta", type=str, default="", help="Extra metadata as JSON string, e.g. '{\"city\":\"上海\"}'")
    parser.add_argument(
        "--patterns",
        type=str,
        default="*.pdf,*.docx",
        help="File patterns, comma separated (default: *.pdf,*.docx)",
    )
    parser.add_argument("--fail-fast", action="store_true", help="Stop on first error")
    args = parser.parse_args()

    extra_meta = json.loads(args.meta) if args.meta else None
    if isinstance(extra_meta, dict):
        extra_meta = normalize_metadata(extra_meta).normalized

    try:
        processor = DocumentProcessor()

        root = Path(args.dir).expanduser().resolve()
        if not root.exists():
            raise FileNotFoundError(str(root))

        patterns = [p.strip() for p in (args.patterns or "").split(",") if p.strip()]
        files = _collect_files(root, patterns=patterns, recursive=bool(args.recursive))

        results: List[Dict[str, Any]] = []
        errors: List[Dict[str, Any]] = []

        try:
            from tqdm import tqdm  # type: ignore

            iterator = tqdm(files, desc="ingest", unit="file")
        except Exception:
            iterator = files

        for p in iterator:
            try:
                r = processor.ingest_file(p, extra_metadata=extra_meta)
                results.append(r.__dict__)
            except Exception as e:
                err = {"file": str(p), "error": str(e)}
                errors.append(err)
                if args.fail_fast:
                    raise
    except MissingDependencyError as e:
        raise SystemExit(str(e)) from e

    print(
        json.dumps(
            {
                "ingested": len(results),
                "failed": len(errors),
                "items": results,
                "errors": errors,
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()


def _collect_files(root: Path, *, patterns: List[str], recursive: bool) -> List[Path]:
    out: List[Path] = []
    for pat in patterns:
        if recursive:
            out.extend(list(root.rglob(pat)))
        else:
            out.extend(list(root.glob(pat)))
    # 去重 + 稳定排序
    uniq = sorted({p.resolve() for p in out if p.is_file()})
    return uniq


