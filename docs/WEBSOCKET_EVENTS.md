# VYRO WEBSOCKET PROTOCOL & EVENT SCHEMA (`/ws/v1`)

## 1. Xác thực & Kết nối
Endpoint: `ws://<host>:8000/ws/v1` (production dùng `wss://`).
Hỗ trợ 3 cơ chế xác thực an toàn:
1. **One-time WS Ticket (Khuyến nghị cho trình duyệt):** Lấy vé TTL 30 giây từ `POST /api/v1/auth/ws-ticket` -> kết nối `?ticket=wst_...` (không làm lộ JWT qua URL/access log).
2. **Authorization Header / Query Token:** `Authorization: Bearer <access_token>` hoặc `?token=<access_token>`.
3. **First-frame Handshake Auth:** Gửi `{ "event_type": "auth", "payload": { "ticket" | "token": "..." } }` trong vòng 5 giây đầu sau khi mở kết nối.
- Kết nối không hợp lệ sẽ bị đóng với mã `4001`.
- Mỗi người dùng giới hạn tối đa `WS_MAX_CONNECTIONS_PER_USER` (`5`) kết nối đồng thời (đóng socket cũ nhất mã `4008` nếu vượt ngưỡng).

## 2. Schema sự kiện thống nhất
Mọi frame gửi từ server tuân theo cấu trúc chuẩn:
```json
{
  "event_id": "01a236ca-...",
  "event_type": "message:new",
  "conversation_id": "01a236ca-...",
  "sender_id": "01a236ca-...",
  "payload": { "...": "..." },
  "created_at": "2026-12-02T12:45:00+00:00",
  "type": "message:new",
  "data": { "...": "..." }
}
```
(`type` và `data` được giữ song song làm alias tương thích ngược).

## 3. Danh sách Event được hỗ trợ
| Event Type | Chiều | Ý nghĩa |
|---|---|---|
| `connection:ready` | Server -> Client | Xác nhận kết nối thành công kèm `active_connections` |
| `ping` / `pong` | Bidirectional | Heartbeat giữ kết nối và gia hạn `presence:user:{id}` (TTL 60s) |
| `message:new` | Server -> Members | Tin nhắn mới được lưu DB (đồng bộ cả các tab/thiết bị khác của người gửi) |
| `message:updated` | Server -> Members | Tin nhắn đã được chỉnh sửa |
| `message:deleted` | Server -> Members | Tin nhắn đã bị thu hồi (`unsent_at`) |
| `message:delivered` | Server -> Members | Thiết bị đã nhận tin nhắn |
| `message:read` | Server -> Members | Thành viên đã đọc tin nhắn (đồng bộ cả các thiết bị khác của người đọc) |
| `message:reaction` | Server -> Members | Thêm hoặc gỡ emoji reaction trên tin nhắn |
| `message:typing` | Client <-> Peers | Trạng thái đang nhập (`is_typing: true/false`), chỉ phát nếu người gửi là thành viên active |
| `conversation:created` | Server -> Members | Hội thoại hoặc nhóm mới được tạo |
| `conversation:updated` | Server -> Members | Đổi tên/ảnh nhóm, chuyển quyền, ghim/bỏ ghim tin nhắn |
| `conversation:member_added` | Server -> Members | Thành viên mới được thêm vào nhóm |
| `conversation:member_removed` | Server -> Members + Removed | Thành viên rời nhóm hoặc bị xóa khỏi nhóm |
| `user:online` / `user:offline` | Server -> Peers | Cập nhật trạng thái trực tuyến từ bảng `user_presence` |
| `notification:new` | Server -> Recipient | Thông báo mới theo thời gian thực |
| `notification:sync` | Server -> User | Đồng bộ badge số thông báo chưa đọc giữa các thiết bị |

## 4. Chống trùng lặp & Reconnect
- **Backend (`WebSocketManager`):** Gắn `event_id` duy nhất và giữ bộ nhớ đệm 2.048 event gần nhất mỗi user để tránh gửi lặp giữa Redis Pub/Sub và local socket.
- **Frontend (`VyroWsClient`):** Heartbeat 25s, tự kết nối lại theo exponential backoff (1s -> 2s -> 4s -> tối đa 20s), lọc trùng theo `event_id` (LRU Set 1.024 phần tử) và gọi `refreshBadges()` ngay khi `connected` trở lại.
