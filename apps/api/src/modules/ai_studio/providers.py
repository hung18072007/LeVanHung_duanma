import json
import time
from abc import ABC, abstractmethod
from collections.abc import AsyncGenerator
from dataclasses import dataclass
from typing import Any

import httpx

from core_shared.config import get_settings


class ProviderError(Exception):
    def __init__(self, code: str, message: str, status_code: int = 502) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


@dataclass(frozen=True, slots=True)
class ModelSpec:
    id: str
    provider: str
    display_name: str
    category: str  # chat | writing | reasoning | vision | fast | cost_efficient
    supports_vision: bool
    supports_video: bool
    supports_streaming: bool
    max_output_tokens: int
    cost_in_per_1m: float
    cost_out_per_1m: float


MODEL_CATALOG: tuple[ModelSpec, ...] = (
    ModelSpec(
        id="vyro-assistant-v1",
        provider="vyro_local",
        display_name="VYRO Built-in Assistant (RAG + Creator)",
        category="cost_efficient",
        supports_vision=False,
        supports_video=False,
        supports_streaming=True,
        max_output_tokens=1200,
        cost_in_per_1m=0.0,
        cost_out_per_1m=0.0,
    ),
    ModelSpec(
        id="gemini-2.0-flash",
        provider="gemini",
        display_name="Gemini 2.0 Flash (Fast & Multimodal)",
        category="fast",
        supports_vision=True,
        supports_video=True,
        supports_streaming=True,
        max_output_tokens=4096,
        cost_in_per_1m=0.10,
        cost_out_per_1m=0.40,
    ),
    ModelSpec(
        id="gemini-2.5-pro",
        provider="gemini",
        display_name="Gemini 2.5 Pro (Reasoning & Vision)",
        category="reasoning",
        supports_vision=True,
        supports_video=True,
        supports_streaming=True,
        max_output_tokens=8192,
        cost_in_per_1m=1.25,
        cost_out_per_1m=5.00,
    ),
    ModelSpec(
        id="gpt-4o-mini",
        provider="openai",
        display_name="GPT-4o Mini (Cost-efficient & Vision)",
        category="cost_efficient",
        supports_vision=True,
        supports_video=False,
        supports_streaming=True,
        max_output_tokens=4096,
        cost_in_per_1m=0.15,
        cost_out_per_1m=0.60,
    ),
    ModelSpec(
        id="gpt-4o",
        provider="openai",
        display_name="GPT-4o (Writing & Vision)",
        category="writing",
        supports_vision=True,
        supports_video=False,
        supports_streaming=True,
        max_output_tokens=4096,
        cost_in_per_1m=2.50,
        cost_out_per_1m=10.00,
    ),
    ModelSpec(
        id="claude-3-5-sonnet-latest",
        provider="anthropic",
        display_name="Claude 3.5 Sonnet (Creator Writing)",
        category="writing",
        supports_vision=True,
        supports_video=False,
        supports_streaming=True,
        max_output_tokens=4096,
        cost_in_per_1m=3.00,
        cost_out_per_1m=15.00,
    ),
    ModelSpec(
        id="ollama-local",
        provider="ollama",
        display_name="Local LLM (Ollama)",
        category="chat",
        supports_vision=False,
        supports_video=False,
        supports_streaming=True,
        max_output_tokens=2048,
        cost_in_per_1m=0.0,
        cost_out_per_1m=0.0,
    ),
)

MODEL_BY_ID: dict[str, ModelSpec] = {m.id: m for m in MODEL_CATALOG}


@dataclass(frozen=True, slots=True)
class MultimodalPart:
    mime_type: str
    base64_data: str


@dataclass(frozen=True, slots=True)
class ProviderGenerateRequest:
    model: str
    system_prompt: str
    user_prompt: str
    history: list[tuple[str, str]]
    max_tokens: int = 1200
    temperature: float = 0.6
    timeout_seconds: float = 30.0
    fallback_text: str = ""
    image_parts: list[MultimodalPart] | None = None


@dataclass(frozen=True, slots=True)
class ProviderResponse:
    text: str
    provider: str
    model: str
    tokens_in: int
    tokens_out: int
    cost_usd: float
    latency_ms: int


