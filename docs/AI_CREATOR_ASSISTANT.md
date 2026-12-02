# VYRO AI Creator Assistant (`/ai/creator`)

## 1. Bộ 7 công cụ chuyên biệt cho Creator

| Công cụ | Endpoint | Đầu vào chính | Đầu ra có cấu trúc |
| --- | --- | --- | --- |
| 1. Ý tưởng Video | `POST /api/v1/ai/creator/ideas` | Chủ đề, nền tảng (`tiktok`, `instagram_reels`, `youtube_shorts`, `facebook_reels`), số lượng (1–10) | Danh sách ý tưởng gồm `title`, `hook`, `angle`, `audience`, `duration_sec`, `execution`, `cta` + disclaimer tham khảo |
| 2. Kịch bản Video | `POST /api/v1/ai/creator/scripts` | Chủ đề, lĩnh vực, khán giả, thời lượng (15–180s), phong cách, mục tiêu, ngôn ngữ | Hook, Opening, Main content, danh sách phân cảnh `scenes`, Voice-over, On-screen text, CTA, Caption gợi ý |
| 3. Viết Caption | `POST /api/v1/ai/creator/captions` | Nội dung, thể loại (`short`, `long`, `storytelling`, `promotional`, `educational`, `funny`, `emotional`), tone | Bộ 7 biến thể caption theo từng ngữ cảnh |
| 4. Hashtags | `POST /api/v1/ai/creator/hashtags` | Chủ đề, ngành nghề, đối tượng, nền tảng | 4 nhóm phân tầng: `broad`, `niche`, `topic`, `brand` + disclaimer |
| 5. Lịch Nội dung | `POST /api/v1/ai/creator/calendar` & `GET /api/v1/ai/creator/calendars` | Chủ đề, nền tảng, `7`/`14`/`30` ngày, `save_to_db` | Lịch chi tiết theo ngày (khung giờ, định dạng, hook) lưu vào bảng `ai_content_calendars` |
| 6. Kế hoạch Dựng Video | `POST /api/v1/ai/creator/video-plan` | Concept, thời lượng (10–180s) | Storyboard phân cảnh (`camera_angle`, `visual_direction`, `voice_over`, `subtitle`, `music_suggestion`, `transition`) + `editor_ready_overlays` |
| 7. Viết lại & Tối ưu | `POST /api/v1/ai/creator/rewrite` | Văn bản gốc, mode (`rewrite`, `shorten`, `expand`, `tone`, `translate`, `grammar`, `optimize_title`, `variants`) | `primary_output` + danh sách `variants` |

## 2. Tích hợp trực tiếp với VYRO Ecosystem

- **Đưa vào Đăng bài (`/create`)**: Nút `Đăng bài (/create)` hoặc `Đưa vào /create` ghi caption/hashtags vào `vyro_ai_creator_text_handoff` và chuyển thẳng tới `/create` để điền sẵn trình soạn thảo.
- **Đưa sang Video Editor (`/studio/video-editor`)**: Công cụ Kế hoạch Dựng video xuất `editor_ready_overlays` để chuẩn bị cho quy trình dựng timeline và phụ đề trong VYRO Video Editor Studio.
- Mọi yêu cầu Creator đều đi qua kiểm tra Kill-switch & Quota hằng ngày (`_ensure_ai_available`) và được ghi log vào `ai_usage_logs`.
