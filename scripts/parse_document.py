from __future__ import annotations

import argparse
import json
from pathlib import Path

from src.utils.file_parser import MissingDependencyError, parse_file


def main() -> None:
    parser = argparse.ArgumentParser(description="Parse tender/proposal documents (PDF/DOCX).")
    parser.add_argument("file", type=str, help="Path to .pdf or .docx")
    parser.add_argument("--no-chunk", action="store_true", help="Disable chunking")
    parser.add_argument("--out", type=str, default="", help="Output json path (optional)")
    args = parser.parse_args()

    try:
        doc = parse_file(args.file, chunk=not args.no_chunk)
    except MissingDependencyError as e:
        raise SystemExit(str(e)) from e

    payload = {
        "file_path": str(doc.file_path),
        "file_type": doc.file_type,
        "metadata": doc.metadata,
        "text_preview": doc.text[:1200],
        "sections": doc.sections or {},
        "num_chunks": len(doc.chunks or []),
    }

    if args.out:
        out_path = Path(args.out).expanduser().resolve()
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        print(str(out_path))
    else:
        print(json.dumps(payload, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()


