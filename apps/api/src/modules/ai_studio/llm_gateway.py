from collections.abc import AsyncGenerator
from dataclasses import dataclass
from typing import Any

from core_shared.config import get_settings
from core_shared.exceptions import ValidationAppError
from modules.ai_studio.providers import (
    MODEL_BY_ID,
    PROVIDER_ADAPTERS,
    MultimodalPart,
    ProviderError,
    ProviderGenerateRequest,
    resolve_default_provider_and_model,
)


@dataclass(frozen=True, slots=True)
class LLMResult:
    text: str
    provider: str
    model: str
    tokens_in: int
    tokens_out: int
    cost_usd: float
    latency_ms: int = 0


class LLMGateway:
    """Lớp điều phối thống nhất tới Gemini / OpenAI / Anthropic / Ollama / VYRO Local."""

    def resolve_validated_model(self, requested_model: str | None) -> tuple[str, str]:
        if not requested_model or requested_model == "default":
            return resolve_default_provider_and_model()
        spec = MODEL_BY_ID.get(requested_model)
        if spec is None:
            raise ValidationAppError(
                code="MODEL_NOT_ALLOWED",
                message=f"Model '{requested_model}' không nằm trong danh sách cho phép.",
            )
        adapter = PROVIDER_ADAPTERS[spec.provider]
        if not adapter.is_configured():
            raise ValidationAppError(
                code="PROVIDER_UNCONFIGURED",
                message=f"Provider '{spec.provider}' chưa được cấu hình API key trên máy chủ.",
            )
        return spec.provider, spec.id

    async def generate(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        history: list[tuple[str, str]] | None = None,
        fallback_text: str,
        requested_model: str | None = None,
        image_parts: list[MultimodalPart] | None = None,
        raise_on_provider_error: bool = False,
    ) -> LLMResult:
        settings = get_settings()
        provider, model = self.resolve_validated_model(requested_model)
        adapter = PROVIDER_ADAPTERS[provider]
        req = ProviderGenerateRequest(
            model=model,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            history=history or [],
            max_tokens=settings.ai_max_output_tokens,
            timeout_seconds=settings.ai_request_timeout,
            fallback_text=fallback_text,
            image_parts=image_parts,
        )
        try:
            res = await adapter.generate(req)
            return LLMResult(
                text=res.text,
                provider=res.provider,
                model=res.model,
                tokens_in=res.tokens_in,
                tokens_out=res.tokens_out,
                cost_usd=res.cost_usd,
                latency_ms=res.latency_ms,
            )
        except ProviderError:
            if raise_on_provider_error:
                raise
            local_res = await PROVIDER_ADAPTERS["vyro_local"].generate(req)
            return LLMResult(
                text=local_res.text,
                provider="vyro_local",
                model="vyro-assistant-v1",
                tokens_in=local_res.tokens_in,
                tokens_out=local_res.tokens_out,
                cost_usd=0.0,
                latency_ms=local_res.latency_ms,
            )

    async def stream(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        history: list[tuple[str, str]] | None = None,
        fallback_text: str,
        requested_model: str | None = None,
        image_parts: list[MultimodalPart] | None = None,
    ) -> AsyncGenerator[dict[str, Any], None]:
        settings = get_settings()
        provider, model = self.resolve_validated_model(requested_model)
        adapter = PROVIDER_ADAPTERS[provider]
        req = ProviderGenerateRequest(
            model=model,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            history=history or [],
            max_tokens=settings.ai_max_output_tokens,
            timeout_seconds=settings.ai_request_timeout,
            fallback_text=fallback_text,
            image_parts=image_parts,
        )
        async for chunk in adapter.stream(req):
            yield chunk


llm_gateway = LLMGateway()
