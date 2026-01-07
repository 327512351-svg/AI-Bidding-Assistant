from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Literal, Optional, Tuple

from config.settings import settings


class MissingDependencyError(RuntimeError):
    pass


FileType = Literal["pdf", "docx", "unknown"]


@dataclass(frozen=True)
class ParsedDocument:
    file_path: Path
    file_type: FileType
    text: str
    metadata: Dict[str, Any]
    pages: Optional[List[str]] = None
    sections: Optional[Dict[str, str]] = None
    chunks: Optional[List[str]] = None


SECTION_KEYWORDS: Dict[str, List[str]] = {
    "project_background": ["项目背景", "背景", "项目概况", "项目介绍", "项目说明", "概述"],
    "requirements": ["项目要求", "技术要求", "服务要求", "采购需求", "需求说明", "工作内容", "范围"],
    "scoring_criteria": ["评分标准", "评标办法", "评审标准", "评分细则", "评标标准", "评分办法"],
    "commercial_terms": ["商务条款", "商务要求", "合同条款", "付款", "交付", "服务期限", "违约责任", "报价要求"],
}


def parse_file(
    file_path: str | Path,
    *,
    chunk: bool = True,
    chunk_size: Optional[int] = None,
    chunk_overlap: Optional[int] = None,
) -> ParsedDocument:
    path = Path(file_path).expanduser().resolve()
    if not path.exists():
        raise FileNotFoundError(str(path))

    file_type = _infer_file_type(path)
    if file_type == "pdf":
        doc = parse_pdf(path)
    elif file_type == "docx":
        doc = parse_docx(path)
    else:
        raise ValueError(f"不支持的文件类型：{path.suffix}（仅支持 .pdf / .docx）")

    cleaned = clean_text(doc.text)
    sections = extract_key_sections(cleaned)

    chunks: Optional[List[str]] = None
    if chunk:
        chunks = split_text(
            cleaned,
            chunk_size=chunk_size or settings.chunk_size,
            chunk_overlap=chunk_overlap or settings.chunk_overlap,
        )

    return ParsedDocument(
        file_path=doc.file_path,
        file_type=doc.file_type,
        text=cleaned,
        metadata=doc.metadata,
        pages=doc.pages,
        sections=sections,
        chunks=chunks,
    )


def parse_pdf(path: Path) -> ParsedDocument:
    try:
        from PyPDF2 import PdfReader  # type: ignore
    except Exception as e:  # pragma: no cover
        raise MissingDependencyError(
            "缺少依赖 PyPDF2，无法解析 PDF。请先执行：pip install -r requirements.txt"
        ) from e

    reader = PdfReader(str(path))
    pages_text: List[str] = []
    for page in reader.pages:
        try:
            pages_text.append(page.extract_text() or "")
        except Exception:
            pages_text.append("")

    text = "\n\n".join(pages_text)

    metadata: Dict[str, Any] = {
        "source": str(path),
        "file_name": path.name,
        "file_type": "pdf",
        "parsed_at": datetime.utcnow().isoformat() + "Z",
        "num_pages": len(reader.pages),
    }

    # 尽量补充 PDF 元数据（不同 PDF 可能为空）
    try:
        info = reader.metadata  # type: ignore[attr-defined]
        if info:
            for k, v in dict(info).items():
                metadata[f"pdf_meta_{str(k).lstrip('/')}"] = v
    except Exception:
        pass

    return ParsedDocument(file_path=path, file_type="pdf", text=text, metadata=metadata, pages=pages_text)


def parse_docx(path: Path) -> ParsedDocument:
    try:
        import docx  # type: ignore
    except Exception as e:  # pragma: no cover
        raise MissingDependencyError(
            "缺少依赖 python-docx，无法解析 Word。请先执行：pip install -r requirements.txt"
        ) from e

    doc = docx.Document(str(path))
    paragraphs = [p.text for p in doc.paragraphs if p.text is not None]
    text = "\n".join(paragraphs)

    metadata: Dict[str, Any] = {
        "source": str(path),
        "file_name": path.name,
        "file_type": "docx",
        "parsed_at": datetime.utcnow().isoformat() + "Z",
        "num_paragraphs": len(paragraphs),
    }

    # Word 核心属性（可能为空）
    try:
        core = doc.core_properties
        for attr in ("author", "title", "subject", "keywords", "category", "comments"):
            val = getattr(core, attr, None)
            if val:
                metadata[f"docx_{attr}"] = val
    except Exception:
        pass

    return ParsedDocument(file_path=path, file_type="docx", text=text, metadata=metadata, pages=None)


def clean_text(text: str) -> str:
    """
    文本清洗：
    - 统一换行
    - 去除多余空白
    - 处理常见乱码/不可见字符
    """
    if not text:
        return ""
    t = text.replace("\r\n", "\n").replace("\r", "\n")
    t = t.replace("\u00a0", " ")  # NBSP
    t = re.sub(r"[ \t]+", " ", t)
    t = re.sub(r"\n{3,}", "\n\n", t)
    t = "\n".join(line.rstrip() for line in t.splitlines())
    return t.strip()


