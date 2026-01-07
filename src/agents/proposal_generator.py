from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from src.knowledge_base.retrieval import RetrievedCase
from src.llm.openai_client import ChatMessage, LLMConfigurationError, OpenAIChatClient
from src.utils.prompt_templates import PROPOSAL_GENERATION


@dataclass(frozen=True)
class ProposalDraftResult:
    proposal_draft: str
    used_llm: bool


def _format_retrieved_cases(cases: List[RetrievedCase]) -> str:
    if not cases:
        return "（无）"
    lines: List[str] = []
    for i, c in enumerate(cases, start=1):
        meta = c.result.metadata or {}
        title = meta.get("file_name") or meta.get("source") or c.result.id
        lines.append(f"案例{i}：{title}（distance={c.result.distance:.4f}）")
        if c.winning_factors:
            for wf in c.winning_factors[:12]:
                lines.append(f"- {wf}")
        lines.append("")
    return "\n".join(lines).strip()


class ProposalGenerator:
    def __init__(self, *, model: Optional[str] = None) -> None:
        self.model = model

    def generate(
        self,
        *,
        project_analysis: Dict[str, Any] | str,
        tender_requirements: str,
        scoring_items: str = "",
        retrieved_cases: List[RetrievedCase],
    ) -> ProposalDraftResult:
        tender_requirements = (tender_requirements or "").strip()
        scoring_items = (scoring_items or "").strip()
        cases_text = _format_retrieved_cases(retrieved_cases)

        if isinstance(project_analysis, dict):
            pa_text = _safe_compact_json(project_analysis)
        else:
            pa_text = (project_analysis or "").strip()

        # 优先 LLM
        try:
            llm = OpenAIChatClient(model=self.model)
            rendered = PROPOSAL_GENERATION.render(
                variables={
                    "project_analysis": pa_text[:12000],
                    "tender_requirements": tender_requirements[:12000],
                    "scoring_items": scoring_items[:12000] or "（无）",
                    "retrieved_cases": cases_text[:12000],
                }
            )
            out = llm.chat(
                messages=[
                    ChatMessage(role="system", content=rendered["system"]),
                    ChatMessage(role="user", content=rendered["user"]),
                ],
                temperature=0.4,
                max_output_tokens=2200,
            )
            return ProposalDraftResult(proposal_draft=out, used_llm=True)
        except LLMConfigurationError:
            # 退化：拼接“可编辑草稿”
            draft = _baseline_proposal(pa_text, tender_requirements, scoring_items, cases_text)
            return ProposalDraftResult(proposal_draft=draft, used_llm=False)


def _safe_compact_json(obj: Dict[str, Any]) -> str:
    try:
        import json

        return json.dumps(obj, ensure_ascii=False, indent=2)
    except Exception:
        return str(obj)


def _baseline_proposal(project_analysis: str, tender_requirements: str, scoring_items: str, retrieved_cases: str) -> str:
    return (
        "## 1) 方案总述\n"
        f"{project_analysis[:1200]}\n\n"
        "## 2) 服务范围与交付物\n"
        "- （待补充：对照招标要求逐条列出交付物）\n\n"
        "## 3) 项目组织与团队\n"
        "- 项目经理：\n"
        "- 技术负责人：\n"
        "- 交付团队：\n\n"
        "## 4) 实施方法与里程碑计划\n"
        "- 启动与澄清\n"
        "- 方案设计\n"
        "- 开发/实施\n"
        "- 联调/验收\n"
        "- 运维支持\n\n"
        "## 5) 质量与风险控制\n"
        "- 质量保证：评审、测试、验收标准\n"
        "- 风险管理：识别、跟踪、应对预案\n\n"
        "## 6) 关键条款响应要点（逐条）\n"
        f"{tender_requirements[:2000] or '（缺少招标要求摘录，请从招标文件“需求/商务条款/评分标准”中补充）'}\n\n"
        "## 7) 评分点响应矩阵\n"
        f"{scoring_items[:2000] or '（未提供结构化评分点；建议先用 process-tender 解析评分标准）'}\n\n"
        "## 附：相似案例/中标要素（参考）\n"
        f"{retrieved_cases[:2500]}\n"
    ).strip()

 