def _estimate_tokens(text: str) -> int:
    return max(1, len(text) // 4)


def _estimate_cost(spec: ModelSpec | None, tokens_in: int, tokens_out: int) -> float:
    if spec is None:
        return 0.0
    cost = (tokens_in / 1_000_000.0) * spec.cost_in_per_1m + (
        tokens_out / 1_000_000.0
    ) * spec.cost_out_per_1m
    return round(cost, 6)


def _classify_http_status(status: int, body_text: str) -> ProviderError:
    low = body_text.lower()
    if status in (401, 403) or "api key" in low or "invalid x-api-key" in low:
        return ProviderError(
            "INVALID_API_KEY", "API key của AI provider không hợp lệ hoặc bị thu hồi.", 502
        )
    if status == 429:
        return ProviderError(
            "PROVIDER_RATE_LIMIT", "Nhà cung cấp AI đang quá tải, vui lòng thử lại.", 429
        )
    if status == 400 and ("safety" in low or "content_policy" in low or "blocked" in low):
        return ProviderError(
            "CONTENT_POLICY", "Nội dung không phù hợp chính sách an toàn của model.", 422
        )
    return ProviderError("PROVIDER_UNAVAILABLE", f"AI provider lỗi HTTP {status}.", 502)


class AIProviderAdapter(ABC):
    provider_id: str

    @abstractmethod
    def is_configured(self) -> bool:
        raise NotImplementedError

    @abstractmethod
    async def health_check(self) -> dict[str, Any]:
        raise NotImplementedError

    @abstractmethod
    async def generate(self, req: ProviderGenerateRequest) -> ProviderResponse:
        raise NotImplementedError

    @abstractmethod
    async def stream(self, req: ProviderGenerateRequest) -> AsyncGenerator[dict[str, Any], None]:
        raise NotImplementedError
        yield {}


class VYROLocalProviderAdapter(AIProviderAdapter):
    """Engine tích hợp cục bộ cho RAG/Creator khi chưa cấu hình API key bên ngoài."""

    provider_id = "vyro_local"

    def is_configured(self) -> bool:
        return True

    async def health_check(self) -> dict[str, Any]:
        return {
            "provider": self.provider_id,
            "configured": True,
            "status": "HEALTHY",
            "mode": "local_workspace_rag",
        }

    async def generate(self, req: ProviderGenerateRequest) -> ProviderResponse:
        t0 = time.perf_counter()
        text = req.fallback_text.strip() or (
            f'Mình đã tiếp nhận yêu cầu: "{req.user_prompt[:300]}". '
            "Hiện hệ thống đang chạy chế độ VYRO Built-in (chưa cấu hình GEMINI_API_KEY / "
            "OPENAI_API_KEY / ANTHROPIC_API_KEY nên kết quả dựa trên tri thức nội bộ "
            "& template chuẩn)."
        )
        t_in = _estimate_tokens(req.system_prompt + req.user_prompt)
        t_out = _estimate_tokens(text)
        return ProviderResponse(
            text=text,
            provider=self.provider_id,
            model="vyro-assistant-v1",
            tokens_in=t_in,
            tokens_out=t_out,
            cost_usd=0.0,
            latency_ms=int((time.perf_counter() - t0) * 1000),
        )

    async def stream(self, req: ProviderGenerateRequest) -> AsyncGenerator[dict[str, Any], None]:
        res = await self.generate(req)
        words = res.text.split(" ")
        for idx, w in enumerate(words):
            yield {"event": "delta", "delta": w if idx == len(words) - 1 else f"{w} "}
        yield {"event": "usage", "response": res}


class GeminiProviderAdapter(AIProviderAdapter):
    provider_id = "gemini"

    def is_configured(self) -> bool:
        return bool(get_settings().gemini_api_key.strip())

    async def health_check(self) -> dict[str, Any]:
        if not self.is_configured():
            return {"provider": self.provider_id, "configured": False, "status": "UNCONFIGURED"}
        return {"provider": self.provider_id, "configured": True, "status": "CONFIGURED"}

    def _build_body(self, req: ProviderGenerateRequest) -> dict[str, Any]:
        contents: list[dict[str, Any]] = [
            {"role": "user" if r == "USER" else "model", "parts": [{"text": txt}]}
            for r, txt in req.history
        ]
        user_parts: list[dict[str, Any]] = [{"text": req.user_prompt}]
        for img in req.image_parts or []:
            user_parts.append({"inlineData": {"mimeType": img.mime_type, "data": img.base64_data}})
        contents.append({"role": "user", "parts": user_parts})
        return {
            "systemInstruction": {"parts": [{"text": req.system_prompt}]},
            "contents": contents,
            "generationConfig": {
                "maxOutputTokens": req.max_tokens,
                "temperature": req.temperature,
            },
        }

    async def generate(self, req: ProviderGenerateRequest) -> ProviderResponse:
        key = get_settings().gemini_api_key.strip()
        if not key:
            raise ProviderError("INVALID_API_KEY", "Chưa cấu hình GEMINI_API_KEY.", 503)
        t0 = time.perf_counter()
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{req.model}:generateContent?key={key}"
        )
        try:
            async with httpx.AsyncClient(timeout=req.timeout_seconds) as client:
                res = await client.post(url, json=self._build_body(req))
        except httpx.TimeoutException as exc:
            raise ProviderError("PROVIDER_TIMEOUT", "Gemini phản hồi quá thời gian.", 504) from exc
        except httpx.HTTPError as exc:
            raise ProviderError("PROVIDER_UNAVAILABLE", "Lỗi kết nối tới Gemini.", 502) from exc

        if res.status_code != 200:
            raise _classify_http_status(res.status_code, res.text)
        data = res.json()
        candidates = data.get("candidates") or []
        if not candidates:
            raise ProviderError("CONTENT_POLICY", "Gemini không trả về nội dung hợp lệ.", 422)
        parts = candidates[0].get("content", {}).get("parts", [])
        text = "".join(str(p.get("text", "")) for p in parts).strip()
        usage = data.get("usageMetadata", {})
        t_in = int(usage.get("promptTokenCount", _estimate_tokens(req.user_prompt)))
        t_out = int(usage.get("candidatesTokenCount", _estimate_tokens(text)))
        return ProviderResponse(
            text=text,
            provider=self.provider_id,
            model=req.model,
            tokens_in=t_in,
            tokens_out=t_out,
            cost_usd=_estimate_cost(MODEL_BY_ID.get(req.model), t_in, t_out),
            latency_ms=int((time.perf_counter() - t0) * 1000),
        )

    async def stream(self, req: ProviderGenerateRequest) -> AsyncGenerator[dict[str, Any], None]:
        key = get_settings().gemini_api_key.strip()
        if not key:
            raise ProviderError("INVALID_API_KEY", "Chưa cấu hình GEMINI_API_KEY.", 503)
        t0 = time.perf_counter()
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{req.model}:streamGenerateContent?alt=sse&key={key}"
        )
        full_chunks: list[str] = []
        t_in = _estimate_tokens(req.system_prompt + req.user_prompt)
        t_out = 0
        try:
            async with (
                httpx.AsyncClient(timeout=req.timeout_seconds) as client,
                client.stream("POST", url, json=self._build_body(req)) as resp,
            ):
                if resp.status_code != 200:
                    body = await resp.aread()
                    raise _classify_http_status(resp.status_code, body.decode("utf-8", "ignore"))
                async for line in resp.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    raw = line[5:].strip()
                    if not raw or raw == "[DONE]":
                        continue
                    payload = json.loads(raw)
                    for cand in payload.get("candidates", []):
                        for part in cand.get("content", {}).get("parts", []):
                            txt = part.get("text")
                            if txt:
                                full_chunks.append(txt)
                                yield {"event": "delta", "delta": txt}
                    usage = payload.get("usageMetadata")
                    if usage:
                        t_in = int(usage.get("promptTokenCount", t_in))
                        t_out = int(usage.get("candidatesTokenCount", t_out))
        except httpx.TimeoutException as exc:
            raise ProviderError("PROVIDER_TIMEOUT", "Gemini stream quá thời gian.", 504) from exc
        except httpx.HTTPError as exc:
            raise ProviderError("PROVIDER_UNAVAILABLE", "Mất kết nối stream Gemini.", 502) from exc

        full_text = "".join(full_chunks)
        if t_out == 0:
            t_out = _estimate_tokens(full_text)
        yield {
            "event": "usage",
            "response": ProviderResponse(
                text=full_text,
                provider=self.provider_id,
                model=req.model,
                tokens_in=t_in,
                tokens_out=t_out,
                cost_usd=_estimate_cost(MODEL_BY_ID.get(req.model), t_in, t_out),
                latency_ms=int((time.perf_counter() - t0) * 1000),
            ),
        }


