from dataclasses import dataclass

import httpx

from core_shared.config import get_settings


@dataclass(frozen=True, slots=True)
class LLMResult:
    text: str
    provider: str
    model: str
    tokens_in: int
    tokens_out: int
    cost_usd: float


class LLMGateway:
    """Lớp trừu tượng LLM Provider (Gemini / OpenAI / Local Heuristic Fallback)."""

    async def generate(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        history: list[tuple[str, str]] | None = None,
        fallback_text: str,
    ) -> LLMResult:
        settings = get_settings()
        est_in = max(1, (len(system_prompt) + len(user_prompt)) // 4)

        if settings.llm_provider == "gemini" and settings.gemini_api_key:
            try:
                contents = [
                    {"role": "user" if r == "USER" else "model", "parts": [{"text": txt}]}
                    for r, txt in (history or [])
                ]
                contents.append({"role": "user", "parts": [{"text": user_prompt}]})
                url = (
                    f"https://generativelanguage.googleapis.com/v1beta/models/"
                    f"{settings.llm_default_model}:generateContent?key={settings.gemini_api_key}"
                )
                async with httpx.AsyncClient(timeout=20.0) as client:
                    res = await client.post(
                        url,
                        json={
                            "systemInstruction": {"parts": [{"text": system_prompt}]},
                            "contents": contents,
                            "generationConfig": {"maxOutputTokens": 1024, "temperature": 0.6},
                        },
                    )
                if res.status_code == 200:
                    data = res.json()
                    cand = data["candidates"][0]["content"]["parts"][0]["text"]
                    usage = data.get("usageMetadata", {})
                    t_in = int(usage.get("promptTokenCount", est_in))
                    t_out = int(usage.get("candidatesTokenCount", max(1, len(cand) // 4)))
                    return LLMResult(
                        text=cand,
                        provider="gemini",
                        model=settings.llm_default_model,
                        tokens_in=t_in,
                        tokens_out=t_out,
                        cost_usd=round((t_in * 0.0000001) + (t_out * 0.0000004), 6),
                    )
            except Exception:
                pass

        if settings.llm_provider == "openai" and settings.openai_api_key:
            try:
                msgs = [{"role": "system", "content": system_prompt}]
                for r, txt in history or []:
                    msgs.append({"role": "user" if r == "USER" else "assistant", "content": txt})
                msgs.append({"role": "user", "content": user_prompt})
                async with httpx.AsyncClient(timeout=20.0) as client:
                    res = await client.post(
                        "https://api.openai.com/v1/chat/completions",
                        headers={"Authorization": f"Bearer {settings.openai_api_key}"},
                        json={
                            "model": "gpt-4o-mini",
                            "messages": msgs,
                            "max_tokens": 1024,
                        },
                    )
                if res.status_code == 200:
                    data = res.json()
                    text = data["choices"][0]["message"]["content"]
                    usage = data.get("usage", {})
                    t_in = int(usage.get("prompt_tokens", est_in))
                    t_out = int(usage.get("completion_tokens", max(1, len(text) // 4)))
                    return LLMResult(
                        text=text,
                        provider="openai",
                        model="gpt-4o-mini",
                        tokens_in=t_in,
                        tokens_out=t_out,
                        cost_usd=round((t_in * 0.00000015) + (t_out * 0.0000006), 6),
                    )
            except Exception:
                pass

        t_out = max(1, len(fallback_text) // 4)
        return LLMResult(
            text=fallback_text,
            provider="vyro_local",
            model="vyro-heuristic-v1",
            tokens_in=est_in,
            tokens_out=t_out,
            cost_usd=0.0,
        )


llm_gateway = LLMGateway()
