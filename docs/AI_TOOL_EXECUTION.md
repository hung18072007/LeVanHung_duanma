# VYRO AI Controlled Tool Execution (`ToolExecutor`)

## 1. Hợp đồng Thực thi Tool 8 Bước

Mọi hành động AI Agent tác động vào dữ liệu đều đi qua `ToolExecutor.execute_tool()`:

1. **Allowlist & Agent Scope Check**: Xác minh tool tồn tại trong `TOOL_CATALOG` và nằm trong `agent.allowed_tools`.
2. **DB Enablement Check**: Từ chối (`403 TOOL_DISABLED`) nếu Admin đã tắt tool trong `ai_tools`.
3. **Dangerous Payload Blocking (`security.py`)**: Chặn từ chối SQL injection, shell/Python code execution, path traversal và SSRF IP private/loopback.
4. **RBAC Verification (`check_user_tool_permission`)**: Kiểm tra quyền của user hiện tại (ví dụ `post:create` đối với `create_post_draft` / `create_video_project_draft`).
5. **Backend Approval Enforcement**: Nếu `requires_approval=True`, bắt buộc phải có `AIApproval` hợp lệ thuộc `(task_id, step_id, user_id)` đang ở trạng thái `APPROVED` và chưa hết hạn; chuyển ngay sang `CONSUMED` trước khi chạy để chống replay.
6. **Idempotency Guard (`ai_tool_executions`)**: Dùng khóa tất định `agent:{task_id}:{step_key}` — nếu bước đã chạy `SUCCESS` trước đó (do retry hoặc worker restart), trả lại kết quả đã lưu mà không tạo trùng `Post` hay `EditorProject`.
7. **Real Service Execution**: Gọi trực tiếp `CreatorAssistantService`, `MediaPipelineService`, `StudioService`, `SocialFeedService`, `SocialFeedFacade`, `rag.retrieve_knowledge_chunks`, `UsersAuth`.
8. **Audit Logging**: Ghi nhận thời gian chạy, trạng thái và metadata vào `ai_agent_audit_logs`.

## 2. Danh mục 24 Tools theo Nhóm

- **AI Tools**: `generate_ideas`, `generate_script`, `generate_caption`, `generate_hashtags`, `rewrite_content`, `summarize_content`, `analyze_content`
- **Media Tools**: `list_user_media`, `get_media_metadata`, `get_media_status`, `create_video_project_draft` (Approval required)
- **Video Tools**: `generate_scene_plan`, `generate_timeline_blueprint`, `validate_video_project`
- **Social Tools**: `get_own_profile`, `get_own_posts`, `create_post_draft`, `prepare_post_publication` (Approval required)
- **Knowledge Tools**: `search_knowledge`, `retrieve_document`, `summarize_document`
- **Utility Tools**: `calculate_duration`, `format_content`, `validate_output`
