# VYRO AI Agent Registry (`ai_agents`)

## 1. Danh sách 7 Autonomous Agents

1. **`general_assistant`** (`General Assistant Agent`): Phân tích mục tiêu, điều phối tổng hợp, tóm tắt & định dạng. Allowed tools: `summarize_content`, `format_content`, `validate_output`, `calculate_duration`, `search_knowledge`.
2. **`research_agent`** (`Research Agent`): Tra cứu kho tri thức RAG được phân quyền và xu hướng nội bộ, phân biệt rõ nguồn xác minh và suy luận. Allowed tools: `search_knowledge`, `retrieve_document`, `summarize_document`, `summarize_content`, `get_own_posts`.
3. **`creator_agent`** (`Creator Agent`): Tái sử dụng `CreatorAssistantService` (Prompt 09) để tạo ý tưởng, kịch bản, caption, hashtag và viết lại nội dung. Allowed tools: `generate_ideas`, `generate_script`, `generate_caption`, `generate_hashtags`, `rewrite_content`.
4. **`video_production_agent`** (`Video Production Agent`): Lập phân cảnh, shot list, dựng Timeline Blueprint (`ProjectGraphPayload`) và tạo Video Editor Project sau khi được user phê duyệt. Allowed tools: `generate_scene_plan`, `generate_timeline_blueprint`, `validate_video_project`, `list_user_media`, `get_media_metadata`, `get_media_status`, `calculate_duration`, `create_video_project_draft`.
5. **`content_analyst_agent`** (`Content Analyst Agent`): Chấm điểm và góp ý hook 3 giây đầu, cấu trúc kể chuyện (kèm disclaimer không cam kết viral). Allowed tools: `analyze_content`, `validate_output`, `calculate_duration`.
6. **`social_assistant_agent`** (`Social Assistant Agent`): Đọc hồ sơ/bài viết của chính user, tạo bản nháp (`DRAFT`), chuẩn bị xuất bản bài viết (`PUBLISHED` chỉ chạy sau Human Approval). Allowed tools: `get_own_profile`, `get_own_posts`, `create_post_draft`, `prepare_post_publication`.
7. **`knowledge_agent`** (`Knowledge Agent`): Truy xuất tài liệu RAG theo quyền `PUBLIC` / `USER_PRIVATE` / `ADMIN`. Allowed tools: `search_knowledge`, `retrieve_document`, `summarize_document`.

## 2. Quy tắc An toàn Registry

- Mọi Agent đều khai báo `allowed_tools_json` và `permission_scope`; Agent không thể tự mở rộng danh sách tool hay tự nâng cấp quyền.
- Hệ thống giữ nguyên 8 Legacy HITL Agents (`content`, `video`, `caption`, `hashtag`, `creator`, `analytics`, `support`, `moderation`) trên `/ai/agents/{agent_name}/invoke` để tương thích tuyệt đối với `/ai/studio` và Phase 4.
- Quản trị viên có thể bật/tắt (`ACTIVE` / `DISABLED`) hoặc chỉnh timeout từng Agent qua `/admin/ai-agents`.
