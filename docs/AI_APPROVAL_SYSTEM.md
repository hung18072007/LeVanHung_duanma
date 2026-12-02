# VYRO AI Human-in-the-Loop Approval System

## 1. Phạm vi Bắt buộc Phê duyệt

Các hành động rủi ro cao, thay đổi dữ liệu công khai hoặc tạo tài nguyên chỉnh sửa tốn tài nguyên đều đi qua `AIApproval`:
- Tạo dự án Video Editor (`create_video_project_draft`)
- Xuất bản bài viết công khai lên Social Feed (`prepare_post_publication`)
- Các hành động đề xuất qua Legacy Agents (`/ai/actions/{id}/confirm`: `PUBLISH_POST`, `SCHEDULE_POST`, `DELETE_POST`, `SEND_MESSAGE`, `UPDATE_PRIVACY`)

## 2. Vòng đời Phê duyệt An toàn

1. Khi bước kế hoạch có `requires_approval=True`, `AgentOrchestrator` tạo bản ghi `ai_approvals` (`status="PENDING"`, `expires_at = now + ai_agent_approval_ttl_minutes`), lưu `action_payload_json` và `impact_scope`, đồng thời đẩy thông báo (`NotificationService`).
2. `ai_tasks.status` chuyển sang `WAITING_APPROVAL` và tạm dừng thực thi.
3. Trên Frontend (`/ai/agents` -> Approval Center), chủ sở hữu xem đầy đủ payload, phạm vi tác động, mức rủi ro (`MEDIUM`/`HIGH`) và thời điểm hết hạn.
4. Khi user bấm **Approve** (`POST /api/v1/ai/approvals/{id}/approve`):
   - Backend xác minh `approval.user_id == current_user.id`, `status == "PENDING"`, và `now <= expires_at`.
   - Đánh dấu `APPROVED`, ghi `AIAgentAuditLog("APPROVAL_GRANTED")`, sau đó tiếp tục thực thi bước đang chờ.
   - Bên trong `ToolExecutor`, `AIApproval` được xác minh lại lần nữa và chuyển thành **`CONSUMED`** (chống sử dụng lại / replay).
5. Khi user bấm **Reject** (`POST /api/v1/ai/approvals/{id}/reject`):
   - Đánh dấu `REJECTED`, bước liên quan chuyển sang `SKIPPED`, toàn bộ nội dung sáng tạo ở các bước trước (ý tưởng, kịch bản, caption, hashtag) vẫn được trả về an toàn mà không tạo tài nguyên đích.

## 3. Ràng buộc Bảo mật

- Agent không bao giờ tự phê duyệt (`APPROVAL_NOT_GRANTED`).
- User khác gọi approve/reject bị từ chối (`403 FORBIDDEN`).
- Yêu cầu quá hạn trả `422 APPROVAL_EXPIRED` và tự động đóng.
