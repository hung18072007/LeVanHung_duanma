"use client";

import { motion } from "framer-motion";
import {
  ArrowRight,
  BadgeDollarSign,
  Bot,
  Camera,
  Clapperboard,
  Film,
  MessageCircle,
  ShieldCheck,
  Sparkles,
  Users,
  Zap,
} from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { ThemeToggle } from "@/components/common/ThemeToggle";
import { Badge, Card } from "@/components/ui/Badge";
import { BottomSheet } from "@/components/ui/BottomSheet";
import { Button } from "@/components/ui/Button";

const ECOSYSTEM_MODULES = [
  {
    icon: Film,
    title: "Video Ngắn & Carousel Sắc nét",
    desc: "Trình phát dọc HLS thích ứng băng thông, chuyển cảnh mượt 60fps và album ảnh nhiều khung hình.",
    href: "/feed",
    badge: "Social Feed",
  },
  {
    icon: Camera,
    title: "Camera & Bộ lọc WebGL Realtime",
    desc: "Quay nhiều phân đoạn, tùy chỉnh tỷ lệ 9:16/1:1/16:9, bộ lọc điện ảnh và lưu nháp ngoại tuyến.",
    href: "/camera",
    badge: "Camera Pro",
  },
  {
    icon: Clapperboard,
    title: "Video & Photo Studio Đa lớp",
    desc: "Timeline nhiều track, cắt ghép tốc độ 0.5x–2x, thêm nhạc, văn bản và xuất bản tức thì.",
    href: "/studio/video-editor",
    badge: "Creative Studio",
  },
  {
    icon: Bot,
    title: "AI Studio & 8 Agent Chuyên biệt",
    desc: "Chatbot RAG tra cứu tài liệu, 8 Agent sáng tạo & phân tích cùng cổng xác nhận an toàn HITL.",
    href: "/ai/studio",
    badge: "AI Co-Creator",
  },
  {
    icon: MessageCircle,
    title: "Nhắn tin Realtime & Thông báo",
    desc: "Trò chuyện 1-1 và nhóm qua WebSocket, hiển thị đang nhập, đã xem và chia sẻ bài viết.",
    href: "/messages",
    badge: "Messenger",
  },
  {
    icon: BadgeDollarSign,
    title: "Kinh tế Sáng tạo & Ví Creator",
    desc: "Thống kê lượt xem hợp lệ theo ngày, nhận quà tặng ảo, hội viên và Social Commerce.",
    href: "/creator",
    badge: "Creator Hub",
  },
] as const;

