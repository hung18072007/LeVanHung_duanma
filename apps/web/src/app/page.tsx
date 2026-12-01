"use client";

import { motion } from "framer-motion";
import {
  ArrowRight,
  Clapperboard,
  Film,
  ShieldCheck,
  Sparkles,
  Zap,
} from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { BottomSheet } from "@/components/ui/BottomSheet";
import { Button } from "@/components/ui/Button";
import { Input } from "@/components/ui/Input";
import { Modal } from "@/components/ui/Modal";

const PILLARS = [
  {
    icon: Film,
    title: "Feed Video & Hình ảnh Tốc độ cao",
    desc: "Trình phát dọc HLS thích ứng băng thông, carousel ảnh sắc nét và gợi ý nội dung theo thời gian thực.",
    accent: "text-brand-pulse",
  },
  {
    icon: Clapperboard,
    title: "Creative Studio trực tiếp trên PWA",
    desc: "Camera bộ lọc WebGL, Photo Editor không phá hủy và Video Timeline đa đoạn kết hợp Server FFmpeg.",
    accent: "text-brand-coral",
  },
  {
    icon: Sparkles,
    title: "AI Studio & 8 Agent Chuyên biệt",
    desc: "Hỗ trợ viết caption, hashtag, lập kế hoạch đăng bài với cổng xác nhận an toàn Human-in-the-Loop.",
    accent: "text-brand-indigo",
  },
] as const;

