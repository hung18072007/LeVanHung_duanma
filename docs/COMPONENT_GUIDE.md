# VYRO Reusable Component Guide

## 1. Layout & Shell (`src/components/shell/`, `src/components/common/`)
- `AppShell`: Bố cục 3 cột Desktop (`Sidebar trái` + `Main Stage` + `Right Panel 320px`), `72px rail` + `Drawer` phụ trên Tablet, và Header + `Bottom Nav 5 nút` trên Mobile.
- `ClientProviders`: Bọc `<MotionConfig reducedMotion="user">`, `<ThemeProvider>`, `<ToastProvider>`, `<AuthProvider>`.
- `ThemeToggle`: Nút chuyển đổi giữa Dark Mode (`#09090F`) và Light Mode (`.theme-light`).

## 2. UI Primitives (`src/components/ui/`)
Export tập trung qua `src/components/ui/index.ts`:
- `Button`, `IconButton`: Tích hợp `whileTap` Framer Motion, focus ring và `aria-label`.
- `Input`, `Textarea`: Hỗ trợ `label`, `error`, `hint`, ẩn/hiện mật khẩu và bộ đếm ký tự.
- `Avatar`, `AvatarGroup`: Avatar chữ cái dự phòng / ảnh và trạng thái online.
- `Badge`, `Card`: Nhãn trạng thái và khung card chuẩn `rounded-3xl`.
- `Tabs`: Thanh tab có pill chuyển động `layoutId` Framer Motion và `role="tablist"`.
- `Modal`, `BottomSheet`, `Drawer`, `Dropdown`, `Popover`, `Tooltip`: Hỗ trợ phím `Escape` và `AnimatePresence`.
- `Progress`, `Slider`, `Switch`, `Checkbox`, `RadioGroup`: Nhóm điều khiển form/studio chuẩn a11y.
- `Skeleton`, `FeedCardSkeleton`, `ToastProvider` / `useToast`: Phản hồi trạng thái tải và thông báo nổi.

## 3. Feedback States (`src/components/feedback/States.tsx`)
- `EmptyState`, `ErrorState`, `LoadingState`: Thống nhất trải nghiệm khi dữ liệu rỗng, lỗi API hoặc đang tải.
