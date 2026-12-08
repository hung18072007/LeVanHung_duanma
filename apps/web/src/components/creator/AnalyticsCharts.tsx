"use client";

import { HelpCircle } from "lucide-react";
import { useState } from "react";

export function MetricKpiCard({
  label,
  value,
  subtext,
  tooltip,
  accentClass = "text-ink-primary",
}: {
  label: string;
  value: string | number;
  subtext?: string;
  tooltip: string;
  accentClass?: string;
}) {
  return (
    <div className="group relative rounded-2xl border vyro-border bg-surface p-4 transition-colors hover:border-brand-indigo/40">
      <div className="flex items-center justify-between gap-2 text-xs text-ink-secondary">
        <span>{label}</span>
        <span
          title={tooltip}
          aria-label={`${label}: ${tooltip}`}
          className="cursor-help text-ink-secondary/70 hover:text-brand-pulse"
        >
          <HelpCircle className="h-3.5 w-3.5" />
        </span>
      </div>
      <p className={`mt-1.5 font-display text-2xl font-bold ${accentClass}`}>{value}</p>
      {subtext && <p className="mt-1 text-[11px] text-ink-secondary">{subtext}</p>}
    </div>
  );
}

export interface SimpleChartPoint {
  label: string;
  value: number;
  secondaryValue?: number;
}

export function AccessibleTrendChart({
  title,
  subtitle,
  points,
  strokeColor = "#6366F1",
  valueUnit = "",
  height = 170,
}: {
  title: string;
  subtitle?: string;
  points: SimpleChartPoint[];
  strokeColor?: string;
  valueUnit?: string;
  height?: number;
}) {
  const [hoverIdx, setHoverIdx] = useState<number | null>(null);

  if (!points || points.length === 0) {
    return (
      <section className="rounded-3xl border vyro-border bg-surface p-5 space-y-2">
        <h3 className="text-sm font-semibold text-ink-primary">{title}</h3>
        <p className="text-xs text-ink-secondary">Chưa có dữ liệu trong khoảng thời gian này.</p>
      </section>
    );
  }

  const maxVal = Math.max(1, ...points.map((p) => Math.abs(p.value)));
  const minVal = Math.min(0, ...points.map((p) => p.value));
  const span = Math.max(1, maxVal - minVal);
  const w = 520;
  const h = height;
  const padX = 16;
  const padY = 16;
  const plotW = w - padX * 2;
  const plotH = h - padY * 2;

  const coords = points.map((pt, idx) => {
    const x =
      points.length === 1 ? padX + plotW / 2 : padX + (idx / (points.length - 1)) * plotW;
    const norm = (pt.value - minVal) / span;
    const y = padY + plotH - norm * plotH;
    return { x, y, pt };
  });

  const polylinePts = coords.map((c) => `${c.x.toFixed(1)},${c.y.toFixed(1)}`).join(" ");
  const activePt = hoverIdx !== null ? coords[hoverIdx]?.pt : coords[coords.length - 1]?.pt;

  return (
    <section className="rounded-3xl border vyro-border bg-surface p-5 space-y-3">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h3 className="text-sm font-semibold text-ink-primary">{title}</h3>
          {subtitle && <p className="text-[11px] text-ink-secondary">{subtitle}</p>}
        </div>
        {activePt && (
          <div className="rounded-xl border vyro-border bg-elevated px-2.5 py-1 text-xs">
            <span className="text-ink-secondary mr-1.5">{activePt.label}:</span>
            <strong className="text-ink-primary">
              {activePt.value.toLocaleString("vi-VN")}
              {valueUnit}
            </strong>
          </div>
        )}
      </div>

      <svg
        viewBox={`0 0 ${w} ${h}`}
        role="img"
        aria-label={`${title} (${points.length} mốc)`}
        className="w-full overflow-visible"
        style={{ height }}
      >
        <line
          x1={padX}
          y1={padY + plotH}
          x2={w - padX}
          y2={padY + plotH}
          stroke="currentColor"
          strokeOpacity="0.14"
        />
        <line
          x1={padX}
          y1={padY}
          x2={w - padX}
          y2={padY}
          stroke="currentColor"
          strokeDasharray="3 3"
          strokeOpacity="0.1"
        />
        {coords.length > 1 && (
          <polyline
            fill="none"
            stroke={strokeColor}
            strokeWidth="2.5"
            strokeLinejoin="round"
            strokeLinecap="round"
            points={polylinePts}
          />
        )}
        {coords.map((c, idx) => (
          <g key={`${c.pt.label}-${idx}`}>
            <circle
              cx={c.x}
              cy={c.y}
              r={hoverIdx === idx ? 5.5 : 3.5}
              fill={strokeColor}
              className="cursor-pointer transition-all"
              onMouseEnter={() => setHoverIdx(idx)}
              onMouseLeave={() => setHoverIdx(null)}
            />
          </g>
        ))}
      </svg>

      <div className="flex items-center justify-between text-[11px] text-ink-secondary">
        <span>{points[0]?.label}</span>
        {points.length > 2 && <span>{points[Math.floor(points.length / 2)]?.label}</span>}
        <span>{points[points.length - 1]?.label}</span>
      </div>
    </section>
  );
}

export function HorizontalComparisonChart({
  title,
  items,
  valueUnit = "",
}: {
  title: string;
  items: Array<{ label: string; value: number; hint?: string }>;
  valueUnit?: string;
}) {
  const maxVal = Math.max(1, ...items.map((i) => i.value));

  return (
    <section className="rounded-3xl border vyro-border bg-surface p-5 space-y-3">
      <h3 className="text-sm font-semibold text-ink-primary">{title}</h3>
      {items.length === 0 ? (
        <p className="text-xs text-ink-secondary">Chưa có dữ liệu so sánh.</p>
      ) : (
        <div className="space-y-2.5">
          {items.map((item, idx) => {
            const pct = Math.max(4, Math.round((item.value / maxVal) * 100));
            return (
              <div key={`${item.label}-${idx}`} className="space-y-1 text-xs">
                <div className="flex items-center justify-between gap-2">
                  <span className="truncate text-ink-primary max-w-[70%]">{item.label}</span>
                  <span className="font-mono text-ink-secondary">
                    {item.value.toLocaleString("vi-VN")}
                    {valueUnit}
                  </span>
                </div>
                <div className="h-2 w-full rounded-full bg-elevated overflow-hidden">
                  <div
                    className="h-full rounded-full bg-gradient-to-r from-brand-indigo to-brand-pulse transition-all"
                    style={{ width: `${pct}%` }}
                  />
                </div>
                {item.hint && <p className="text-[11px] text-ink-secondary">{item.hint}</p>}
              </div>
            );
          })}
        </div>
      )}
    </section>
  );
}