class OpenAIProviderAdapter(AIProviderAdapter):
    provider_id = "openai"

    def is_configured(self) -> bool:
        return bool(get_settings().openai_api_key.strip())

    async def health_check(self) -> dict[str, Any]:
        if not self.is_configured():
            return {"provider": self.provider_id, "configured": False, "status": "UNCONFIGURED"}
        return {"provider": self.provider_id, "configured": True, "status": "CONFIGURED"}

    def _build_messages(self, req: ProviderGenerateRequest) -> list[dict[str, Any]]:
        msgs: list[dict[str, Any]] = [{"role": "system", "content": req.system_prompt}]
        for r, txt in req.history:
            msgs.append({"role": "user" if r == "USER" else "assistant", "content": txt})
        if req.image_parts:
            content_parts: list[dict[str, Any]] = [{"type": "text", "text": req.user_prompt}]
            for img in req.image_parts:
                content_parts.append(
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:{img.mime_type};base64,{img.base64_data}"},
                    }
                )
            msgs.append({"role": "user", "content": content_parts})
        else:
            msgs.append({"role": "user", "content": req.user_prompt})
        return msgs

    async def generate(self, req: ProviderGenerateRequest) -> ProviderResponse:
        key = get_settings().openai_api_key.strip()
        if not key:
            raise ProviderError("INVALID_API_KEY", "Chưa cấu hình OPENAI_API_KEY.", 503)
        t0 = time.perf_counter()
        try:
            async with httpx.AsyncClient(timeout=req.timeout_seconds) as client:
                res = await client.post(
                    "https://api.openai.com/v1/chat/completions",
                    headers={"Authorization": f"Bearer {key}"},
                    json={
                        "model": req.model,
                        "messages": self._build_messages(req),
                        "max_tokens": req.max_tokens,
                        "temperature": req.temperature,
                    },
                )
        except httpx.TimeoutException as exc:
            raise ProviderError("PROVIDER_TIMEOUT", "OpenAI phản hồi quá thời gian.", 504) from exc
        except httpx.HTTPError as exc:
            raise ProviderError("PROVIDER_UNAVAILABLE", "Lỗi kết nối OpenAI.", 502) from exc

        if res.status_code != 200:
            raise _classify_http_status(res.status_code, res.text)
        data = res.json()
        text = str(data["choices"][0]["message"]["content"]).strip()
        usage = data.get("usage", {})
        t_in = int(usage.get("prompt_tokens", _estimate_tokens(req.user_prompt)))
        t_out = int(usage.get("completion_tokens", _estimate_tokens(text)))
        return ProviderResponse(
            text=text,
            provider=self.provider_id,
            model=req.model,
            tokens_in=t_in,
            tokens_out=t_out,
            cost_usd=_estimate_cost(MODEL_BY_ID.get(req.model), t_in, t_out),
            latency_ms=int((time.perf_counter() - t0) * 1000),
        )

    async def stream(self, req: ProviderGenerateRequest) -> AsyncGenerator[dict[str, Any], None]:
        key = get_settings().openai_api_key.strip()
        if not key:
            raise ProviderError("INVALID_API_KEY", "Chưa cấu hình OPENAI_API_KEY.", 503)
        t0 = time.perf_counter()
        chunks: list[str] = []
        t_in = _estimate_tokens(req.system_prompt + req.user_prompt)
        t_out = 0
        try:
            async with (
                httpx.AsyncClient(timeout=req.timeout_seconds) as client,
                client.stream(
                    "POST",
                    "https://api.openai.com/v1/chat/completions",
                    headers={"Authorization": f"Bearer {key}"},
                    json={
                        "model": req.model,
                        "messages": self._build_messages(req),
                        "max_tokens": req.max_tokens,
                        "temperature": req.temperature,
                        "stream": True,
                        "stream_options": {"include_usage": True},
                    },
                ) as resp,
            ):
                if resp.status_code != 200:
                    body = await resp.aread()
                    raise _classify_http_status(resp.status_code, body.decode("utf-8", "ignore"))
                async for line in resp.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    raw = line[5:].strip()
                    if not raw or raw == "[DONE]":
                        continue
                    payload = json.loads(raw)
                    for ch in payload.get("choices", []):
                        delta = ch.get("delta", {}).get("content")
                        if delta:
                            chunks.append(delta)
                            yield {"event": "delta", "delta": delta}
                    if payload.get("usage"):
                        t_in = int(payload["usage"].get("prompt_tokens", t_in))
                        t_out = int(payload["usage"].get("completion_tokens", t_out))
        except httpx.TimeoutException as exc:
            raise ProviderError("PROVIDER_TIMEOUT", "OpenAI stream quá thời gian.", 504) from exc
        except httpx.HTTPError as exc:
            raise ProviderError("PROVIDER_UNAVAILABLE", "Mất kết nối stream OpenAI.", 502) from exc

        full_text = "".join(chunks)
        if t_out == 0:
            t_out = _estimate_tokens(full_text)
        yield {
            "event": "usage",
            "response": ProviderResponse(
                text=full_text,
                provider=self.provider_id,
                model=req.model,
                tokens_in=t_in,
                tokens_out=t_out,
                cost_usd=_estimate_cost(MODEL_BY_ID.get(req.model), t_in, t_out),
                latency_ms=int((time.perf_counter() - t0) * 1000),
            ),
        }


