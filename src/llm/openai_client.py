from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from config.settings import settings


class LLMConfigurationError(RuntimeError):
    pass


@dataclass(frozen=True)
class ChatMessage:
    role: str
    content: str


class OpenAIChatClient:
    """
    OpenAI-Compatible Chat Client（基于 openai>=1.x）。
    默认走 DeepSeek（OpenAI 兼容接口），也支持切回 OpenAI。

    通过环境变量控制：
    - LLM_PROVIDER=deepseek|openai
    - DEEPSEEK_API_KEY / DEEPSEEK_BASE_URL / DEEPSEEK_MODEL
    - OPENAI_API_KEY / OPENAI_BASE_URL / OPENAI_MODEL
    """

    def __init__(self, *, model: Optional[str] = None, provider: Optional[str] = None) -> None:
        provider = (provider or settings.llm_provider or "deepseek").strip().lower()

        if provider == "deepseek":
            api_key = settings.deepseek_api_key.get_secret_value().strip() if settings.deepseek_api_key else ""
            base_url = settings.deepseek_base_url
            self.model = model or settings.deepseek_model
            if not api_key:
                raise LLMConfigurationError(
                    "未配置 DEEPSEEK_API_KEY；请在项目根目录 .env 中设置后再调用 LLM 功能。"
                )
        elif provider == "openai":
            api_key = settings.openai_api_key.get_secret_value().strip() if settings.openai_api_key else ""
            base_url = settings.openai_base_url
            self.model = model or settings.openai_model
            if not api_key:
                raise LLMConfigurationError(
                    "未配置 OPENAI_API_KEY；请在项目根目录 .env 中设置后再调用 LLM 功能。"
                )
        else:
            raise LLMConfigurationError(f"不支持的 LLM_PROVIDER：{provider}（仅支持 deepseek/openai）")

        try:
            from openai import OpenAI  # type: ignore
        except Exception as e:  # pragma: no cover
            raise RuntimeError("缺少依赖 openai，请先执行：pip install -r requirements.txt") from e

        # OpenAI SDK 支持 base_url，从而兼容 DeepSeek 等 OpenAI-Compatible API
        self._client = OpenAI(api_key=api_key, base_url=base_url)

    def chat(
        self,
        *,
        messages: List[ChatMessage],
        temperature: float = 0.2,
        max_output_tokens: int = 1200,
        extra: Optional[Dict[str, Any]] = None,
    ) -> str:
        payload_messages: List[Dict[str, str]] = [{"role": m.role, "content": m.content} for m in messages]
        extra = extra or {}

        # 兼容不同模型/版本字段：优先 max_output_tokens，否则退回 max_tokens
        try:
            resp = self._client.chat.completions.create(
                model=self.model,
                messages=payload_messages,
                temperature=temperature,
                max_output_tokens=max_output_tokens,  # type: ignore[arg-type]
                **extra,
            )
        except TypeError:
            resp = self._client.chat.completions.create(
                model=self.model,
                messages=payload_messages,
                temperature=temperature,
                max_tokens=max_output_tokens,
                **extra,
            )

        return (resp.choices[0].message.content or "").strip()

 