def split_text(text: str, *, chunk_size: int = 1200, chunk_overlap: int = 150) -> List[str]:
    """
    大文件分块处理。优先使用 LangChain 的 RecursiveCharacterTextSplitter；
    若未安装 LangChain，则使用简易字符切分。
    """
    if not text:
        return []

    try:
        from langchain_text_splitters import RecursiveCharacterTextSplitter  # type: ignore

        splitter = RecursiveCharacterTextSplitter(
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
            separators=["\n\n", "\n", "。", "；", "，", " ", ""],
        )
        return splitter.split_text(text)
    except Exception:
        # fallback: 简易滑窗切分
        chunks: List[str] = []
        start = 0
        n = len(text)
        while start < n:
            end = min(n, start + chunk_size)
            chunk = text[start:end].strip()
            if chunk:
                chunks.append(chunk)
            if end >= n:
                break
            start = max(0, end - chunk_overlap)
        return chunks


def extract_key_sections(text: str) -> Dict[str, str]:
    """
    关键章节抽取（启发式）：
    - 先定位各章节关键词出现位置
    - 按出现顺序切片，得到每章内容
    注意：招标文件格式差异很大，这里先做“可用的 baseline”，后续可迭代为更鲁棒的章节识别算法。
    """
    if not text:
        return {}

    hit_list: List[Tuple[int, str, str]] = []
    lowered = text  # 中文无需 lower；保留原文用于切片

    for section, kws in SECTION_KEYWORDS.items():
        for kw in kws:
            idx = lowered.find(kw)
            if idx != -1:
                hit_list.append((idx, section, kw))

    if not hit_list:
        return {}

    # 每个 section 仅保留最靠前命中的关键词
    earliest_by_section: Dict[str, Tuple[int, str]] = {}
    for idx, sec, kw in hit_list:
        if sec not in earliest_by_section or idx < earliest_by_section[sec][0]:
            earliest_by_section[sec] = (idx, kw)

    ordered = sorted(((idx, sec, kw) for sec, (idx, kw) in earliest_by_section.items()), key=lambda x: x[0])

    sections: Dict[str, str] = {}
    for i, (start_idx, sec, kw) in enumerate(ordered):
        end_idx = ordered[i + 1][0] if i + 1 < len(ordered) else len(text)
        snippet = text[start_idx:end_idx].strip()
        # 有些文件会在标题后紧跟大量空白/目录，这里做一点点压缩
        snippet = re.sub(r"\n{3,}", "\n\n", snippet)
        sections[sec] = snippet

    # 额外：如果“评分标准”被识别到，尝试抓取条款序号/分值关键词做轻量结构化（可选）
    if "scoring_criteria" in sections:
        sections["scoring_criteria_outline"] = "\n".join(_extract_scoring_outline(sections["scoring_criteria"]))
        sections["scoring_criteria_items_json"] = json.dumps(
            parse_scoring_criteria_items(sections["scoring_criteria"]),
            ensure_ascii=False,
            indent=2,
        )

    return sections


def parse_scoring_criteria_items(text: str) -> List[Dict[str, Any]]:
    """
    评分标准结构化（baseline）：
    - 以“行”为单位提取可能的评分点
    - 识别序号与“X分”字样
    输出示例：
    [{"id":"S1","title":"团队资质","points":10,"raw":"1. 团队资质（10分）..."}]
    """
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    items: List[Dict[str, Any]] = []

    # 常见编号：1. / 1、 / （1） / 1)
    num_pat = re.compile(r"^(\(?\d+[\)\.\、]|\（\d+\）)\s*")
    pts_pat = re.compile(r"(?P<pts>\d+(?:\.\d+)?)\s*分")

    for ln in lines:
        # 快速过滤：必须出现编号或分值
        if not (num_pat.search(ln) or pts_pat.search(ln)):
            continue

        pts_m = pts_pat.search(ln)
        points: Optional[float] = None
        if pts_m:
            try:
                points = float(pts_m.group("pts"))
            except Exception:
                points = None

        # title：去掉编号前缀，再去掉“X分”附近括号
        title = num_pat.sub("", ln).strip()
        # 移除括号内分值描述（保留正文）
        title = re.sub(r"[（(]\s*\d+(?:\.\d+)?\s*分\s*[）)]", "", title).strip()
        # 截断避免过长
        title = title[:80]

        items.append(
            {
                "id": f"S{len(items) + 1}",
                "title": title,
                "points": points,
                "raw": ln[:500],
            }
        )

    # 去重（按 raw）
    seen = set()
    uniq: List[Dict[str, Any]] = []
    for it in items:
        key = it.get("raw") or ""
        if key in seen:
            continue
        seen.add(key)
        uniq.append(it)

    return uniq[:200]


def _extract_scoring_outline(text: str) -> List[str]:
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    picked: List[str] = []
    pat = re.compile(r"^(\d+[\.\、])\s*.+|.*(\d+)\s*分.*")
    for ln in lines:
        if pat.match(ln):
            picked.append(ln)
    return picked[:200]


def _infer_file_type(path: Path) -> FileType:
    suf = path.suffix.lower().lstrip(".")
    if suf == "pdf":
        return "pdf"
    if suf == "docx":
        return "docx"
    return "unknown"


