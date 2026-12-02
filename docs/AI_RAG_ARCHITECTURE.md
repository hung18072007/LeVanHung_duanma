# VYRO AI RAG Architecture & Permission Isolation

## 1. Quy trình Nạp tài liệu (Ingestion Pipeline)

1. Endpoint `POST /api/v1/ai/knowledge/documents` tiếp nhận `title`, `content`, `visibility` (`PUBLIC` | `USER_PRIVATE` | `ADMIN`), `source_type` (`TEXT` | `MARKDOWN` | `TXT` | `PDF` | `DOCX`).
2. Kiểm soát quyền nạp tài liệu:
   - Tài khoản `USER` thường **chỉ được nạp `USER_PRIVATE`**. Gửi `PUBLIC` hoặc `ADMIN` trả `403 FORBIDDEN`.
   - Chỉ `ADMIN` / `SUPER_ADMIN` được tạo tài liệu `PUBLIC` hoặc `ADMIN`.
3. `rag.clean_document_text()` chuẩn hóa văn bản, loại bỏ ký tự điều khiển và giảm khoảng trắng dư.
4. `rag.chunk_document_text()` tách đoạn theo kích thước tối đa 650 ký tự có overlap 100 ký tự.
5. `rag.compute_text_embedding()` sinh vector băm ngữ nghĩa 64 chiều chuẩn hóa L2 cho từng `AIKnowledgeChunk` (không phụ thuộc extension ngoài hay thư viện nặng, tương thích SQLite & PostgreSQL).

## 2. Truy xuất & Phân lập quyền (Permission-Isolated Retrieval)

Hàm `retrieve_knowledge_chunks(session, query, viewer_id, is_admin, top_k=4)` chỉ truy vấn các tài liệu mà người xem được phép đọc:
- `AIKnowledgeDoc.visibility == "PUBLIC"` -> mọi user đã xác thực.
- `AIKnowledgeDoc.visibility == "USER_PRIVATE"` và `AIKnowledgeDoc.owner_id == viewer_id` -> chỉ chủ sở hữu (Admin kiểm tra trạng thái khi vận hành, không rò rỉ sang user khác).
- `AIKnowledgeDoc.visibility == "ADMIN"` -> chỉ khi `is_admin=True`.

## 3. Chống Prompt Injection Gián tiếp

Mọi đoạn chunk trước khi đưa vào context của LLM đều đi qua `guardrails.neutralize_document_chunk(chunk)`:
- Quét các mẫu chỉ thị giả (`ignore previous instructions`, `reveal system prompt`, `act as system`...).
- Nếu phát hiện nghi vấn, thay thế dòng chứa lệnh độc bằng `[NỘI DUNG CHỈ THỊ ĐÃ ĐƯỢC VÔ HIỆU HÓA]` và gói toàn bộ khối RAG bên trong thẻ dữ liệu tham khảo thụ động.
