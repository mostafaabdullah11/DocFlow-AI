import { useUiText } from "../../context/LanguageContext";
import { statusLabel } from "../../services/workspaceService";
import type { V22Tone } from "./V22Icons";

export function LifecycleBadge({ status }: { status: string }) {
  const uiText = useUiText();
  const normalized = status.toUpperCase();

  let classes = "bg-slate-100 text-slate-700 border-slate-200";
  let dotClass = "bg-slate-400";
  let pulse = false;

  if (normalized === "APPROVED") {
    classes = "bg-emerald-50 text-emerald-700 border-emerald-200";
    dotClass = "bg-emerald-500";
  } else if (normalized === "REVIEWED" || normalized === "PROCESSED") {
    classes = "bg-blue-50 text-[#1D63ED] border-blue-200";
    dotClass = "bg-[#1D63ED]";
  } else if (normalized === "PENDING_REVIEW" || normalized === "REVIEW_REQUIRED") {
    classes = "bg-amber-50 text-amber-700 border-amber-200";
    dotClass = "bg-amber-500";
  } else if (normalized === "PROCESSING") {
    classes = "bg-sky-50 text-sky-700 border-sky-200";
    dotClass = "bg-sky-500";
    pulse = true;
  } else if (
    normalized === "DUPLICATE" ||
    normalized === "REJECTED" ||
    normalized === "FAILED"
  ) {
    classes = "bg-red-50 text-red-700 border-red-200";
    dotClass = "bg-red-500";
  }

  return (
    <span
      className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11.5px] font-semibold border whitespace-nowrap ${classes}`}
    >
      <span
        aria-hidden="true"
        className={`w-1.5 h-1.5 rounded-full shrink-0 ${dotClass} ${
          pulse ? "pulse-soft" : ""
        }`}
      />
      <span>{uiText(statusLabel(status))}</span>
    </span>
  );
}

export function OutcomeBadge({ outcome }: { outcome: string | null | undefined }) {
  const uiText = useUiText();
  const normalized = (outcome || "").toUpperCase();

  if (normalized === "SUCCESS") {
    return (
      <span className="inline-flex items-center gap-1.5 px-2 py-0.5 rounded-md text-[11px] font-semibold text-emerald-700 bg-emerald-50/70 whitespace-nowrap">
        <span className="w-1.5 h-1.5 rounded-full bg-emerald-500" />
        {uiText("Success")}
      </span>
    );
  }
  if (normalized === "PARTIAL") {
    return (
      <span className="inline-flex items-center gap-1.5 px-2 py-0.5 rounded-md text-[11px] font-semibold text-amber-700 bg-amber-50/70 whitespace-nowrap">
        <span className="w-1.5 h-1.5 rounded-full bg-amber-500" />
        {uiText("Partial")}
      </span>
    );
  }
  if (normalized === "FAILED") {
    return (
      <span className="inline-flex items-center gap-1.5 px-2 py-0.5 rounded-md text-[11px] font-semibold text-red-700 bg-red-50/70 whitespace-nowrap">
        <span className="w-1.5 h-1.5 rounded-full bg-red-500" />
        {uiText("Failed")}
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-1.5 px-2 py-0.5 rounded-md text-[11px] font-medium text-slate-500 bg-slate-100 whitespace-nowrap">
      <span className="w-1.5 h-1.5 rounded-full bg-slate-400" />
      {uiText("Not extracted")}
    </span>
  );
}

export function ConfidenceBadge({
  score,
  humanVerified = false,
}: {
  score: number | null | undefined;
  humanVerified?: boolean;
}) {
  const uiText = useUiText();

  if (humanVerified) {
    return (
      <span
        className="inline-flex items-center whitespace-nowrap shrink-0 gap-1 px-2 py-0.5 rounded-full text-[11px] font-semibold bg-blue-50 text-[#1D63ED] border border-blue-200"
        title={uiText("Manually verified by human reviewer")}
      >
        ✓ {uiText("Human Verified")}
      </span>
    );
  }

  if (score === null || score === undefined || !Number.isFinite(score)) {
    return (
      <span className="inline-flex items-center whitespace-nowrap shrink-0 px-2 py-0.5 rounded-full text-[11px] font-medium bg-slate-100 text-slate-500">
        {uiText("Not scored")}
      </span>
    );
  }

  const pct = score <= 1 && score >= 0 ? Math.round(score * 100) : Math.round(score);

  if (pct >= 80) {
    return (
      <span className="inline-flex items-center whitespace-nowrap shrink-0 px-2 py-0.5 rounded-full text-[11px] font-semibold bg-emerald-50 text-emerald-700 border border-emerald-200 tabular-nums">
        {`${pct}% ${uiText("High")}`}
      </span>
    );
  }
  if (pct >= 50) {
    return (
      <span className="inline-flex items-center whitespace-nowrap shrink-0 px-2 py-0.5 rounded-full text-[11px] font-semibold bg-amber-50 text-amber-700 border border-amber-200 tabular-nums">
        {`${pct}% ${uiText("Med")}`}
      </span>
    );
  }
  return (
    <span className="inline-flex items-center whitespace-nowrap shrink-0 px-2 py-0.5 rounded-full text-[11px] font-semibold bg-red-50 text-red-700 border border-red-200 tabular-nums">
      {`${pct}% ${uiText("Low")}`}
    </span>
  );
}

export function ConfidenceMiniRing({ value }: { value: number | null | undefined }) {
  if (value === null || value === undefined || !Number.isFinite(value)) {
    return <span className="text-[12.5px] text-[#98A2B3]">—</span>;
  }

  const pct = Math.max(0, Math.min(100, Math.round(value)));
  const r = 9;
  const c = 2 * Math.PI * r;
  const offset = c - (pct / 100) * c;
  const color = pct >= 85 ? "#1D63ED" : pct >= 70 ? "#0EA5E9" : "#FB923C";

  return (
    <span className="inline-flex items-center gap-2 shrink-0">
      <svg className="w-6 h-6 -rotate-90 shrink-0" viewBox="0 0 24 24" aria-hidden="true">
        <circle
          cx="12"
          cy="12"
          r={r}
          fill="none"
          stroke="var(--v-track)"
          strokeWidth="2.6"
        />
        <circle
          cx="12"
          cy="12"
          r={r}
          fill="none"
          stroke={color}
          strokeWidth="2.6"
          strokeLinecap="round"
          strokeDasharray={c.toFixed(1)}
          strokeDashoffset={offset.toFixed(1)}
          style={{ transition: "stroke-dashoffset 0.5s var(--df-ease)" }}
        />
      </svg>
      <span className="text-[13px] font-semibold text-[#344054] tabular-nums">
        {pct}%
      </span>
    </span>
  );
}

export function SeverityBadge({ severity }: { severity: string | null | undefined }) {
  const uiText = useUiText();
  const normalized = (severity || "").toUpperCase();

  let classes = "bg-slate-100 text-slate-600 border-slate-200";
  let dotClass = "bg-slate-400";

  if (normalized === "ERROR" || normalized === "CRITICAL" || normalized === "HIGH" || normalized === "CONFIRMED") {
    classes = "bg-rose-50 text-rose-700 border-rose-200";
    dotClass = "bg-rose-500";
  } else if (normalized === "WARNING" || normalized === "MEDIUM" || normalized === "OPEN" || normalized === "UNRESOLVED") {
    classes = "bg-amber-50 text-amber-700 border-amber-200";
    dotClass = "bg-amber-500";
  } else if (normalized === "LOW" || normalized === "RESOLVED" || normalized === "MATCHED") {
    classes = "bg-emerald-50 text-emerald-700 border-emerald-200";
    dotClass = "bg-emerald-500";
  } else if (normalized === "INFO") {
    classes = "bg-blue-50 text-[#1D63ED] border-blue-200";
    dotClass = "bg-[#1D63ED]";
  }

  const label = normalized ? normalized.replaceAll("_", " ") : "Not assessed";

  return (
    <span
      className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-semibold border whitespace-nowrap ${classes}`}
    >
      <span aria-hidden="true" className={`w-1.5 h-1.5 rounded-full shrink-0 ${dotClass}`} />
      <span>{uiText(label)}</span>
    </span>
  );
}

