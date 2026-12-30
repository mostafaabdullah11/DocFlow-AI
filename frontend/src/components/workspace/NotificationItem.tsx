import { Link } from "react-router-dom";
import { useLanguage, useUiText } from "../../context/LanguageContext";
import { TonedIcon } from "../ui";
import type { V22IconName, V22Tone } from "../ui/V22Icons";

export interface WorkspaceNotification {
  id: string;
  code?: string;
  title: string;
  body: string | null;
  document_id?: string | null;
  read: boolean;
  at: string;
}

const categories: Record<string, [string, V22IconName, V22Tone]> = {
  SECURITY: ["Security", "shield", "red"],
  TEAM: ["Accounts", "team", "purple"],
  COMPANIES: ["Companies", "building", "blue"],
  BILLING: ["Billing", "credit", "green"],
  MONITORING: ["System", "activity-log", "blue"],
  SETTINGS: ["Settings", "settings", "slate"],
  N1: ["Documents", "file", "blue"],
  N2: ["Validation", "validation", "amber"],
  N3: ["Duplicates", "duplicates", "amber"],
  N4: ["Approvals", "approval-queue", "amber"],
  N5: ["Approvals", "check-circle", "green"],
  N8: ["Security", "shield", "red"],
  N9: ["Security", "shield", "red"],
  ORDER_EXCEPTION: ["Orders", "alert", "amber"],
};

const platformTitles: Record<string, string> = {
  "platform.auth.login": "Platform sign-in",
  "platform.auth.mfa_enabled": "Authenticator enabled",
  "platform.company_user.activate": "Company user activated",
  "platform.company_user.deactivate": "Company user deactivated",
  "platform.company_user.remove": "Company user removed",
  "platform.company_user.revoke-sessions": "Company user sessions revoked",
  "platform.staff.created": "Platform staff account created",
};

function relativeTime(date: Date, locale: string) {
  const seconds = Math.trunc((date.valueOf() - Date.now()) / 1000);
  const relative = new Intl.RelativeTimeFormat(locale, { numeric: "auto" });
  if (Math.abs(seconds) < 60) return relative.format(0, "second");
  if (Math.abs(seconds) < 3600) return relative.format(Math.trunc(seconds / 60), "minute");
  if (Math.abs(seconds) < 86400) return relative.format(Math.trunc(seconds / 3600), "hour");
  if (Math.abs(seconds) < 604800) return relative.format(Math.trunc(seconds / 86400), "day");
  return new Intl.DateTimeFormat(locale, { dateStyle: "medium" }).format(date);
}

export function NotificationItem({ note, platform, to, linkLabel = "Open", onOpen, busy, mark }: {
  note: WorkspaceNotification;
  platform?: boolean;
  to?: string;
  linkLabel?: string;
  onOpen?: () => void;
  busy: boolean;
  mark: () => void;
}) {
  const t = useUiText();
  const { language } = useLanguage();
  const locale = language === "ar" ? "ar-EG" : "en-US";
  const [category, icon, tone] = categories[note.code ?? ""] ?? ["Activity", "bell", "slate"];
  const date = new Date(note.at);
  const hasDate = Number.isFinite(date.valueOf());
  const fullDate = hasDate ? new Intl.DateTimeFormat(locale, { dateStyle: "medium", timeStyle: "short" }).format(date) : note.at;
  const title = platform && note.title.startsWith("platform.")
    ? platformTitles[note.title] ?? note.title.replace(/^platform\./, "").replace(/[._-]/g, " ")
    : note.title;
  const linkClass = "rounded-md text-xs font-semibold text-[var(--df-blue-text)] hover:underline disabled:opacity-60";

  return <article data-read={note.read} className={"flex gap-3 rounded-xl border p-3 transition-colors " +
    (note.read ? "border-[var(--df-border)] bg-[var(--df-surface)]" : "border-[var(--df-selected-border)] bg-[var(--df-selected-bg)]")}>
    <TonedIcon name={icon} tone={tone} className="!h-9 !w-9 !rounded-lg shrink-0" />
    <div className="min-w-0 flex-1 space-y-1.5">
      <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1 text-xs text-[var(--df-muted)]">
        <span className="font-medium">{t(category)}</span>
        <time dateTime={note.at} title={fullDate}>{hasDate ? relativeTime(date, locale) : note.at}</time>
      </div>
      <h3 className="flex items-baseline gap-2 text-sm font-semibold">
        {!note.read && <span className="h-2 w-2 shrink-0 rounded-full bg-[var(--df-blue-text)]" aria-label={t("Unread")} />}
        <span dir="auto" className="break-words">{t(title)}</span>
      </h3>
      {note.body && <p dir="auto" className="break-words text-sm text-[var(--df-text-secondary)]">{platform ? note.body : t(note.body)}</p>}
      <div className="flex flex-wrap items-center gap-3">
        {to && <Link className={linkClass} to={to} onClick={onOpen}>{t(linkLabel)}</Link>}
        {!note.read && <button type="button" className={linkClass} disabled={busy} onClick={mark}>{t("Mark read")}</button>}
      </div>
    </div>
  </article>;
}