export default function LandingPage() {
  const [archOpen, setArchOpen] = useState(false);

  return (
    <div className="min-h-dvh bg-canvas text-ink-primary relative overflow-x-clip">
      <div
        aria-hidden="true"
        className="pointer-events-none absolute -top-40 left-1/2 -translate-x-1/2 h-[420px] w-[760px] rounded-full bg-brand-indigo/15 blur-[130px]"
      />

      {/* Header */}
      <header className="relative z-10 mx-auto flex max-w-6xl items-center justify-between px-5 py-5">
        <Link href="/" className="flex items-center gap-3">
          <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-brand-indigo to-brand-pulse font-display font-bold text-[#09090F]">
            V
          </span>
          <span className="font-display text-xl font-bold tracking-tight">VYRO</span>
        </Link>

        <nav className="hidden md:flex items-center gap-5 text-sm text-ink-secondary">
          <Link href="/feed" className="hover:text-ink-primary transition-colors">
            Bảng tin
          </Link>
          <Link href="/explore" className="hover:text-ink-primary transition-colors">
            Khám phá
          </Link>
          <Link href="/studio/video" className="hover:text-ink-primary transition-colors">
            Studio
          </Link>
          <Link href="/ai/studio" className="hover:text-ink-primary transition-colors">
            AI Studio
          </Link>
          <Link href="/creator" className="hover:text-ink-primary transition-colors">
            Creator
          </Link>
        </nav>

        <div className="flex items-center gap-2">
          <ThemeToggle compact />
          <Link href="/login">
            <Button variant="secondary" size="sm">
              Đăng nhập
            </Button>
          </Link>
        </div>
      </header>

      <main className="relative z-10 mx-auto max-w-6xl px-5 pb-20 space-y-20">
        {/* 1. Hero Section */}
        <section className="pt-8 grid gap-12 lg:grid-cols-12 lg:items-center">
          <motion.div
            initial={{ opacity: 0, y: 16 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.4 }}
            className="lg:col-span-7"
          >
            <Badge variant="cyan">
              <Zap className="h-3.5 w-3.5" /> VYRO Social Ecosystem
            </Badge>

            <h1 className="mt-5 font-display text-4xl font-bold tracking-tight sm:text-5xl lg:text-6xl leading-[1.1]">
              Quay, Dựng &amp; Lan tỏa{" "}
              <span className="bg-gradient-to-r from-brand-indigo via-brand-pulse to-brand-coral bg-clip-text text-transparent">
                trên một nền tảng duy nhất.
              </span>
            </h1>

            <p className="mt-5 max-w-xl text-base text-ink-secondary sm:text-lg leading-relaxed">
              VYRO kết hợp trải nghiệm video dọc mượt mà, bộ công cụ Camera &amp; Video Studio trực
              tiếp trên trình duyệt, trợ lý AI đa Agent và hệ sinh thái doanh thu minh bạch cho nhà
              sáng tạo.
            </p>

            <div className="mt-8 flex flex-wrap items-center gap-3">
              <Link href="/register">
                <Button size="lg">
                  Bắt đầu ngay <ArrowRight className="h-4 w-4" />
                </Button>
              </Link>
              <Link href="/explore">
                <Button variant="secondary" size="lg">
                  Khám phá ngay
                </Button>
              </Link>
              <Button variant="ghost" size="lg" onClick={() => setArchOpen(true)}>
                Kiến trúc hệ thống
              </Button>
            </div>
          </motion.div>

          <motion.div
            initial={{ opacity: 0, scale: 0.97 }}
            animate={{ opacity: 1, scale: 1 }}
            transition={{ duration: 0.45, delay: 0.08 }}
            className="lg:col-span-5"
          >
            <div className="rounded-3xl border vyro-border bg-surface/90 p-5 shadow-2xl space-y-3">
              <div className="flex items-center justify-between border-b vyro-border pb-3">
                <span className="font-mono text-xs text-brand-pulse">VYRO_ECOSYSTEM_STATUS</span>
                <Badge variant="primary">Phase 0–6 Ready</Badge>
              </div>
              <div className="rounded-2xl border vyro-border bg-elevated p-4 space-y-1">
                <p className="text-xs text-ink-secondary">Video &amp; Media Pipeline</p>
                <p className="font-mono text-sm font-semibold">HLS Adaptive • Chunk Resume • R2</p>
              </div>
              <div className="rounded-2xl border vyro-border bg-elevated p-4 space-y-1">
                <p className="text-xs text-ink-secondary flex items-center gap-1.5">
                  <ShieldCheck className="h-3.5 w-3.5 text-brand-pulse" /> AI Safety Guardrails
                </p>
                <p className="text-xs text-ink-primary">
                  PII Scrubber, Tool Allowlist &amp; Human-in-the-Loop xác nhận hành động.
                </p>
              </div>
              <div className="rounded-2xl border vyro-border bg-elevated p-4 space-y-1">
                <p className="text-xs text-ink-secondary">Creator Economy &amp; Commerce</p>
                <p className="font-mono text-xs text-amber-300">
                  Ledger bất biến • Quà tặng • Affiliate 10%
                </p>
              </div>
            </div>
          </motion.div>
        </section>

        {/* 2. Giới thiệu nền tảng & 6 trụ cột sản phẩm (Video, AI Studio, Camera, Creator, Community) */}
        <section className="space-y-6">
          <div className="max-w-2xl">
            <Badge variant="primary">Hệ sinh thái khép kín</Badge>
            <h2 className="mt-3 font-display text-2xl sm:text-3xl font-bold">
              Từ ý tưởng thô đến nội dung triệu lượt xem
            </h2>
            <p className="mt-2 text-sm text-ink-secondary">
              Mọi công đoạn sáng tạo, cộng tác cùng AI, xuất bản và tương tác cộng đồng đều liền mạch
              trên cả Desktop lẫn thiết bị di động.
            </p>
          </div>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {ECOSYSTEM_MODULES.map((mod) => {
              const Icon = mod.icon;
              return (
                <Link key={mod.title} href={mod.href} className="group block">
                  <Card className="h-full transition-colors group-hover:border-brand-indigo/60 space-y-3">
                    <div className="flex items-center justify-between">
                      <Icon className="h-6 w-6 text-brand-pulse" />
                      <Badge>{mod.badge}</Badge>
                    </div>
                    <h3 className="font-display text-lg font-semibold group-hover:text-brand-pulse transition-colors">
                      {mod.title}
                    </h3>
                    <p className="text-sm text-ink-secondary leading-relaxed">{mod.desc}</p>
                  </Card>
                </Link>
              );
            })}
          </div>
        </section>

        {/* 3–7. Video Experience, AI Creative Studio, Camera, Creator & Social Highlights */}
        <section className="grid gap-5 md:grid-cols-2">
          <Card className="space-y-3">
            <div className="flex items-center gap-2 text-brand-pulse text-xs font-mono">
              <Sparkles className="h-4 w-4" /> AI CREATIVE STUDIO
            </div>
            <h3 className="font-display text-xl font-bold">
              8 Agent chuyên biệt &amp; Cổng kiểm duyệt HITL
            </h3>
            <p className="text-sm text-ink-secondary leading-relaxed">
              Viết kịch bản video ngắn, gợi ý caption theo nhiều sắc thái, tra cứu tài liệu VYRO bằng
              RAG và phân tích số liệu kênh thật của chính bạn.
            </p>
            <Link href="/ai/studio" className="inline-flex">
              <Button size="sm" variant="secondary">
                Mở AI Studio
              </Button>
            </Link>
          </Card>

          <Card className="space-y-3">
            <div className="flex items-center gap-2 text-brand-coral text-xs font-mono">
              <Users className="h-4 w-4" /> SOCIAL COMMUNITY &amp; CREATOR
            </div>
            <h3 className="font-display text-xl font-bold">
              Kết nối thời gian thực &amp; Doanh thu minh bạch
            </h3>
            <p className="text-sm text-ink-secondary leading-relaxed">
              Nhắn tin nhóm WebSocket độ trễ thấp, đề xuất nội dung Two-Tower cá nhân hóa và sổ cái
              ví Creator bảo vệ từng giao dịch bằng Idempotency-Key.
            </p>
            <Link href="/creator" className="inline-flex">
              <Button size="sm" variant="secondary">
                Xem Creator Hub
              </Button>
            </Link>
          </Card>
        </section>

        {/* 8. CTA Đăng ký */}
        <section className="rounded-3xl border border-brand-indigo/40 bg-gradient-to-r from-brand-indigo/20 via-surface to-brand-pulse/15 p-8 sm:p-10 text-center space-y-4">
          <h2 className="font-display text-2xl sm:text-3xl font-bold">
            Sẵn sàng sáng tạo cùng VYRO?
          </h2>
          <p className="mx-auto max-w-xl text-sm text-ink-secondary">
            Tạo tài khoản miễn phí để mở khóa Camera Studio, Video Editor, AI Chatbot RAG và bảng
            điều khiển Creator ngay hôm nay.
          </p>
          <div className="flex flex-wrap justify-center gap-3 pt-2">
            <Link href="/register">
              <Button size="lg">Tạo tài khoản miễn phí</Button>
            </Link>
            <Link href="/feed">
              <Button size="lg" variant="secondary">
                Trải nghiệm Bảng tin
              </Button>
            </Link>
          </div>
        </section>
      </main>

      {/* 9. Footer */}
      <footer className="border-t vyro-border bg-surface/60 py-8 px-5">
        <div className="mx-auto max-w-6xl flex flex-wrap items-center justify-between gap-4 text-xs text-ink-secondary">
          <div className="flex items-center gap-2">
            <span className="font-display font-bold text-ink-primary">VYRO Social Ecosystem</span>
            <span>• Modular Monolith PWA</span>
          </div>
          <div className="flex flex-wrap gap-4">
            <Link href="/feed" className="hover:text-ink-primary">
              Bảng tin
            </Link>
            <Link href="/explore" className="hover:text-ink-primary">
              Khám phá
            </Link>
            <Link href="/ai/chat" className="hover:text-ink-primary">
              AI Chatbot
            </Link>
            <Link href="/settings" className="hover:text-ink-primary">
              Quyền riêng tư
            </Link>
          </div>
        </div>
      </footer>

      <BottomSheet
        open={archOpen}
        onClose={() => setArchOpen(false)}
        title="Kiến trúc Kỹ thuật VYRO Ecosystem"
      >
        <ul className="space-y-2.5 text-sm text-ink-secondary">
          <li>• Backend: FastAPI Modular Monolith + SQLAlchemy 2.0 Async + Alembic (7 revisions)</li>
          <li>• Database &amp; Queue: PostgreSQL 16 + Redis 7 + ARQ Workers</li>
          <li>• Object Storage: S3-compatible (MinIO / Cloudflare R2 Quarantine &amp; Public)</li>
          <li>• Frontend: Next.js 15 App Router + Tailwind CSS + Framer Motion PWA</li>
        </ul>
      </BottomSheet>
    </div>
  );
}
