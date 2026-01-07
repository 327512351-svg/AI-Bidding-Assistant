from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Optional


class PromptRenderError(ValueError):
    pass


@dataclass(frozen=True)
class PromptTemplate:
    """
    轻量提示词模板：
    - 用 str.format(**vars) 注入动态参数
    - 提供统一的 render()，便于后续替换为更强的模板引擎
    """

    system: str
    user: str

    def render(self, *, variables: Optional[Dict[str, Any]] = None) -> Dict[str, str]:
        variables = variables or {}
        try:
            return {
                "system": self.system.format(**variables),
                "user": self.user.format(**variables),
            }
        except KeyError as e:
            raise PromptRenderError(f"提示词变量缺失：{e}") from e


PROJECT_ANALYSIS = PromptTemplate(
    system=(
        "你是一名资深投标经理与解决方案架构师。你的任务是根据招标文件内容，"
        "输出结构化的项目理解、风险点、评分策略与响应要点。"
        "要求：输出必须可直接用于后续标书撰写。"
    ),
    user=(
        "请分析下面招标文件（可能是节选）。\n\n"
        "【招标文件核心内容】\n{tender_excerpt}\n\n"
        "请按以下 JSON 结构输出（不要加额外字段）：\n"
        "{{\n"
        '  "project_summary": "...",\n'
        '  "customer_pain_points": ["..."],\n'
        '  "deliverables": ["..."],\n'
        '  "key_requirements": ["..."],\n'
        '  "risks": [{{"risk":"...","impact":"...","mitigation":"..."}}],\n'
        '  "scoring_strategy": ["..."],\n'
        '  "must_respond_items": ["..."]\n'
        "}}\n"
    ),
)


PROPOSAL_GENERATION = PromptTemplate(
    system=(
        "你是一名投标方案撰写专家。你需要基于项目分析与相似案例要点，"
        "生成一份可直接粘贴到标书的中文方案内容，强调差异化优势，"
        "并确保逐条响应招标要求与评分点。"
    ),
    user=(
        "【项目分析】\n{project_analysis}\n\n"
        "【招标要求/评分标准摘录】\n{tender_requirements}\n\n"
        "【结构化评分点（如有）】\n{scoring_items}\n\n"
        "【相似案例/中标要素】\n{retrieved_cases}\n\n"
        "请输出：\n"
        "1) 方案总述\n"
        "2) 服务范围与交付物（列表）\n"
        "3) 项目组织与团队\n"
        "4) 实施方法与里程碑计划\n"
        "5) 质量与风险控制\n"
        "6) 关键条款响应要点（逐条）\n"
        "7) 评分点响应矩阵（表格：评分点/分值/响应位置/证据材料）\n"
    ),
)


OPTIMIZATION_ADVICE = PromptTemplate(
    system=(
        "你是一名评标专家与投标审核官。你的任务是审阅标书草稿，"
        "对照评分标准给出可操作的优化建议，并指出缺失项与不一致处。"
    ),
    user=(
        "【评分标准/评审要点】\n{scoring_criteria}\n\n"
        "【结构化评分点（如有）】\n{scoring_items}\n\n"
        "【标书草稿】\n{proposal_draft}\n\n"
        "请输出：\n"
        "- 总体评价（简短）\n"
        "- 缺失项清单（逐条）\n"
        "- 可提升得分的改写建议（逐条，含示例句）\n"
        "- 评分点覆盖检查（逐条：是否覆盖/覆盖位置/建议补充材料）\n"
        "- 风险点与合规检查（逐条）\n"
    ),
)

 