export default function LandingPage() {
  const [waitlistOpen, setWaitlistOpen] = useState(false);
  const [sheetOpen, setSheetOpen] = useState(false);
  const [emailInput, setEmailInput] = useState("");

  return (
    <div className="min-h-dvh bg-canvas text-ink-primary relative overflow-hidden">
      {/* Ambient Obsidian Glow */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute -top-40 left-1/2 -translate-x-1/2 h-[420px] w-[760px] rounded-full bg-brand-indigo/15 blur-[130px]"
      />

      {/* Minimal Header */}
      <header className="relative z-10 mx-auto flex max-w-6xl items-center justify-between px-5 py-5">
        <Link href="/" className="flex items-center gap-3">
          <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-brand-indigo to-brand-pulse font-display font-bold text-[#09090D]">
            V
          </span>
          <span className="font-display text-xl font-bold tracking-tight">
            VYRO
          </span>
        </Link>

        <div className="flex items-center gap-2.5">
          <Link href="/feed">
            <Button variant="ghost" size="sm">
              Khám phá Feed
            </Button>
          </Link>
          <Link href="/login">
            <Button variant="secondary" size="sm">
              Đăng nhập
            </Button>
          </Link>
        </div>
      </header>

      {/* Hero Split */}
      <main className="relative z-10 mx-auto max-w-6xl px-5 pt-10 pb-20">
        <div className="grid gap-12 lg:grid-cols-12 lg:items-center">
          <motion.div
            initial={{ opacity: 0, y: 16 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.45 }}
            className="lg:col-span-7"
          >
            <div className="inline-flex items-center gap-2 rounded-full border vyro-border bg-surface px-3.5 py-1.5 text-xs font-medium text-brand-pulse">
              <Zap className="h-3.5 w-3.5" />
              <span>Phase 0 Foundation • Obsidian Studio</span>
            </div>

            <h1 className="mt-6 font-display text-4xl font-bold tracking-tight sm:text-5xl lg:text-6xl leading-[1.1]">
              Quay, Dựng &amp; Lan tỏa{" "}
              <span className="bg-gradient-to-r from-brand-indigo via-brand-coral to-brand-pulse bg-clip-text text-transparent">
                trong một chạm.
              </span>
            </h1>

            <p className="mt-5 max-w-xl text-base text-ink-secondary sm:text-lg leading-relaxed">
              VYRO Social kết hợp tốc độ của video ngắn toàn màn hình, thẩm mỹ
              hình ảnh sắc nét, bộ công cụ chỉnh sửa trực tiếp trên trình duyệt
              và hệ thống AI Agent có kiểm soát.
            </p>

            <div className="mt-8 flex flex-wrap items-center gap-3">
              <Link href="/register">
                <Button size="lg">
                  Bắt đầu ngay
                  <ArrowRight className="h-4 w-4" />
                </Button>
              </Link>
              <Link href="/feed">
                <Button variant="secondary" size="lg">
                  Lướt Bảng tin
                </Button>
              </Link>
              <Button
                variant="ghost"
                size="lg"
                onClick={() => setSheetOpen(true)}
              >
                Kiến trúc
              </Button>
            </div>
          </motion.div>

          {/* Interactive Studio Showcase Card */}
          <motion.div
            initial={{ opacity: 0, scale: 0.97 }}
            animate={{ opacity: 1, scale: 1 }}
            transition={{ duration: 0.5, delay: 0.1 }}
            className="lg:col-span-5"
          >
            <div className="rounded-3xl border vyro-border bg-surface/90 p-5 shadow-2xl backdrop-blur-xl">
              <div className="flex items-center justify-between border-b vyro-border pb-4">
                <div className="flex items-center gap-2.5">
                  <span className="h-2.5 w-2.5 rounded-full bg-brand-pulse" />
                  <span className="font-mono text-xs text-ink-secondary">
                    VYRO_STUDIO_PIPELINE
                  </span>
                </div>
                <span className="rounded-lg bg-brand-indigo/15 px-2.5 py-1 font-mono text-xs text-brand-indigo">
                  HLS + R2
                </span>
              </div>

              <div className="mt-5 space-y-3">
                <div className="rounded-2xl border vyro-border bg-elevated p-4">
                  <div className="flex items-center justify-between text-xs text-ink-secondary">
                    <span>Media Upload Limits</span>
                    <span className="font-mono text-brand-pulse">Config-driven</span>
                  </div>
                  <p className="mt-2 font-mono text-sm text-ink-primary">
                    Video ≤ 250MB • 180s • 1080p
                  </p>
                  <p className="mt-1 font-mono text-xs text-ink-secondary">
                    Ảnh ≤ 20MB • Tối đa 10 ảnh/bài
                  </p>
                </div>

                <div className="rounded-2xl border vyro-border bg-elevated p-4">
                  <div className="flex items-center gap-2 text-xs text-ink-secondary">
                    <ShieldCheck className="h-4 w-4 text-brand-pulse" />
                    <span>AI Agent Guardrail</span>
                  </div>
                  <p className="mt-2 text-sm text-ink-primary">
                    Mọi thao tác đăng bài / xóa bài từ AI đều đi qua cổng xác
                    nhận Human-in-the-Loop.
                  </p>
                </div>
              </div>
            </div>
          </motion.div>
        </div>

        {/* 3 Core Pillars */}
        <section className="mt-20 grid gap-5 md:grid-cols-3">
          {PILLARS.map((item, idx) => {
            const Icon = item.icon;
            return (
              <motion.div
                key={item.title}
                initial={{ opacity: 0, y: 14 }}
                whileInView={{ opacity: 1, y: 0 }}
                viewport={{ once: true }}
                transition={{ duration: 0.35, delay: idx * 0.08 }}
                className="rounded-2xl border vyro-border bg-surface p-6"
              >
                <Icon className={`h-6 w-6 ${item.accent}`} />
                <h2 className="mt-4 font-display text-lg font-semibold">
                  {item.title}
                </h2>
                <p className="mt-2 text-sm text-ink-secondary leading-relaxed">
                  {item.desc}
                </p>
              </motion.div>
            );
          })}
        </section>
      </main>

      {/* Demo Modal from Phase 0 UI Kit */}
      <Modal
        open={waitlistOpen}
        onClose={() => setWaitlistOpen(false)}
        title="Sẵn sàng cho Phase 1"
        description="Hệ thống xác thực (Email OTP & Google OAuth) sẽ được kích hoạt ở Phase 1 ngay sau khi hoàn tất nền tảng Phase 0."
      >
        <div className="space-y-4">
          <Input
            label="Email nhận thông báo (Preview UI Input)"
            type="email"
            placeholder="creator@vyro.social"
            value={emailInput}
            onChange={(e) => setEmailInput(e.target.value)}
            hint="Thành phần Input hỗ trợ validation inline và chế độ ẩn/hiện mật khẩu."
          />
          <div className="flex justify-end gap-2">
            <Button variant="ghost" onClick={() => setWaitlistOpen(false)}>
              Đóng
            </Button>
            <Button onClick={() => setWaitlistOpen(false)}>Đã hiểu</Button>
          </div>
        </div>
      </Modal>

      {/* Demo BottomSheet from Phase 0 UI Kit */}
      <BottomSheet
        open={sheetOpen}
        onClose={() => setSheetOpen(false)}
        title="Kiến trúc Nền tảng Phase 0"
      >
        <ul className="space-y-2.5 text-sm text-ink-secondary">
          <li>• Backend: FastAPI Modular Monolith + SQLAlchemy 2.0 Async + Alembic</li>
          <li>• Database: PostgreSQL 16 (pg_trgm, pgvector) + Redis 7 + ARQ</li>
          <li>• Storage: S3-compatible (MinIO Local / Cloudflare R2 Zero-Egress)</li>
          <li>• Frontend: Next.js App Router + Tailwind + Framer Motion PWA</li>
        </ul>
      </BottomSheet>
    </div>
  );
}
