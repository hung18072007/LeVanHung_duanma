# VYRO AI Workflow Engine

## 1. Cấu trúc DAG & Thực thi Đa bước

`TaskPlanner` & `AgentOrchestrator` điều phối từng nhiệm vụ theo đồ thị có hướng không chu trình (DAG) lưu trong `ai_tasks` và `ai_task_steps`:
- **Sequential Dependencies (`depends_on_json`)**: Bước sau tự động nhận dữ liệu từ `task.memory_json` và `step_outputs` của các bước tiên quyết (nếu bước trước `FAILED` hoặc `CANCELED`, bước sau dừng an toàn chứ không chạy với dữ liệu giả).
- **Parallel Groups (`execution_group`)**: Các bước độc lập cùng nhóm (ví dụ `write_caption` & `build_hashtags`, hoặc `parallel_caption` + `parallel_hashtags` + `build_timeline`) được lên lịch theo wave chung.
- **Conditional Steps (`condition_expr`)**: Ví dụ `refine_if_needed` chỉ chạy nếu `ResultEvaluator` chấm điểm kịch bản `< 85/100`; ngược lại đánh dấu `SKIPPED`.
- **Human Approval Checkpoints (`requires_approval`)**: Tạm dừng workflow (`WAITING_APPROVAL`), giữ nguyên toàn bộ trạng thái đã hoàn thành trong PostgreSQL/SQLite.
- **Retry, Cancel & Restart Recovery**: Hỗ trợ `retry_count`, hủy tác vụ qua `/cancel`, và khôi phục an toàn tác vụ đang dở qua `/resume` kết hợp `idempotency_key`.

## 2. Ba Workflow Chuẩn Ban đầu

1. **`ai_content_creation` (Workflow A — Content Creation)**  
   Nghiên cứu RAG -> Ý tưởng -> Kịch bản -> [Song song: Caption + Hashtags] -> Đánh giá chất lượng.
2. **`ai_video_production_planning` (Workflow B — TikTok Video Production)**  
   Nghiên cứu RAG -> Ý tưởng -> Kịch bản -> Chia phân cảnh & shot list -> Content Analyst đánh giá -> Chỉnh sửa có điều kiện -> [Song song: Caption + Hashtags + Timeline Blueprint] -> **Human Approval Checkpoint** -> Tạo thật dự án `EditorProject` trong Video Editor Studio và trả link `/studio/video-editor?projectId=...`.
3. **`ai_content_improvement` (Workflow C — Content Improvement)**  
   Phân tích điểm mạnh/yếu -> [Song song: Viết lại bản hoàn chỉnh + Đề xuất Hook thay thế] -> Định dạng kết quả cuối.
