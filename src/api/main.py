from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Dict, Optional

from fastapi import FastAPI, File, Request, UploadFile  # type: ignore[import-not-found]
from fastapi.middleware.cors import CORSMiddleware  # type: ignore[import-not-found]
from fastapi.responses import FileResponse, JSONResponse  # type: ignore[import-not-found]
from fastapi.staticfiles import StaticFiles  # type: ignore[import-not-found]
from pydantic import BaseModel, Field

from config.settings import BASE_DIR, settings
from src.agents.bidding_agent import BiddingAgent
from src.api.helpers import fail, ok
from src.knowledge_base.vector_store import MissingDependencyError as VectorStoreMissingDependencyError
from src.llm.openai_client import LLMConfigurationError
from src.utils.file_parser import MissingDependencyError as ParserMissingDependencyError
from src.utils.file_parser import parse_file
from src.utils.logging_config import setup_logging
from src.utils.docx_exporter import DocxExportOptions, MissingDependencyError as DocxMissingDependencyError, export_markdown_to_docx
from src.api.task_manager import TaskManager


app = FastAPI(title="AI Bidding Assistant", version="0.1.0")

setup_logging()
logger = logging.getLogger("api")
tasks = TaskManager()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ---- Frontend (static) ----
FRONTEND_DIR = (BASE_DIR / "frontend").resolve()
STATIC_DIR = (FRONTEND_DIR / "static").resolve()
STATIC_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/", include_in_schema=False)
def ui_index() -> FileResponse:
    index_path = (FRONTEND_DIR / "index.html").resolve()
    return FileResponse(path=str(index_path), media_type="text/html; charset=utf-8")


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.exception_handler(LLMConfigurationError)
async def handle_llm_config_error(request: Request, exc: LLMConfigurationError) -> JSONResponse:
    logger.warning("LLMConfigurationError path=%s error=%s", request.url.path, str(exc))
    return JSONResponse(status_code=400, content=fail(code="CONFIG_ERROR", message=str(exc)))


@app.exception_handler(ParserMissingDependencyError)
async def handle_parser_missing_dependency(request: Request, exc: ParserMissingDependencyError) -> JSONResponse:
    logger.warning("MissingDependency(Parser) path=%s error=%s", request.url.path, str(exc))
    return JSONResponse(status_code=400, content=fail(code="MISSING_DEPENDENCY", message=str(exc)))


@app.exception_handler(VectorStoreMissingDependencyError)
async def handle_vector_store_missing_dependency(
    request: Request, exc: VectorStoreMissingDependencyError
) -> JSONResponse:
    logger.warning("MissingDependency(VectorStore) path=%s error=%s", request.url.path, str(exc))
    return JSONResponse(status_code=400, content=fail(code="MISSING_DEPENDENCY", message=str(exc)))


@app.exception_handler(DocxMissingDependencyError)
async def handle_docx_missing_dependency(request: Request, exc: DocxMissingDependencyError) -> JSONResponse:
    logger.warning("DocxMissingDependency path=%s error=%s", request.url.path, str(exc))
    return JSONResponse(status_code=400, content=fail(code="MISSING_DEPENDENCY", message=str(exc)))


@app.exception_handler(FileNotFoundError)
async def handle_not_found(request: Request, exc: FileNotFoundError) -> JSONResponse:
    logger.info("FileNotFound path=%s error=%s", request.url.path, str(exc))
    return JSONResponse(status_code=404, content=fail(code="NOT_FOUND", message=str(exc)))


@app.exception_handler(ValueError)
async def handle_value_error(request: Request, exc: ValueError) -> JSONResponse:
    logger.info("ValueError path=%s error=%s", request.url.path, str(exc))
    return JSONResponse(status_code=400, content=fail(code="BAD_REQUEST", message=str(exc)))


@app.exception_handler(Exception)
async def handle_unexpected(request: Request, exc: Exception) -> JSONResponse:
    logger.exception("UnhandledError path=%s", request.url.path)
    return JSONResponse(status_code=500, content=fail(code="INTERNAL_ERROR", message=str(exc)))


class AnalyzeProjectRequest(BaseModel):
    tender_excerpt: str = Field(..., description="招标文件节选（建议：需求/评分标准等核心部分）")


