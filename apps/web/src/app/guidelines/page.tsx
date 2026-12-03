"use client";

import { BookOpen, Scale, ShieldCheck } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";

import { LoadingState } from "@/components/feedback/States";
import { AppShell } from "@/components/shell/AppShell";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { listCommunityPolicies, type CommunityPolicyItem } from "@/lib/trust-safety-api";

export default function CommunityGuidelinesPage() {
  const [policies, setPolicies] = useState<CommunityPolicyItem[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    void listCommunityPolicies().then((res) => {
      if (res.success && res.data) setPolicies(res.data);
      setLoading(false);
    });
  }, []);

  return (
    <AppShell activeNav="settings">
      <div className="mx-auto max-w-3xl px-4 py-6 space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="font-display text-2xl font-bold flex items-center gap-2">
              <BookOpen className="h-6 w-6 text-brand-pulse" />
              Tiêu chuẩn Cộng đồng VYRO
            </h1>
            <p className="text-xs text-ink-secondary mt-1">
              Bộ quy tắc bảo vệ người dùng, nhà sáng tạo và tính minh bạch trong kiểm duyệt nội dung.
            </p>
          </div>
          <div className="flex gap-2">
            <Link href="/safety/account-status">
              <Button size="sm" variant="secondary">
                <Scale className="h-3.5 w-3.5" /> Trạng thái &amp; Khiếu nại
              </Button>
            </Link>
            <Link href="/settings/safety">
              <Button size="sm" variant="ghost">
                <ShieldCheck className="h-3.5 w-3.5" /> Cài đặt an toàn
              </Button>
            </Link>
          </div>
        </div>

        <section className="rounded-3xl border vyro-border bg-surface p-5 text-xs text-ink-secondary space-y-2">
          <p className="font-semibold text-ink-primary">Nguyên tắc kiểm duyệt công bằng</p>
          <p>
            VYRO kết hợp quy tắc an toàn, đánh giá rủi ro đa tín hiệu và kiểm duyệt viên con người.
            Nội dung mang tính giáo dục, tin tức, cảnh báo lừa đảo hoặc phản biện hợp pháp được
            tôn trọng ngữ cảnh. Mọi hình thức xử phạt nghiêm trọng đều có quyền khiếu nại và do
            kiểm duyệt viên độc lập xem xét lại.
          </p>
        </section>

        {loading ? (
          <LoadingState label="Đang tải tiêu chuẩn cộng đồng..." />
        ) : (
          <div className="space-y-3">
            {policies.map((p) => (
              <article
                key={p.id}
                className="rounded-3xl border vyro-border bg-surface p-5 space-y-2"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h2 className="font-display text-base font-semibold">{p.title}</h2>
                  <div className="flex items-center gap-2">
                    <Badge variant={p.severity_default === "CRITICAL" ? "coral" : "primary"}>
                      {p.severity_default}
                    </Badge>
                    <span className="font-mono text-[11px] text-ink-secondary">
                      {p.policy_code} · {p.version}
                    </span>
                  </div>
                </div>
                <p className="text-xs leading-relaxed text-ink-secondary">{p.description}</p>
              </article>
            ))}
          </div>
        )}
      </div>
    </AppShell>
  );
}
