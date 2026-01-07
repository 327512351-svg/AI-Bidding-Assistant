from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any, Dict, Optional

from src.llm.openai_client import ChatMessage, LLMConfigurationError, OpenAIChatClient
from src.utils.prompt_templates import PROJECT_ANALYSIS


def _extract_json_object(text: str) -> Optional[Dict[str, Any]]:
    """
    从 LLM 输出中尽量提取 JSON 对象：
    - 先直接 json.loads
    - 再尝试截取最外层 {...}
    """
    raw = (text or "").strip()
    if not raw:
        return None
    try:
        obj = json.loads(raw)
        return obj if isinstance(obj, dict) else None
    except Exception:
        pass

    m = re.search(r"\{[\s\S]*\}", raw)
    if not m:
        return None
    try:
        obj = json.loads(m.group(0))
        return obj if isinstance(obj, dict) else None
    except Exception:
        return None


@dataclass(frozen=True)
class ProjectAnalysisResult:
    raw_text: str
    parsed_json: Optional[Dict[str, Any]]
    used_llm: bool


class ProjectAnalyzer:
    def __init__(self, *, model: Optional[str] = None) -> None:
        self.model = model

    def analyze(self, *, tender_excerpt: str) -> ProjectAnalysisResult:
        tender_excerpt = (tender_excerpt or "").strip()

        # 无内容直接返回
        if not tender_excerpt:
            empty = {
                "project_summary": "",
                "customer_pain_points": [],
                "deliverables": [],
                "key_requirements": [],
                "risks": [],
                "scoring_strategy": [],
                "must_respond_items": [],
            }
            return ProjectAnalysisResult(raw_text=json.dumps(empty, ensure_ascii=False), parsed_json=empty, used_llm=False)

        # 先尝试 LLM
        try:
            llm = OpenAIChatClient(model=self.model)
            rendered = PROJECT_ANALYSIS.render(variables={"tender_excerpt": tender_excerpt[:12000]})
            out = llm.chat(
                messages=[
                    ChatMessage(role="system", content=rendered["system"]),
                    ChatMessage(role="user", content=rendered["user"]),
                ],
                temperature=0.2,
                max_output_tokens=1400,
            )
            parsed = _extract_json_object(out)
            return ProjectAnalysisResult(raw_text=out, parsed_json=parsed, used_llm=True)
        except LLMConfigurationError:
            # 退化：启发式（不追求完美，只保证“能产出结构化占位”）
            baseline = {
                "project_summary": tender_excerpt[:500],
                "customer_pain_points": [],
                "deliverables": [],
                "key_requirements": _baseline_extract_requirements(tender_excerpt),
                "risks": [],
                "scoring_strategy": [],
                "must_respond_items": [],
            }
            raw = json.dumps(baseline, ensure_ascii=False, indent=2)
            return ProjectAnalysisResult(raw_text=raw, parsed_json=baseline, used_llm=False)


def _baseline_extract_requirements(text: str) -> list[str]:
    lines = [ln.strip() for ln in re.split(r"[\n\r]+", text) if ln.strip()]
    kws = ("要求", "应", "必须", "需", "提供", "不少于", "不得", "禁止", "符合")
    picked: list[str] = []
    for ln in lines:
        if any(k in ln for k in kws):
            picked.append(ln[:240])
    # 去重保序
    seen = set()
    out: list[str] = []
    for ln in picked:
        if ln not in seen:
            seen.add(ln)
            out.append(ln)
    return out[:40]

 