import { useState } from "react";
import type { CSSProperties, ReactNode } from "react";
import { V22Icon } from "./V22Icons";
import type { V22IconName, V22Tone } from "./V22Icons";

const ANALYTICS_PALETTE = [
  "#1D63ED",
  "#0EA5E9",
  "#6366F1",
  "#10B981",
  "#F59E0B",
  "#F04438",
  "#98A2B3",
];

export function V22Sparkline({
  points,
  id,
  color = "#0EA5E9",
  ariaLabel,
}: {
  points: number[];
  id: string;
  color?: string;
  ariaLabel?: string;
}) {
  const w = 128;
  const h = 44;

  if (!points.length) {
    return (
      <svg
        viewBox={`0 0 ${w} ${h}`}
        className="w-[104px] sm:w-[122px] h-[44px] overflow-visible shrink-0"
        aria-hidden="true"
      >
        <path
          d={`M2 ${h - 6}H${w - 2}`}
          stroke="var(--df-border)"
          strokeWidth="2"
          strokeDasharray="4 4"
        />
      </svg>
    );
  }

  const series = points.length === 1 ? [points[0], points[0]] : points;
  const max = Math.max(...series);
  const min = Math.min(...series);
  const norm = series.map((p, i) => {
    const x = (i / (series.length - 1)) * w;
    const y = h - 4 - ((p - min) / (max - min || 1)) * (h - 10);
    return [x.toFixed(1), y.toFixed(1)] as const;
  });

  const lineD = norm
    .map((pt, i) => `${i === 0 ? "M" : "L"}${pt[0]},${pt[1]}`)
    .join(" ");
  const areaD = `${lineD} L${w},${h} L0,${h} Z`;
  const lastPt = norm[norm.length - 1];

  return (
    <svg
      viewBox={`0 0 ${w} ${h}`}
      className="w-[104px] sm:w-[122px] h-[44px] overflow-visible shrink-0"
      role={ariaLabel ? "img" : undefined}
      aria-label={ariaLabel}
      aria-hidden={ariaLabel ? undefined : true}
    >
      <defs>
        <linearGradient id={`sp-${id}`} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor={color} stopOpacity="0.26" />
          <stop offset="100%" stopColor={color} stopOpacity="0" />
        </linearGradient>
      </defs>
      <path d={areaD} fill={`url(#sp-${id})`} />
      <path
        d={lineD}
        fill="none"
        stroke={color}
        strokeWidth="2"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      {lastPt && (
        <circle
          cx={lastPt[0]}
          cy={lastPt[1]}
          r="2.8"
          fill={color}
        />
      )}
    </svg>
  );
}

export function V22VerticalBars({
  values,
  emptyLabel = "No extraction data yet",
  formatTooltip,
}: {
  values: number[];
  emptyLabel?: string;
  formatTooltip?: (val: number, index: number) => string;
}) {
  const [hoveredIdx, setHoveredIdx] = useState<number | null>(null);

  if (!values.length) {
    return (
      <div className="mt-6 h-[142px] rounded-xl bg-[#F8FAFC] border border-dashed border-[#EAECF0] flex flex-col items-center justify-center gap-2 text-[#667085] text-[12.5px]">
        <V22Icon name="activity-log" size={22} className="text-[#98A2B3]" />
        <span>{emptyLabel}</span>
      </div>
    );
  }

  const activeTip =
    hoveredIdx !== null && hoveredIdx < values.length
      ? formatTooltip
        ? formatTooltip(values[hoveredIdx], hoveredIdx)
        : `Sample ${hoveredIdx + 1}: ${values[hoveredIdx].toFixed(1)}%`
      : null;

  return (
    <div className="relative mt-6">
      {activeTip && (
        <div
          aria-hidden="true"
          className="df-chart-tooltip absolute -top-8 inset-x-0 mx-auto w-fit max-w-full truncate z-10"
        >
          {activeTip}
        </div>
      )}

      <div
        className="h-[142px] flex items-end justify-between gap-[5px]"
        onMouseLeave={() => setHoveredIdx(null)}
      >
        {values.map((val, idx) => {
          const clamped = Math.max(0, Math.min(100, val));
          const tip = formatTooltip
            ? formatTooltip(val, idx)
            : `Sample ${idx + 1}: ${val.toFixed(1)}%`;
          const isHovered = hoveredIdx === idx;

          return (
            <div
              key={idx}
              tabIndex={0}
              aria-label={tip}
              title={tip}
              onMouseEnter={() => setHoveredIdx(idx)}
              onFocus={() => setHoveredIdx(idx)}
              onBlur={() => setHoveredIdx(null)}
              className="flex-1 h-full flex items-end group cursor-pointer focus:outline-none"
            >
              <div
                style={{
                  height: `${clamped}%`,
                  animationDelay: `${Math.min(idx, 14) * 20}ms`,
                }}
                className={`dfv-bar-fill w-full rounded-t-[4px] transition-colors duration-150 ${
                  isHovered
                    ? "bg-[#1D63ED]"
                    : "bg-[#0EA5E9] group-hover:bg-[#1D63ED]"
                }`}
              />
            </div>
          );
        })}
      </div>
    </div>
  );
}