class GenerateProposalRequest(BaseModel):
    project_analysis: Any = Field(..., description="项目分析 JSON 或字符串")
    tender_requirements: str = Field(..., description="招标要求/评分点摘录")
    scoring_items: Optional[Any] = Field(default=None, description="结构化评分点（可选：list/dict/json）")
    scoring_criteria: str = Field(default="", description="评分标准全文/节选（可选）")
    retrieval_query: Optional[str] = Field(default=None, description="用于检索相似案例的查询（可选）")
    retrieval_filters: Optional[Dict[str, Any]] = Field(default=None, description="向量库过滤条件（可选）")
    k: Optional[int] = Field(default=None, description="检索条数（可选）")


class OptimizeProposalRequest(BaseModel):
    proposal_draft: str
    scoring_criteria: str = Field(default="", description="评分标准/评审要点（可选）")


class ExportDocxRequest(BaseModel):
    markdown: str = Field(..., description="标书草稿（markdown/纯文本）")
    title: str = Field(default="投标文件（草稿）")
    author: str = Field(default="")


@app.post("/api/v1/async/run-end-to-end")
async def async_run_end_to_end(
    file: UploadFile = File(...),
    retrieval_query: str = "",
    retrieval_filters: str = "",
    k: int = 0,
    no_optimize: bool = False,
) -> Dict[str, Any]:
    """
    异步执行端到端流程（文件上传 -> 解析/分析/检索/生成/优化）。
    返回 task_id，用于查询进度与结果。
    - retrieval_filters: JSON 字符串（可选）
    """
    settings.ensure_dirs()
    upload_dir = (BASE_DIR / "data" / "uploads").resolve()
    upload_dir.mkdir(parents=True, exist_ok=True)

    suffix = Path(file.filename or "").suffix
    safe_name = Path(file.filename or "uploaded").name
    save_path = (upload_dir / safe_name).with_suffix(suffix or ".bin")
    save_path.write_bytes(await file.read())

    filters_obj: Optional[Dict[str, Any]] = None
    if retrieval_filters.strip():
        filters_obj = json.loads(retrieval_filters)

    task = tasks.create()

    def job(progress) -> Dict[str, Any]:
        agent = BiddingAgent()
        progress(10, "parsed input saved")

        # 端到端运行（内部会 parse/analyze/retrieve/generate/optimize）
        progress(20, "running workflow")
        res = agent.run_end_to_end(
            file_path=str(save_path),
            retrieval_query=retrieval_query.strip() or None,
            retrieval_filters=filters_obj,
            k=(k if k > 0 else None),
            enable_optimization=not no_optimize,
        )
        progress(90, "formatting result")

        scoring_items_json = ((res.process.parsed.sections or {}).get("scoring_criteria_items_json")) or "[]"
        try:
            scoring_items = json.loads(scoring_items_json)
        except Exception:
            scoring_items = []

        return {
            "saved_path": str(save_path),
            "scoring_items": scoring_items,
            "analysis": {
                "used_llm": res.analysis.used_llm,
                "parsed_json": res.analysis.parsed_json,
                "raw_text": res.analysis.raw_text,
            },
            "retrieved_cases": [
                {
                    "id": c.result.id,
                    "distance": c.result.distance,
                    "metadata": c.result.metadata,
                    "winning_factors": c.winning_factors,
                }
                for c in res.retrieved_cases
            ],
            "proposal": {"used_llm": res.proposal.used_llm, "proposal_draft": res.proposal.proposal_draft},
            "optimization": (
                {"used_llm": res.optimization.used_llm, "advice": res.optimization.advice} if res.optimization else None
            ),
        }

    tasks.run_in_thread(task.id, job)
    return ok({"task_id": task.id})


@app.get("/api/v1/tasks/{task_id}")
def get_task(task_id: str) -> Dict[str, Any]:
    t = tasks.get(task_id)
    if not t:
        raise FileNotFoundError(f"task not found: {task_id}")
    return ok(
        {
            "id": t.id,
            "status": t.status,
            "progress": t.progress,
            "message": t.message,
            "error": t.error,
            "started_at": t.started_at,
            "finished_at": t.finished_at,
        }
    )


@app.get("/api/v1/tasks/{task_id}/result")
def get_task_result(task_id: str) -> Dict[str, Any]:
    t = tasks.get(task_id)
    if not t:
        raise FileNotFoundError(f"task not found: {task_id}")
    if t.status == "failed":
        return fail(code="TASK_FAILED", message=t.error or "task failed")
    if t.status != "succeeded":
        return ok({"status": t.status, "progress": t.progress, "message": t.message})
    return ok(t.result)


