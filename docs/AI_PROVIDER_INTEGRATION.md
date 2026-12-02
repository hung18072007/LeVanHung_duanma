# VYRO AI Provider Integration

## 1. Đa nhà cung cấp qua `AIProviderAdapter`

Mọi lời gọi AI trong `apps/api/src/modules/ai_studio/providers.py` đi qua chuẩn giao tiếp thống nhất `AIProviderAdapter` gồm:
- `is_configured() -> bool`
- `health_check() -> dict[str, Any]`
- `generate(req: ProviderGenerateRequest) -> ProviderResponse`
- `stream(req: ProviderGenerateRequest) -> AsyncGenerator[dict[str, Any], None]`

### Các Provider được hỗ trợ:
1. **`vyro_local`** (Mặc định khi chưa cấu hình API key bên ngoài): Trả lời dựa trên tri thức RAG nội bộ, lịch sử hội thoại và khung cấu trúc Creator chuẩn, đồng thời phát luồng SSE từng từ.
2. **`gemini`**: Google Gemini API (`generateContent` & `streamGenerateContent?alt=sse`), hỗ trợ text & hình ảnh (`inline_data` base64). Yêu cầu `GEMINI_API_KEY`.
3. **`openai`**: OpenAI Chat Completions API (`/v1/chat/completions` với `stream_options.include_usage=True`), hỗ trợ text & Vision URL base64. Yêu cầu `OPENAI_API_KEY`.
4. **`anthropic`**: Anthropic Messages API (`/v1/messages` với `x-api-key` & `anthropic-version: 2023-06-01`), hỗ trợ text & image blocks. Yêu cầu `ANTHROPIC_API_KEY`.
5. **`ollama`**: Local LLM tự host qua `OLLAMA_BASE_URL` và `OLLAMA_MODEL`.

## 2. Model Allowlist (`MODEL_CATALOG`)

Server chỉ chấp nhận model nằm trong `MODEL_CATALOG`:
- `vyro-assistant-v1` (`vyro_local`)
- `gemini-2.0-flash`, `gemini-2.5-pro` (`gemini`)
- `gpt-4o-mini`, `gpt-4o` (`openai`)
- `claude-3-5-sonnet-latest` (`anthropic`)
- `llama3.1` (`ollama`)

Nếu client gửi model không nằm trong catalog, `LLMGateway.resolve_validated_model` trả lỗi `422 MODEL_NOT_ALLOWED`. Nếu chọn model bên thứ ba nhưng máy chủ chưa cấu hình API key, API trả lỗi `422 PROVIDER_UNCONFIGURED` (không giả lập dữ liệu OpenAI/Gemini giả).

## 3. Phân loại lỗi Provider (`_classify_http_status`)

- `401` / `403` -> `INVALID_API_KEY` (HTTP 503)
- `429` -> `PROVIDER_RATE_LIMITED` (HTTP 429)
- Timeout (`httpx.TimeoutException`) -> `PROVIDER_TIMEOUT` (HTTP 504)
- Lỗi kết nối / `>= 500` -> `PROVIDER_UNAVAILABLE` (HTTP 502)

## 4. Cấu hình Biến môi trường (`.env`)

Tất cả API key **chỉ nằm ở backend**, tuyệt đối không đặt trong `NEXT_PUBLIC_*`:
- `AI_DEFAULT_PROVIDER=vyro_local`
- `AI_DEFAULT_MODEL=vyro-assistant-v1`
- `AI_MAX_OUTPUT_TOKENS=1200`
- `AI_REQUEST_TIMEOUT=30`
- `AI_MAX_CONCURRENT_REQUESTS=3`
- `AI_DAILY_USER_LIMIT=50`
- `AI_MONTHLY_BUDGET_LIMIT=25.0`
- `GEMINI_API_KEY=`
- `OPENAI_API_KEY=`
- `ANTHROPIC_API_KEY=`
- `OLLAMA_BASE_URL=`
- `OLLAMA_MODEL=llama3.1`