class AnthropicProviderAdapter(AIProviderAdapter):
    provider_id = "anthropic"

    def is_configured(self) -> bool:
        return bool(get_settings().anthropic_api_key.strip())

    async def health_check(self) -> dict[str, Any]:
        if not self.is_configured():
            return {"provider": self.provider_id, "configured": False, "status": "UNCONFIGURED"}
        return {"provider": self.provider_id, "configured": True, "status": "CONFIGURED"}

    def _build_body(self, req: ProviderGenerateRequest, stream: bool) -> dict[str, Any]:
        messages: list[dict[str, Any]] = [
            {"role": "user" if r == "USER" else "assistant", "content": txt}
            for r, txt in req.history
        ]
        if req.image_parts:
            content: list[dict[str, Any]] = []
            for img in req.image_parts:
                content.append(
                    {
                        "type": "image",
                        "source": {
                            "type": "base64",
                            "media_type": img.mime_type,
                            "data": img.base64_data,
                        },
                    }
                )
            content.append({"type": "text", "text": req.user_prompt})
            messages.append({"role": "user", "content": content})
        else:
            messages.append({"role": "user", "content": req.user_prompt})
        return {
            "model": req.model,
            "max_tokens": req.max_tokens,
            "system": req.system_prompt,
            "messages": messages,
            "stream": stream,
        }

    async def generate(self, req: ProviderGenerateRequest) -> ProviderResponse:
        key = get_settings().anthropic_api_key.strip()
        if not key:
            raise ProviderError("INVALID_API_KEY", "Chưa cấu hình ANTHROPIC_API_KEY.", 503)
        t0 = time.perf_counter()
        try:
            async with httpx.AsyncClient(timeout=req.timeout_seconds) as client:
                res = await client.post(
                    "https://api.anthropic.com/v1/messages",
                    headers={"x-api-key": key, "anthropic-version": "2023-06-01"},
                    json=self._build_body(req, stream=False),
                )
        except httpx.TimeoutException as exc:
            raise ProviderError("PROVIDER_TIMEOUT", "Anthropic quá thời gian.", 504) from exc
        except httpx.HTTPError as exc:
            raise ProviderError("PROVIDER_UNAVAILABLE", "Lỗi kết nối Anthropic.", 502) from exc

        if res.status_code != 200:
            raise _classify_http_status(res.status_code, res.text)
        data = res.json()
        text = "".join(
            str(b.get("text", "")) for b in data.get("content", []) if b.get("type") == "text"
        ).strip()
        usage = data.get("usage", {})
        t_in = int(usage.get("input_tokens", _estimate_tokens(req.user_prompt)))
        t_out = int(usage.get("output_tokens", _estimate_tokens(text)))
        return ProviderResponse(
            text=text,
            provider=self.provider_id,
            model=req.model,
            tokens_in=t_in,
            tokens_out=t_out,
            cost_usd=_estimate_cost(MODEL_BY_ID.get(req.model), t_in, t_out),
            latency_ms=int((time.perf_counter() - t0) * 1000),
        )

    async def stream(self, req: ProviderGenerateRequest) -> AsyncGenerator[dict[str, Any], None]:
        key = get_settings().anthropic_api_key.strip()
        if not key:
            raise ProviderError("INVALID_API_KEY", "Chưa cấu hình ANTHROPIC_API_KEY.", 503)
        t0 = time.perf_counter()
        chunks: list[str] = []
        t_in = _estimate_tokens(req.system_prompt + req.user_prompt)
        t_out = 0
        try:
            async with (
                httpx.AsyncClient(timeout=req.timeout_seconds) as client,
                client.stream(
                    "POST",
                    "https://api.anthropic.com/v1/messages",
                    headers={"x-api-key": key, "anthropic-version": "2023-06-01"},
                    json=self._build_body(req, stream=True),
                ) as resp,
            ):
                if resp.status_code != 200:
                    body = await resp.aread()
                    raise _classify_http_status(resp.status_code, body.decode("utf-8", "ignore"))
                async for line in resp.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    raw = line[5:].strip()
                    if not raw:
                        continue
                    payload = json.loads(raw)
                    if payload.get("type") == "content_block_delta":
                        delta = payload.get("delta", {}).get("text")
                        if delta:
                            chunks.append(delta)
                            yield {"event": "delta", "delta": delta}
                    elif payload.get("type") == "message_delta":
                        t_out = int(payload.get("usage", {}).get("output_tokens", t_out))
        except httpx.TimeoutException as exc:
            raise ProviderError("PROVIDER_TIMEOUT", "Anthropic stream quá thời gian.", 504) from exc
        except httpx.HTTPError as exc:
            raise ProviderError(
                "PROVIDER_UNAVAILABLE", "Mất kết nối stream Anthropic.", 502
            ) from exc

        full_text = "".join(chunks)
        if t_out == 0:
            t_out = _estimate_tokens(full_text)
        yield {
            "event": "usage",
            "response": ProviderResponse(
                text=full_text,
                provider=self.provider_id,
                model=req.model,
                tokens_in=t_in,
                tokens_out=t_out,
                cost_usd=_estimate_cost(MODEL_BY_ID.get(req.model), t_in, t_out),
                latency_ms=int((time.perf_counter() - t0) * 1000),
            ),
        }


