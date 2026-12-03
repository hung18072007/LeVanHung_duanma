"use client";

import { Flag, ShieldAlert } from "lucide-react";
import { useState } from "react";

import { Button } from "@/components/ui/Button";
import { Modal } from "@/components/ui/Modal";
import { useToast } from "@/components/ui/Toast";
import {
  REPORT_CATEGORIES,
  submitSafetyReport,
  type ReportCategory,
  type ReportTargetType,
} from "@/lib/trust-safety-api";

export interface ReportModalProps {
  open: boolean;
  onClose: () => void;
  targetType: ReportTargetType;
  targetId: string;
  targetLabel?: string;
  onSubmitted?: (reportId: string) => void;
}

export function ReportModal({
  open,
  onClose,
  targetType,
  targetId,
  targetLabel,
  onSubmitted,
}: ReportModalProps) {
  const { pushToast } = useToast();
  const [category, setCategory] = useState<ReportCategory>("SPAM");
  const [description, setDescription] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    setError(null);
    const res = await submitSafetyReport({
      target_type: targetType,
      target_id: targetId,
      category,
      description: description.trim() || undefined,
    });
    setSubmitting(false);
    if (!res.success || !res.data) {
      setError(res.error?.message || "Không thể gửi báo cáo. Vui lòng thử lại.");
      return;
    }
    pushToast("Đã gửi báo cáo tới đội ngũ Trust & Safety VYRO.", "success");
    onSubmitted?.(res.data.id);
    setDescription("");
    onClose();
  };

  return (
    <Modal
      open={open}
      onClose={onClose}
      title={targetType === "USER" ? "Báo cáo tài khoản" : "Báo cáo nội dung vi phạm"}
      description={
        targetLabel
          ? `Đối tượng: ${targetLabel}. Danh tính người báo cáo được bảo mật nội bộ.`
          : "Danh tính của bạn được giữ bí mật trước tài khoản bị báo cáo."
      }
      className="max-w-lg"
    >
      <form onSubmit={handleSubmit} className="space-y-4">
        <div className="space-y-2">
          <label className="block text-xs font-medium text-ink-secondary">
            Chọn lý do báo cáo
          </label>
          <div className="grid max-h-56 grid-cols-1 gap-1.5 overflow-y-auto pr-1 sm:grid-cols-2">
            {REPORT_CATEGORIES.map((item) => {
              const selected = category === item.value;
              return (
                <button
                  key={item.value}
                  type="button"
                  onClick={() => setCategory(item.value)}
                  className={`rounded-xl border px-3 py-2 text-left transition-colors ${
                    selected
                      ? "border-brand-coral bg-brand-coral/15 text-ink-primary"
                      : "vyro-border bg-surface text-ink-secondary hover:bg-white/5"
                  }`}
                >
                  <p className="text-xs font-semibold">{item.label}</p>
                  <p className="text-[11px] opacity-80 line-clamp-1">{item.hint}</p>
                </button>
              );
            })}
          </div>
        </div>

        <div className="space-y-1.5">
          <label htmlFor="report-desc" className="block text-xs font-medium text-ink-secondary">
            Mô tả bổ sung (không bắt buộc)
          </label>
          <textarea
            id="report-desc"
            rows={3}
            maxLength={1500}
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            placeholder="Mô tả bối cảnh hoặc chi tiết vi phạm (không cần cung cấp thông tin cá nhân)..."
            className="w-full rounded-xl border vyro-border bg-surface px-3 py-2 text-xs text-ink-primary placeholder:text-ink-secondary/70 focus:outline-none focus:ring-2 focus:ring-brand-indigo/60"
          />
        </div>

        {error && (
          <div className="flex items-center gap-2 rounded-xl border border-brand-coral/40 bg-brand-coral/10 px-3 py-2 text-xs text-brand-coral">
            <ShieldAlert className="h-4 w-4 shrink-0" />
            <span>{error}</span>
          </div>
        )}

        <div className="flex items-center justify-end gap-2 pt-1">
          <Button type="button" variant="ghost" size="sm" onClick={onClose} disabled={submitting}>
            Hủy
          </Button>
          <Button type="submit" variant="danger" size="sm" loading={submitting}>
            <Flag className="h-3.5 w-3.5" /> Gửi báo cáo
          </Button>
        </div>
      </form>
    </Modal>
  );
}
