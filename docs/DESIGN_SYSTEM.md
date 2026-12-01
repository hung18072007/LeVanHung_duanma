# VYRO Design System

Tài liệu mô tả hệ thống thiết kế thống nhất cho `apps/web` tại `vyro-social`.

## 1. Bảng màu & Theme Tokens

Định nghĩa tập trung tại `apps/web/src/app/globals.css` và `apps/web/tailwind.config.ts`. Hỗ trợ chuyển đổi Dark Mode (mặc định) và Light Mode (`.theme-light` qua `ThemeProvider` trong `src/lib/theme-store.tsx`):

| Token | Dark Mode (`:root`) | Light Mode (`.theme-light`) | Công dụng |
| :--- | :--- | :--- | :--- |
| `--vyro-bg-canvas` (`bg-canvas`) | `#09090F` | `#F7F8FC` | Nền trang tổng thể |
| `--vyro-bg-surface` (`bg-surface`) | `#12121C` | `#FFFFFF` | Card, Sidebar, Header |
| `--vyro-bg-elevated` (`bg-elevated`) | `#1B1B29` | `#EEF0F7` | Input, Modal, Item nổi |
| `--vyro-text-primary` (`text-ink-primary`) | `#FFFFFF` | `#11131A` | Tiêu đề, văn bản chính |
| `--vyro-text-secondary` (`text-ink-secondary`) | `#A1A1AA` | `#525866` | Nhãn phụ, metadata |
| `brand.indigo` | `#8B5CF6` | `#8B5CF6` | Màu nhấn chính (Primary) |
| `brand.pulse` | `#22D3EE` | `#22D3EE` | Màu nhấn công nghệ / AI |
| `brand.coral` | `#FF5C7C` | `#FF5C7C` | Cảnh báo, tim/xu hướng |

## 2. Typography

Cấu hình qua `next/font/google` trong `src/app/layout.tsx` hỗ trợ đầy đủ tiếng Việt:
- `--font-display`: `Plus Jakarta Sans` (Tiêu đề, Branding)
- `--font-sans`: `Inter` (Nội dung chính, Form, Điều hướng)
- `--font-mono`: `JetBrains Mono` (Số liệu, Token, Config, Trạng thái)

## 3. Motion & Accessibility

- Bọc toàn ứng dụng trong `<MotionConfig reducedMotion="user">` (`ClientProviders.tsx`).
- CSS `globals.css` có `@media (prefers-reduced-motion: reduce)` vô hiệu hóa transition/animation kéo dài khi người dùng bật giảm chuyển động.
- Hỗ trợ phím `Escape`, focus ring `ring-brand-indigo/70`, thuộc tính `role="dialog"`, `role="tablist"`, `role="switch"`, `aria-label` và `safe-bottom` cho thiết bị có thanh home indicator.