@app.post("/api/v1/process-tender")
async def process_tender(file: UploadFile = File(...)) -> Dict[str, Any]:
    """
    上传并解析招标文件（PDF/DOCX），返回元数据、关键章节、分块数与文本预览。
    """
    settings.ensure_dirs()
    upload_dir = (BASE_DIR / "data" / "uploads").resolve()
    upload_dir.mkdir(parents=True, exist_ok=True)

    suffix = Path(file.filename or "").suffix
    safe_name = Path(file.filename or "uploaded").name
    save_path = (upload_dir / safe_name).with_suffix(suffix or ".bin")

    content = await file.read()
    save_path.write_bytes(content)

    doc = parse_file(save_path, chunk=True)
    scoring_items_json = (doc.sections or {}).get("scoring_criteria_items_json") or "[]"
    try:
        scoring_items = json.loads(scoring_items_json)
    except Exception:
        scoring_items = []

    return ok(
        {
            "saved_path": str(save_path),
            "file_type": doc.file_type,
            "metadata": doc.metadata,
            "sections": doc.sections or {},
            "scoring_items": scoring_items,
            "num_chunks": len(doc.chunks or []),
            "text_preview": doc.text[:2000],
        }
    )


@app.post("/api/v1/analyze-project")
def analyze_project(req: AnalyzeProjectRequest) -> Dict[str, Any]:
    agent = BiddingAgent()
    analysis = agent.analyze_project(tender_text=req.tender_excerpt)
    return ok(
        {
            "used_llm": analysis.used_llm,
            "parsed_json": analysis.parsed_json,
            "raw_text": analysis.raw_text,
        }
    )


@app.post("/api/v1/generate-proposal")
def generate_proposal(req: GenerateProposalRequest) -> Dict[str, Any]:
    agent = BiddingAgent()
    query = req.retrieval_query or _default_query_from_project_analysis(req.project_analysis) or req.tender_requirements
    cases = agent.retrieve_knowledge(query=query, k=req.k, filters=req.retrieval_filters)
    draft = agent.generate_proposal(
        project_analysis=req.project_analysis,
        tender_requirements=req.tender_requirements,
        scoring_items=_normalize_scoring_items(req.scoring_items, req.scoring_criteria),
        retrieved_cases=cases,
    )
    cases_compact = [
        {
            "id": c.result.id,
            "distance": c.result.distance,
            "metadata": c.result.metadata,
            "winning_factors": c.winning_factors,
        }
        for c in cases
    ]
    return ok(
        {
            "used_llm": draft.used_llm,
            "proposal_draft": draft.proposal_draft,
            "retrieved_cases": cases_compact,
        }
    )


@app.post("/api/v1/optimize-proposal")
def optimize_proposal(req: OptimizeProposalRequest) -> Dict[str, Any]:
    agent = BiddingAgent()
    advice = agent.optimize_proposal(scoring_criteria=req.scoring_criteria, proposal_draft=req.proposal_draft)
    return ok({"used_llm": advice.used_llm, "advice": advice.advice})


@app.post("/api/v1/export-proposal-docx")
def export_proposal_docx(req: ExportDocxRequest) -> FileResponse:
    """
    将标书草稿（markdown/纯文本）导出为 docx，并返回文件下载。
    """
    export_dir = (BASE_DIR / "data" / "exports").resolve()
    export_dir.mkdir(parents=True, exist_ok=True)
    out_path = export_dir / "proposal_draft.docx"
    export_markdown_to_docx(
        markdown_text=req.markdown,
        out_path=out_path,
        options=DocxExportOptions(title=req.title, author=req.author or None),
    )
    return FileResponse(
        path=str(out_path),
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        filename=out_path.name,
    )


def _default_query_from_project_analysis(project_analysis: Any) -> str:
    if isinstance(project_analysis, dict):
        # 优先用 project_summary
        val = project_analysis.get("project_summary") or ""
        if isinstance(val, str) and val.strip():
            return val.strip()[:400]
        try:
            return json.dumps(project_analysis, ensure_ascii=False)[:400]
        except Exception:
            return ""
    if isinstance(project_analysis, str):
        return project_analysis.strip()[:400]
    return ""


def _normalize_scoring_items(scoring_items: Any, scoring_criteria: str) -> str:
    if scoring_items is None:
        return (scoring_criteria or "").strip()
    if isinstance(scoring_items, str):
        s = scoring_items.strip()
        # 字符串可能是 json，也可能是纯文本
        return s or (scoring_criteria or "").strip()
    try:
        return json.dumps(scoring_items, ensure_ascii=False, indent=2)
    except Exception:
        return (scoring_criteria or "").strip()