export interface DonutSegment {
  label: string;
  count: number;
  color: string;
  dotClass: string;
  valueText?: string;
  to?: string;
}

export function V22LifecycleDonut({
  total,
  totalLabel = "Total",
  docsLabel = "Docs",
  valueLabel = "Value",
  segments,
  renderRowWrapper,
}: {
  total: number;
  totalLabel?: string;
  docsLabel?: string;
  valueLabel?: string;
  segments: DonutSegment[];
  renderRowWrapper?: (seg: DonutSegment, children: ReactNode) => ReactNode;
}) {
  const [hoveredLabel, setHoveredLabel] = useState<string | null>(null);
  const r = 68;
  const circ = 2 * Math.PI * r;
  let offset = 0;

  const activeSeg = hoveredLabel
    ? segments.find((s) => s.label === hoveredLabel) ?? null
    : null;
  const activeShare =
    activeSeg && total > 0 ? Math.round((activeSeg.count / total) * 100) : null;

  return (
    <div className="mt-6 flex flex-col md:flex-row items-center gap-8">
      <div
        className="relative w-[180px] h-[180px] shrink-0"
        onMouseLeave={() => setHoveredLabel(null)}
      >
        <svg viewBox="0 0 180 180" className="w-full h-full -rotate-90" aria-hidden="true">
          <circle
            cx="90"
            cy="90"
            r={r}
            fill="none"
            stroke="var(--v-track)"
            strokeWidth="22"
          />
          {segments.map((seg) => {
            const len = total > 0 ? (seg.count / total) * circ : 0;
            const currentOff = offset;
            offset += len;
            if (len <= 0) return null;
            const isHovered = hoveredLabel === seg.label;
            return (
              <circle
                key={seg.label}
                cx="90"
                cy="90"
                r={r}
                fill="none"
                stroke={seg.color}
                strokeWidth={isHovered ? "25" : "22"}
                strokeDasharray={`${Math.max(0, len - 2)} ${circ}`}
                strokeDashoffset={-currentOff}
                onMouseEnter={() => setHoveredLabel(seg.label)}
                className="cursor-pointer transition-all duration-150"
              >
                <title>
                  {seg.label}: {seg.count}
                </title>
              </circle>
            );
          })}
        </svg>
        <div className="absolute inset-0 flex flex-col items-center justify-center pointer-events-none px-4 text-center">
          <span className="text-[11.5px] font-medium text-[#667085] truncate max-w-[116px]">
            {activeSeg ? activeSeg.label : totalLabel}
          </span>
          <span className="text-[24px] font-bold text-[#101828] tabular-nums leading-tight">
            {activeSeg ? activeSeg.count : total}
          </span>
          {activeShare !== null && (
            <span className="text-[11px] font-semibold text-[#1D63ED] tabular-nums">
              {activeShare}%
            </span>
          )}
        </div>
      </div>

      <div className="flex-1 w-full min-w-0 divide-y divide-[#F2F4F7]">
        {segments.map((seg) => {
          const share = total > 0 ? Math.round((seg.count / total) * 100) : 0;
          const isHovered = hoveredLabel === seg.label;
          const inner = (
            <>
              <div className="flex items-center gap-2.5 min-w-0 flex-1">
                <span className={`w-2.5 h-2.5 rounded-full shrink-0 ${seg.dotClass}`} />
                <span className="text-[13.5px] font-semibold text-[#101828] truncate">
                  {seg.label}
                </span>
                {total > 0 && seg.count > 0 && (
                  <span className="text-[11px] font-semibold text-[#667085] tabular-nums shrink-0">
                    ({share}%)
                  </span>
                )}
              </div>
              {seg.valueText !== undefined && (
                <div className="text-[12.5px] text-[#667085] tabular-nums shrink-0">
                  {valueLabel}{" "}
                  <bdi className="font-semibold text-[#344054]">{seg.valueText}</bdi>
                </div>
              )}
              <div className="text-[13.5px] font-bold text-[#101828] tabular-nums text-end min-w-[74px] shrink-0">
                {docsLabel} {seg.count}
              </div>
            </>
          );
          return (
            <div
              key={seg.label}
              onMouseEnter={() => setHoveredLabel(seg.label)}
              onMouseLeave={() => setHoveredLabel(null)}
              className={isHovered ? "rounded-lg bg-[var(--df-hover)]" : undefined}
            >
              {renderRowWrapper ? (
                renderRowWrapper(seg, inner)
              ) : (
                <div className="py-3 px-2 -mx-2 rounded-lg flex items-center justify-between gap-4">
                  {inner}
                </div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}

export function V22HorizontalBars({
  rows,
  emptyLabel = "No data available.",
  formatValue = (v) => v.toLocaleString("en-US", { maximumFractionDigits: 2 }),
}: {
  rows: { label: string; value: number; color?: string }[];
  emptyLabel?: string;
  formatValue?: (v: number) => string;
}) {
  if (!rows.length) {
    return (
      <p className="py-6 text-center text-[13px] text-[#667085]">{emptyLabel}</p>
    );
  }
  const scale = Math.max(1, ...rows.map((x) => Math.abs(x.value)));

  return (
    <div className="space-y-3.5">
      {rows.map((r, i) => {
        const width = (Math.abs(r.value) / scale) * 100;
        const fill = r.color || ANALYTICS_PALETTE[i % ANALYTICS_PALETTE.length];
        const formatted = formatValue(r.value);
        return (
          <div key={`${r.label}-${i}`} className="group">
            <div className="flex justify-between gap-3 text-[12.5px] mb-1.5">
              <span
                dir="auto"
                className="font-medium text-[#344054] break-words min-w-0 group-hover:text-[#101828] transition-colors"
              >
                {r.label}
              </span>
              <bdi className="font-bold text-[#101828] tabular-nums shrink-0">
                {formatted}
              </bdi>
            </div>
            <div
              className="dfv-track dfv-track--lg"
              title={`${r.label}: ${formatted}`}
            >
              <span
                style={{
                  width: `${width}%`,
                  backgroundColor: fill,
                  animationDelay: `${Math.min(i, 10) * 35}ms`,
                }}
              />
            </div>
          </div>
        );
      })}
    </div>
  );
}

export function V22ApprovalSummaryCard({
  label,
  value,
  detail,
  tag,
  icon,
  tone,
  delayMs = 0,
}: {
  label: string;
  value: string | number;
  detail: string;
  tag: string;
  icon: V22IconName;
  tone: V22Tone;
  delayMs?: number;
}) {
  return (
    <section
      className="df16-approval-card"
      data-tone={tone}
      style={delayMs ? ({ "--df16-delay": `${delayMs}ms` } as CSSProperties) : undefined}
    >
      <div className="flex w-full items-center justify-between gap-2 mb-3">
        <span className="dfv-icon !w-10 !h-10 !rounded-xl transition-transform" data-tone={tone}>
          <V22Icon name={icon} size={20} />
        </span>
        <span
          className="inline-flex items-center gap-1.5 rounded-md px-2 py-1 text-[10.5px] font-semibold"
          style={{ background: "var(--v-tint)", color: "var(--v-accent)" }}
        >
          <span className="w-1.5 h-1.5 rounded-full bg-current" />
          {tag}
        </span>
      </div>
      <div className="text-[12.5px] font-semibold text-[#667085]">{label}</div>
      <strong
        className="block text-[30px] font-extrabold tracking-tight tabular-nums leading-tight mt-1"
        style={{ color: "var(--v-accent)" }}
      >
        {value}
      </strong>
      <div className="text-[11.5px] text-[#667085] mt-auto pt-2">{detail}</div>
    </section>
  );
}
