import { useEffect, useRef } from "react";
import type { ReactNode } from "react";
import { V22Icon } from "./V22Icons";
import type { V22IconName } from "./V22Icons";

export function V22Modal({
  open,
  title,
  subtitle,
  onClose,
  busy = false,
  maxWidthClass = "max-w-lg",
  children,
}: {
  open: boolean;
  title: string;
  subtitle?: string;
  onClose: () => void;
  busy?: boolean;
  maxWidthClass?: string;
  children: ReactNode;
}) {
  const closeRef = useRef<HTMLButtonElement | null>(null);

  useEffect(() => {
    if (!open) return;

    function onKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape" && !busy) {
        event.preventDefault();
        onClose();
      }
    }

    document.addEventListener("keydown", onKeyDown);
    return () => document.removeEventListener("keydown", onKeyDown);
  }, [open, busy, onClose]);

  if (!open) return null;

  return (
    <div
      className="fixed inset-0 z-[60] flex items-center justify-center p-4 bg-slate-900/40 backdrop-blur-[2px]"
      role="dialog"
      aria-modal="true"
      aria-label={title}
      onClick={(e) => {
        if (e.target === e.currentTarget && !busy) {
          onClose();
        }
      }}
    >
      <div
        className={`card-crisp rounded-2xl shadow-2xl w-full ${maxWidthClass} max-h-[90vh] overflow-y-auto p-6 view-enter`}
      >
        <div className="flex items-start justify-between gap-3">
          <div className="min-w-0">
            <h3 className="text-[17px] font-bold text-[#101828]">{title}</h3>
            {subtitle && (
              <p className="text-[12.5px] text-[#667085] mt-0.5">{subtitle}</p>
            )}
          </div>
          <button
            ref={closeRef}
            type="button"
            disabled={busy}
            aria-label="Close dialog"
            onClick={onClose}
            className="p-1.5 rounded-lg text-[#667085] hover:text-[#101828] hover:bg-[#F8FAFC] transition"
          >
            <V22Icon name="close" size={18} />
          </button>
        </div>
        <div className="mt-4">{children}</div>
      </div>
    </div>
  );
}

export function V22FullScreenState({
  icon = "file",
  tone = "blue",
  eyebrow,
  title,
  message,
  detail,
  isAlert = false,
  actions,
}: {
  icon?: V22IconName;
  tone?: "blue" | "amber" | "red";
  eyebrow?: string;
  title: string;
  message: string;
  detail?: string;
  isAlert?: boolean;
  actions?: ReactNode;
}) {
  const iconTone =
    tone === "red"
      ? "bg-red-50 text-red-600 border-red-200"
      : tone === "amber"
        ? "bg-amber-50 text-amber-600 border-amber-200"
        : "bg-[#EFF6FF] text-[#1D63ED] border-blue-200";

  return (
    <main className="min-h-screen w-full bg-[#F8FAFC] flex items-center justify-center p-5">
      <div
        className="card-crisp max-w-[460px] w-full p-8 text-center view-enter"
        role={isAlert ? "alert" : undefined}
      >
        <div
          className={`w-14 h-14 rounded-2xl border flex items-center justify-center mx-auto ${iconTone}`}
        >
          <V22Icon name={icon} size={26} />
        </div>
        {eyebrow && (
          <div className="mt-4 text-[11px] font-bold uppercase tracking-wider text-[#667085]">
            {eyebrow}
          </div>
        )}
        <h1 className="mt-2 text-[22px] font-bold tracking-tight text-[#101828]">
          {title}
        </h1>
        <p className="mt-2 text-[13.5px] text-[#667085] leading-relaxed">
          {message}
        </p>
        {detail && (
          <p className="mt-1.5 text-[12.5px] text-[#98A2B3] leading-relaxed">
            {detail}
          </p>
        )}
        {actions && (
          <div className="mt-6 flex flex-wrap items-center justify-center gap-2.5">
            {actions}
          </div>
        )}
      </div>
    </main>
  );
}

export function V22LoadingScreen({ label }: { label: string }) {
  return (
    <div
      className="min-h-screen w-full bg-[#F8FAFC] flex flex-col items-center justify-center gap-3 text-[#667085] text-[13.5px] font-medium"
      role="status"
      aria-live="polite"
    >
      <span className="w-8 h-8 rounded-full border-2 border-[#E2E8F0] border-t-[#1D63ED] spinner" />
      <span>{label}</span>
    </div>
  );
}
