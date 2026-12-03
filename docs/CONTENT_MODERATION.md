# VYRO CONTENT MODERATION & AI SAFETY ENGINE

## 1. Pipeline xử lý

```
CONTENT_CREATED → VALIDATION → RULE_CHECK → AI_ANALYSIS → RISK_SCORING → MODERATION_DECISION
```

Các quyết định đầu ra (`ModerationResult.decision`):
- `ALLOW`
- `ALLOW_WITH_LIMITATION` (giảm phân phối / gắn `moderation_status = LIMITED`)
- `NEEDS_REVIEW` (tạo `ModerationTask` cho kiểm duyệt viên con người)
- `REJECT` (chuyển sang hàng đợi giữ nội dung chờ duyệt)
- `REMOVE` (chỉ áp dụng sau quyết định kiểm duyệt hợp lệ)

## 2. Giao diện `ModerationProvider` (`ai_moderation.py`)
Kế thừa `PROVIDER_ADAPTERS`, `MODEL_BY_ID` từ `modules/ai_studio/providers.py` và PII guardrails từ `modules/ai_studio/guardrails.py`:
- `analyze_text()`
- `analyze_image()` (kiểm tra `supports_vision` và kích thước trước khi gọi provider)
- `analyze_video()` (trung thực chỉ phân tích caption + metadata nếu chưa giải mã frame trực tiếp)
- `analyze_audio()` (yêu cầu transcript hợp lệ, không giả lập kết quả)
- `analyze_profile()`
- `analyze_comment()`

## 3. Nguyên tắc an toàn bắt buộc
- **Không fake AI moderation:** Khi không có external AI key (`GEMINI_API_KEY`, `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`), provider adapter không giả danh AI ngoại, đánh dấu `fallback_used = True` và chỉ dùng rule engine + chuyển `NEEDS_REVIEW` khi có tín hiệu nghi ngờ.
- **Tôn trọng ngữ cảnh:** Nội dung chứa từ khóa giáo dục, tin tức, cảnh báo lừa đảo, nghiên cứu được hạ độ tin cậy/mức nghiêm trọng khỏi false positive (`context:EDUCATIONAL_OR_NEWS`).
- **Bảo vệ PII:** Dữ liệu nhạy cảm (email, số điện thoại VN, API key, dãy số dài) bị ẩn bằng `scrub_pii()` trước khi gửi external LLM.
- **Human-in-the-loop:** AI không bao giờ được phép tự động khóa tài khoản (`SUSPEND`/`BAN`) hoặc tự phê duyệt khiếu nại.
