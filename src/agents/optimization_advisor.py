from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from src.llm.openai_client import ChatMessage, LLMConfigurationError, OpenAIChatClient
from src.utils.prompt_templates import OPTIMIZATION_ADVICE


@dataclass(frozen=True)
class OptimizationAdviceResult:
    advice: str
    used_llm: bool


class OptimizationAdvisor:
    def __init__(self, *, model: Optional[str] = None) -> None:
        self.model = model

    def advise(self, *, scoring_criteria: str, scoring_items: str = "", proposal_draft: str) -> OptimizationAdviceResult:
        scoring_criteria = (scoring_criteria or "").strip()
        scoring_items = (scoring_items or "").strip()
        proposal_draft = (proposal_draft or "").strip()

        if not proposal_draft:
            return OptimizationAdviceResult(advice="标书草稿为空，无法给出优化建议。", used_llm=False)

        try:
            llm = OpenAIChatClient(model=self.model)
            rendered = OPTIMIZATION_ADVICE.render(
                variables={
                    "scoring_criteria": (scoring_criteria or "（未提供评分标准，请补充）")[:12000],
                    "scoring_items": scoring_items[:12000] or "（无）",
                    "proposal_draft": proposal_draft[:12000],
                }
            )
            out = llm.chat(
                messages=[
                    ChatMessage(role="system", content=rendered["system"]),
                    ChatMessage(role="user", content=rendered["user"]),
                ],
                temperature=0.2,
                max_output_tokens=1600,
            )
            return OptimizationAdviceResult(advice=out, used_llm=True)
        except LLMConfigurationError:
            baseline = (
                "总体评价：\n"
                "- （未配置 OPENAI_API_KEY，当前为离线模式基线提示）\n\n"
                "缺失项清单：\n"
                "- 请对照评分标准逐条检查：团队资质、案例、方法论、交付物、计划、保障、合规声明等。\n\n"
                "可提升得分的改写建议：\n"
                "- 将“我们有经验”改为“提供3个同类项目案例：背景-范围-成果-证明材料”。\n"
                "- 将泛泛描述改为量化承诺：SLA、响应时间、验收指标、里程碑。\n\n"
                "风险点与合规检查：\n"
                "- 付款/工期/违约条款是否逐条响应。\n"
                "- 关键承诺是否与商务报价一致。\n"
            ).strip()
            return OptimizationAdviceResult(advice=baseline, used_llm=False)


