# VYRO AI Security, Privacy & Guardrails

## 1. Bảo vệ API Keys & Model Allowlist

- Toàn bộ `GEMINI_API_KEY`, `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `OLLAMA_BASE_URL` được đọc từ Pydantic `Settings` ở backend; tuyệt đối không trả về client hay bundle qua `NEXT_PUBLIC_*`.
- `LLMGateway.resolve_validated_model()` kiểm tra model phải tồn tại trong `MODEL_CATALOG` và provider phải `is_configured() == True`.

## 2. Làm sạch PII & Chống Prompt Injection

- **PII Scrubbing (`guardrails.scrub_pii`)**: Tự động che email (`[EMAIL_REDACTED]`), số điện thoại (`[PHONE_REDACTED]`), và token dạng khóa bí mật (`[SECRET_REDACTED]`) trước khi lưu message user và trước khi gửi prompt sang provider.
- **Prompt Injection Defense (`detect_prompt_injection`)**: Từ chối các câu lệnh cố ghi đè system prompt hoặc trích xuất bí mật hệ thống; ghi dấu `structured_data["guardrail_blocked"] = True`.

## 3. Consent-Based User Memory & Privacy

- Kiểm tra cài đặt `UserPrivacySettings.allow_ai_memory` của từng tài khoản. Khi user tắt `allow_ai_memory`, hệ thống không nạp bảng `ai_user_memories` vào context và gắn `memory_enabled = False` / `memory_used = False`.
- Mỗi bản ghi trong `ai_user_memories` yêu cầu `consented=True`; người dùng xem/sửa/xóa toàn bộ tại `/ai` hoặc `GET/POST/DELETE /api/v1/ai/memories`.

## 4. Kiểm soát Truy cập & RBAC (Anti-IDOR + HITL)

- Mọi thao tác trên `AIThread`, `AIMessage`, `AIKnowledgeDoc` (`USER_PRIVATE`), `AIUserMemory`, `AIContentCalendar` đều kiểm tra `owner_id / user_id == current_user.id`.
- Các Agent nhạy cảm (`analytics`, `moderation`, `support`) giữ nguyên ràng buộc role (`ADMIN`, `MODERATOR`, `SUPER_ADMIN`).
- Mọi hành động thay đổi dữ liệu bài đăng qua Agent đều yêu cầu xác nhận **Human-in-the-Loop (HITL)** tại `/ai/actions/{id}/confirm`.

## 5. Bảo vệ Tải & Giới hạn Đồng thời

- Kiểm tra Admin Kill-switch (`SystemConfig["ai.enabled"]`) trả `503 AI_DISABLED` ngay cả với Creator Assistant & Streaming.
- Chặn spam đồng thời bằng bộ đếm `_ACTIVE_USER_REQUESTS` (`AI_MAX_CONCURRENT_REQUESTS`, mặc định 3 luồng đồng thời/user).