class OllamaProviderAdapter(AIProviderAdapter):
    provider_id = "ollama"

    def is_configured(self) -> bool:
        return bool(get_settings().ollama_base_url.strip())

    async def health_check(self) -> dict[str, Any]:
        base = get_settings().ollama_base_url.strip().rstrip("/")
        if not base:
            return {"provider": self.provider_id, "configured": False, "status": "UNCONFIGURED"}
        try:
            async with httpx.AsyncClient(timeout=3.0) as client:
                r = await client.get(f"{base}/api/tags")
            return {
                "provider": self.provider_id,
                "configured": True,
                "status": "HEALTHY" if r.status_code == 200 else "DEGRADED",
            }
        except httpx.HTTPError:
            return {"provider": self.provider_id, "configured": True, "status": "UNREACHABLE"}

    def _build_body(self, req: ProviderGenerateRequest, stream: bool) -> tuple[str, dict[str, Any]]:
        settings = get_settings()
        base = settings.ollama_base_url.strip().rstrip("/")
        msgs = [{"role": "system", "content": req.system_prompt}]
        for r, txt in req.history:
            msgs.append({"role": "user" if r == "USER" else "assistant", "content": txt})
        msgs.append({"role": "user", "content": req.user_prompt})
        return f"{base}/api/chat", {
            "model": settings.ollama_model or "llama3.1",
            "messages": msgs,
            "stream": stream,
        }

    async def generate(self, req: ProviderGenerateRequest) -> ProviderResponse:
        if not self.is_configured():
            raise ProviderError("PROVIDER_UNAVAILABLE", "Chưa cấu hình OLLAMA_BASE_URL.", 503)
        url, body = self._build_body(req, stream=False)
        t0 = time.perf_counter()
        try:
            async with httpx.AsyncClient(timeout=req.timeout_seconds) as client:
                res = await client.post(url, json=body)
        except httpx.HTTPError as exc:
            raise ProviderError("PROVIDER_UNAVAILABLE", "Không kết nối được Ollama.", 502) from exc
        if res.status_code != 200:
            raise _classify_http_status(res.status_code, res.text)
        data = res.json()
        text = str(data.get("message", {}).get("content", "")).strip()
        t_in = int(data.get("prompt_eval_count", _estimate_tokens(req.user_prompt)))
        t_out = int(data.get("eval_count", _estimate_tokens(text)))
        return ProviderResponse(
            text=text,
            provider=self.provider_id,
            model=get_settings().ollama_model or "llama3.1",
            tokens_in=t_in,
            tokens_out=t_out,
            cost_usd=0.0,
            latency_ms=int((time.perf_counter() - t0) * 1000),
        )

    async def stream(self, req: ProviderGenerateRequest) -> AsyncGenerator[dict[str, Any], None]:
        if not self.is_configured():
            raise ProviderError("PROVIDER_UNAVAILABLE", "Chưa cấu hình OLLAMA_BASE_URL.", 503)
        url, body = self._build_body(req, stream=True)
        t0 = time.perf_counter()
        chunks: list[str] = []
        try:
            async with (
                httpx.AsyncClient(timeout=req.timeout_seconds) as client,
                client.stream("POST", url, json=body) as resp,
            ):
                if resp.status_code != 200:
                    err_b = await resp.aread()
                    raise _classify_http_status(resp.status_code, err_b.decode("utf-8", "ignore"))
                async for line in resp.aiter_lines():
                    if not line.strip():
                        continue
                    data = json.loads(line)
                    delta = data.get("message", {}).get("content")
                    if delta:
                        chunks.append(delta)
                        yield {"event": "delta", "delta": delta}
        except httpx.HTTPError as exc:
            raise ProviderError("PROVIDER_UNAVAILABLE", "Mất kết nối stream Ollama.", 502) from exc
        full_text = "".join(chunks)
        yield {
            "event": "usage",
            "response": ProviderResponse(
                text=full_text,
                provider=self.provider_id,
                model=get_settings().ollama_model or "llama3.1",
                tokens_in=_estimate_tokens(req.user_prompt),
                tokens_out=_estimate_tokens(full_text),
                cost_usd=0.0,
                latency_ms=int((time.perf_counter() - t0) * 1000),
            ),
        }


