import { useId, useState } from "react";
import type { ReactNode } from "react";

export interface V22AccordionProps {
  title: ReactNode;
  subtitle?: ReactNode;
  icon?: ReactNode;
  badge?: ReactNode;
  defaultOpen?: boolean;
  open?: boolean;
  onToggle?: (nextOpen: boolean) => void;
  variant?: "card" | "subtle" | "faq";
  className?: string;
  bodyClassName?: string;
  buttonAriaLabel?: string;
  titleDir?: "ltr" | "rtl" | "auto";
  children: ReactNode;
}

export function V22Accordion({
  title,
  subtitle,
  icon,
  badge,
  defaultOpen = false,
  open: controlledOpen,
  onToggle,
  variant = "subtle",
  className = "",
  bodyClassName = "",
  buttonAriaLabel,
  titleDir,
  children,
}: V22AccordionProps) {
  const [uncontrolledOpen, setUncontrolledOpen] = useState(defaultOpen);
  const isOpen = controlledOpen !== undefined ? controlledOpen : uncontrolledOpen;
  const panelId = useId();
  const headerId = useId();

  function handleToggle() {
    const next = !isOpen;
    if (controlledOpen === undefined) {
      setUncontrolledOpen(next);
    }
    onToggle?.(next);
  }

  const wrapperClasses =
    variant === "card"
      ? `card-crisp transition-colors ${
          isOpen
            ? "border-[var(--df-selected-border)] shadow-xs"
            : "hover:border-[var(--df-border-strong)]"
        }`
      : variant === "faq"
        ? "border-b border-[var(--df-border)] bg-transparent transition-colors"
        : `rounded-xl border bg-[var(--df-subtle)] transition-colors ${
            isOpen
              ? "border-[var(--df-border-strong)]"
              : "border-[var(--df-border)] hover:border-[var(--df-border-strong)]"
          }`;

  const headerPadding =
    variant === "card"
      ? "px-5 py-4"
      : variant === "faq"
        ? "py-4.5 px-1"
        : "px-3.5 py-2.5";

  const bodyPadding =
    variant === "card"
      ? "px-5 pb-5 pt-1 border-t border-[var(--df-border)]"
      : variant === "faq"
        ? "pb-5 px-1 pt-0"
        : "px-3.5 pb-3.5 pt-1.5";

  return (
    <div
      data-accordion=""
      data-open={isOpen ? "true" : "false"}
      className={`${wrapperClasses} ${className}`.trim()}
    >
      <button
        id={headerId}
        type="button"
        aria-expanded={isOpen}
        aria-controls={panelId}
        aria-label={buttonAriaLabel}
        onClick={handleToggle}
        className={`w-full flex items-center justify-between gap-4 text-start ${headerPadding} rounded-inherit focus-visible:outline-2 focus-visible:outline-[#1D63ED] transition`}
      >
        <span className="flex items-center gap-3 min-w-0 flex-1">
          {icon && <span className="shrink-0">{icon}</span>}
          <span className="min-w-0 flex-1 block">
            <span className="flex flex-wrap items-center gap-2">
              <span
                dir={titleDir}
                className={
                  variant === "card"
                    ? "text-[14.5px] font-bold text-[var(--df-text-strong)]"
                    : variant === "faq"
                      ? "text-[15.5px] font-semibold text-[var(--df-text-strong)]"
                      : "text-[12.5px] font-semibold text-[var(--df-text-strong)]"
                }
              >
                {title}
              </span>
              {badge}
            </span>
            {subtitle && (
              <span className="block text-[12px] font-normal text-[var(--df-muted)] mt-0.5 leading-snug">
                {subtitle}
              </span>
            )}
          </span>
        </span>

        <span
          aria-hidden="true"
          className={
            variant === "faq"
              ? `w-7 h-7 rounded-full flex items-center justify-center shrink-0 transition-colors ${
                  isOpen
                    ? "text-[var(--df-blue-text)]"
                    : "text-[var(--df-muted)]"
                }`
              : `w-7 h-7 rounded-lg border flex items-center justify-center shrink-0 transition-all duration-150 ${
                  isOpen
                    ? "bg-[var(--df-selected-bg)] border-[var(--df-selected-border)] text-[var(--df-blue-text)]"
                    : "bg-[var(--df-surface)] border-[var(--df-border)] text-[var(--df-muted)]"
                }`
          }
        >
          <svg
            width="14"
            height="14"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="2.2"
            strokeLinecap="round"
            strokeLinejoin="round"
          >
            <path d="M5 12h14" />
            {!isOpen && <path d="M12 5v14" />}
          </svg>
        </span>
      </button>

      <div
        id={panelId}
        role="region"
        aria-labelledby={headerId}
        inert={!isOpen}
        data-accordion-panel=""
        data-open={isOpen ? "true" : "false"}
        className={`grid transition-[grid-template-rows,opacity] duration-200 ease-out ${
          isOpen
            ? "grid-rows-[1fr] opacity-100"
            : "grid-rows-[0fr] opacity-0 pointer-events-none"
        }`}
      >
        <div className="overflow-hidden min-w-0">
          <div className={`${bodyPadding} ${bodyClassName}`.trim()}>
            {children}
          </div>
        </div>
      </div>
    </div>
  );
}

export default V22Accordion;