export function RiskBadge({ level }: { level: string | null | undefined }) {
  const uiText = useUiText();
  const normalized = (level || "").toUpperCase();

  if (!normalized || normalized === "NOT ASSESSED" || normalized === "NONE") {
    return (
      <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-medium bg-slate-100 text-slate-600 border border-slate-200 whitespace-nowrap">
        <span aria-hidden="true" className="w-1.5 h-1.5 rounded-full bg-slate-400" />
        <span>{uiText("Not assessed")}</span>
      </span>
    );
  }

  return <SeverityBadge severity={normalized} />;
}

export function V22MeterBar({
  value,
  max = 100,
  label,
  tone = "blue",
  color,
  size = "md",
}: {
  value: number;
  max?: number;
  label?: string;
  tone?: V22Tone;
  color?: string;
  size?: "md" | "lg";
}) {
  const pct = max > 0 ? Math.max(0, Math.min(100, Math.round((value / max) * 100))) : 0;

  return (
    <div
      className={`dfv-track ${size === "lg" ? "dfv-track--lg" : ""}`}
      data-tone={tone}
      role={label ? "meter" : undefined}
      aria-label={label}
      aria-valuemin={label ? 0 : undefined}
      aria-valuemax={label ? max : undefined}
      aria-valuenow={label ? Math.max(0, Math.min(max, value)) : undefined}
    >
      <span
        style={{
          width: `${pct}%`,
          ...(color ? { backgroundColor: color } : {}),
        }}
      />
    </div>
  );
}

export function V22ScanningBanner({
  title,
  subtitle,
  fileName,
}: {
  title: string;
  subtitle?: string;
  fileName?: string;
}) {
  return (
    <div
      role="status"
      aria-live="polite"
      className="rounded-xl border border-blue-200 bg-[#EFF6FF] p-4 space-y-3"
    >
      <div className="flex items-center gap-3.5">
        <div className="dfx-doc" aria-hidden="true" />
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <strong className="text-[13.5px] font-bold text-[#1D4ED8] block">
              {title}
            </strong>
            {fileName && (
              <span className="text-[11.5px] font-semibold text-[#1D63ED] truncate max-w-[240px]">
                {fileName}
              </span>
            )}
          </div>
          {subtitle && (
            <p className="mt-0.5 text-[12px] text-[#344054]">{subtitle}</p>
          )}
        </div>
      </div>
      <div className="dfx-bar" aria-hidden="true">
        <span />
      </div>
    </div>
  );
}
