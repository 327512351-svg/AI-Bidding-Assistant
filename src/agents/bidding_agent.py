from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from src.agents.optimization_advisor import OptimizationAdviceResult, OptimizationAdvisor
from src.agents.project_analyzer import ProjectAnalysisResult, ProjectAnalyzer
from src.agents.proposal_generator import ProposalDraftResult, ProposalGenerator
from src.knowledge_base.retrieval import KnowledgeRetriever, RetrievedCase
from src.utils.file_parser import ParsedDocument, parse_file


@dataclass(frozen=True)
class ProcessTenderResult:
    parsed: ParsedDocument


@dataclass(frozen=True)
class BiddingRunResult:
    process: ProcessTenderResult
    analysis: ProjectAnalysisResult
    retrieved_cases: List[RetrievedCase]
    proposal: ProposalDraftResult
    optimization: Optional[OptimizationAdviceResult]


class BiddingAgent:
    """
    主协调器（baseline）：
    - 解析招标文件
    - 项目分析
    - 知识库检索
    - 标书草稿生成
    - 优化建议
    """

    def __init__(
        self,
        *,
        analyzer: Optional[ProjectAnalyzer] = None,
        retriever: Optional[KnowledgeRetriever] = None,
        generator: Optional[ProposalGenerator] = None,
        advisor: Optional[OptimizationAdvisor] = None,
    ) -> None:
        self.analyzer = analyzer or ProjectAnalyzer()
        self.retriever = retriever or KnowledgeRetriever()
        self.generator = generator or ProposalGenerator()
        self.advisor = advisor or OptimizationAdvisor()

    def process_tender(self, *, file_path: str) -> ProcessTenderResult:
        parsed = parse_file(file_path, chunk=True)
        return ProcessTenderResult(parsed=parsed)

    def analyze_project(self, *, tender_text: str) -> ProjectAnalysisResult:
        return self.analyzer.analyze(tender_excerpt=tender_text)

    def retrieve_knowledge(
        self,
        *,
        query: str,
        k: int | None = None,
        filters: Optional[Dict[str, Any]] = None,
    ) -> List[RetrievedCase]:
        return self.retriever.retrieve(query, k=k, filters=filters)

    def generate_proposal(
        self,
        *,
        project_analysis: Dict[str, Any] | str,
        tender_requirements: str,
        scoring_items: str = "",
        retrieved_cases: List[RetrievedCase],
    ) -> ProposalDraftResult:
        return self.generator.generate(
            project_analysis=project_analysis,
            tender_requirements=tender_requirements,
            scoring_items=scoring_items,
            retrieved_cases=retrieved_cases,
        )

    def optimize_proposal(
        self, *, scoring_criteria: str, scoring_items: str = "", proposal_draft: str
    ) -> OptimizationAdviceResult:
        return self.advisor.advise(scoring_criteria=scoring_criteria, scoring_items=scoring_items, proposal_draft=proposal_draft)

    def run_end_to_end(
        self,
        *,
        file_path: str,
        retrieval_query: Optional[str] = None,
        retrieval_filters: Optional[Dict[str, Any]] = None,
        k: Optional[int] = None,
        enable_optimization: bool = True,
    ) -> BiddingRunResult:
        process = self.process_tender(file_path=file_path)
        parsed = process.parsed

        tender_excerpt = (parsed.sections or {}).get("requirements") or parsed.text[:8000]
        analysis = self.analyze_project(tender_text=tender_excerpt)

        # 检索 query 优先：项目摘要 / requirements
        query = retrieval_query or _default_retrieval_query(analysis, parsed)
        retrieved_cases = self.retrieve_knowledge(query=query, k=k, filters=retrieval_filters)

        tender_requirements = (parsed.sections or {}).get("requirements") or tender_excerpt
        scoring_items = (parsed.sections or {}).get("scoring_criteria_items_json") or (parsed.sections or {}).get("scoring_criteria_outline") or ""
        proposal = self.generate_proposal(
            project_analysis=analysis.parsed_json or analysis.raw_text,
            tender_requirements=tender_requirements,
            scoring_items=scoring_items,
            retrieved_cases=retrieved_cases,
        )

        optimization: Optional[OptimizationAdviceResult] = None
        if enable_optimization:
            scoring = (parsed.sections or {}).get("scoring_criteria") or ""
            optimization = self.optimize_proposal(
                scoring_criteria=scoring,
                scoring_items=scoring_items,
                proposal_draft=proposal.proposal_draft,
            )

        return BiddingRunResult(
            process=process,
            analysis=analysis,
            retrieved_cases=retrieved_cases,
            proposal=proposal,
            optimization=optimization,
        )


def _default_retrieval_query(analysis: ProjectAnalysisResult, parsed: ParsedDocument) -> str:
    if analysis.parsed_json and analysis.parsed_json.get("project_summary"):
        return str(analysis.parsed_json.get("project_summary"))[:400]
    req = (parsed.sections or {}).get("requirements") or ""
    if req.strip():
        return req[:400]
    return parsed.text[:400]