PROVIDER_ADAPTERS: dict[str, AIProviderAdapter] = {
    "vyro_local": VYROLocalProviderAdapter(),
    "gemini": GeminiProviderAdapter(),
    "openai": OpenAIProviderAdapter(),
    "anthropic": AnthropicProviderAdapter(),
    "ollama": OllamaProviderAdapter(),
}


def resolve_default_provider_and_model() -> tuple[str, str]:
    settings = get_settings()
    provider = settings.ai_default_provider or settings.llm_provider
    if provider == "rule_local":
        provider = "vyro_local"
    adapter = PROVIDER_ADAPTERS.get(provider)
    if adapter is None or not adapter.is_configured():
        return "vyro_local", "vyro-assistant-v1"
    model = settings.ai_default_model or settings.llm_default_model
    spec = MODEL_BY_ID.get(model)
    if spec is None or spec.provider != provider:
        first = next((m.id for m in MODEL_CATALOG if m.provider == provider), "vyro-assistant-v1")
        return provider, first
    return provider, model


def list_allowed_models() -> list[dict[str, Any]]:
    default_provider, default_model = resolve_default_provider_and_model()
    out: list[dict[str, Any]] = []
    for spec in MODEL_CATALOG:
        adapter = PROVIDER_ADAPTERS[spec.provider]
        out.append(
            {
                "id": spec.id,
                "provider": spec.provider,
                "display_name": spec.display_name,
                "category": spec.category,
                "supports_vision": spec.supports_vision,
                "supports_video": spec.supports_video,
                "supports_streaming": spec.supports_streaming,
                "max_output_tokens": spec.max_output_tokens,
                "available": adapter.is_configured(),
                "is_default": spec.id == default_model and spec.provider == default_provider,
            }
        )
    return out
