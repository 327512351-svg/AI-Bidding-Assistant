from __future__ import annotations

import argparse
from pathlib import Path

from src.utils.docx_exporter import DocxExportOptions, MissingDependencyError, export_markdown_to_docx


def main() -> None:
    parser = argparse.ArgumentParser(description="Export proposal markdown/text to .docx.")
    parser.add_argument("input", type=str, help="Input markdown/text file path")
    parser.add_argument("--out", type=str, default="", help="Output .docx path (optional)")
    parser.add_argument("--title", type=str, default="投标文件（草稿）", help="Document title")
    parser.add_argument("--author", type=str, default="", help="Document author (optional)")
    args = parser.parse_args()

    in_path = Path(args.input).expanduser().resolve()
    if not in_path.exists():
        raise SystemExit(f"输入文件不存在：{in_path}")

    out_path = Path(args.out).expanduser().resolve() if args.out else in_path.with_suffix(".docx")

    try:
        export_markdown_to_docx(
            markdown_text=in_path.read_text(encoding="utf-8"),
            out_path=out_path,
            options=DocxExportOptions(title=args.title, author=args.author or None),
        )
    except MissingDependencyError as e:
        raise SystemExit(str(e)) from e

    print(str(out_path))


if __name__ == "__main__":
    main()


