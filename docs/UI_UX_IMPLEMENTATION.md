# VYRO UI/UX Implementation Notes

## 1. Kiến trúc Frontend thực tế
- **Framework:** Next.js 15 App Router, React 19, TypeScript (`strict`).
- **Styling & Motion:** Tailwind CSS 3 + CSS Variables (`globals.css`) + Framer Motion (`MotionConfig reducedMotion="user"`).
- **API & Realtime Layer:** Tập trung toàn bộ qua `src/lib/api-client.ts` (`apiFetch` tự làm mới Access Token khi `401`) và `src/lib/ws-client.ts` (Exponential Reconnect + Heartbeat).

## 2. Responsive Breakpoints đã thiết kế
- **Mobile (`360px` / `390px` / `430px`):** `overflow-x: clip`, Header gọn, `Bottom Nav 5 nút` + `safe-area-inset-bottom`, Drawer/BottomSheet đầy màn hình.
- **Tablet (`768px`):** Sidebar thu gọn `72px` rail, nút mở `Drawer` thông tin phải, lưới 2–3 cột.
- **Desktop (`1366px` / `1440px` / `1920px`):** Layout 3 cột đầy đủ (`Left Sidebar 240px` + `Main` + `Right Panel 320px`), bảng quản trị/studio đa cột.

## 3. Lệnh kiểm tra & chạy Frontend (Windows PowerShell)
```powershell
cd "d:\Dữ Liệu C\Untitled\vyro-social\apps\web"
npm run typecheck
npm run lint
npm run build
npm run dev -- --hostname 127.0.0.1 --port 3000
```
