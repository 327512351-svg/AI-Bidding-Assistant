from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Optional


class MissingDependencyError(RuntimeError):
    pass


@dataclass(frozen=True)
class DocxExportOptions:
    title: str = "投标文件（草稿）"
    author: Optional[str] = None


def export_markdown_to_docx(*, markdown_text: str, out_path: str | Path, options: Optional[DocxExportOptions] = None) -> Path:
    """
    将 markdown（主要识别 #/##/### 标题与普通段落）导出为 docx。
    目标：先提供“可交付 baseline”，后续可迭代为更强的样式/目录/页眉页脚。
    """
    options = options or DocxExportOptions()
    out = Path(out_path).expanduser().resolve()
    out.parent.mkdir(parents=True, exist_ok=True)

    try:
        import docx  # type: ignore
    except Exception as e:  # pragma: no cover
        raise MissingDependencyError("缺少依赖 python-docx，无法导出 Word。请先执行：pip install -r requirements.txt") from e

    document = docx.Document()
    document.core_properties.title = options.title
    if options.author:
        document.core_properties.author = options.author

    # 封面标题
    document.add_heading(options.title, level=0)

    lines = (markdown_text or "").splitlines()
    buffer: list[str] = []

    def flush_paragraph() -> None:
        nonlocal buffer
        text = "\n".join(buffer).strip()
        buffer = []
        if not text:
            return
        for para in text.split("\n"):
            if para.strip():
                document.add_paragraph(para.strip())

    for ln in lines:
        s = ln.rstrip()
        if s.startswith("### "):
            flush_paragraph()
            document.add_heading(s[4:].strip(), level=3)
        elif s.startswith("## "):
            flush_paragraph()
            document.add_heading(s[3:].strip(), level=2)
        elif s.startswith("# "):
            flush_paragraph()
            document.add_heading(s[2:].strip(), level=1)
        elif s.strip() == "":
            flush_paragraph()
        else:
            buffer.append(s)

    flush_paragraph()

    document.save(str(out))
    return out


