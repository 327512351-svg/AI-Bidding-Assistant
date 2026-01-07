from __future__ import annotations

import pytest

from src.utils.prompt_templates import PROJECT_ANALYSIS, PromptRenderError, PromptTemplate


def test_prompt_template_render_success() -> None:
    t = PromptTemplate(system="hi {name}", user="u {name}")
    out = t.render(variables={"name": "rocky"})
    assert out["system"] == "hi rocky"
    assert out["user"] == "u rocky"


def test_prompt_template_render_missing_key() -> None:
    t = PromptTemplate(system="hi {name}", user="u {name}")
    with pytest.raises(PromptRenderError):
        t.render(variables={})


def test_project_analysis_template_renders() -> None:
    out = PROJECT_ANALYSIS.render(variables={"tender_excerpt": "测试"})
    assert "测试" in out["user"]


