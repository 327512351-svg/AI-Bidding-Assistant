from __future__ import annotations

from pathlib import Path

from src.utils.docx_exporter import export_markdown_to_docx


def test_export_markdown_to_docx(tmp_path: Path) -> None:
    md = "# 一级\n\n## 二级\n内容\n"
    out = export_markdown_to_docx(markdown_text=md, out_path=tmp_path / "a.docx")
    assert out.exists()
    assert out.suffix == ".docx"


