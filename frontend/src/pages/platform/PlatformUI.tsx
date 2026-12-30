import { useState } from "react";
import type { ReactNode } from "react";
import { useLanguage, useUiText } from "../../context/LanguageContext";
import { errorMessage } from "../../services/workspaceService";
import { ResourceMessage } from "../../components/workspace/WorkspaceUI";
import { TonedIcon } from "../../components/ui";
import type { V22IconName } from "../../components/ui";

export function PlatformSection({ title, action, children }: {
  title: string;
  action?: ReactNode;
  children: ReactNode;
}) {
  return (
    <section className="card-crisp min-w-0 p-4 sm:p-6 space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-lg font-bold">{title}</h2>
        {action}
      </div>
      {children}
    </section>
  );
}

export function PlatformResource({ loading, error, refresh, children }: {
  loading: boolean;
  error: string;
  refresh: () => void;
  children: ReactNode;
}) {
  const t = useUiText();
  return (
    <>
      <ResourceMessage loading={loading} error={error}>{children}</ResourceMessage>
      {error && <button type="button" className="df-btn" onClick={refresh}>{t("Retry")}</button>}
    </>
  );
}

export function PlatformMetrics({ items }: {
  items: { label: string; value: number | string; icon: V22IconName }[];
}) {
  const { language } = useLanguage();
  const formatter = new Intl.NumberFormat(language === "ar" ? "ar-EG" : "en-US");
  return (
    <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
      {items.map(({ label, value, icon }) => (
        <article key={label} className="card-crisp flex items-start gap-3 p-4">
          <TonedIcon name={icon} tone="blue" />
          <div className="min-w-0">
            <p className="text-xs font-semibold text-[var(--df-muted)]">{label}</p>
            <p className="mt-1 break-words text-2xl font-bold tabular-nums">
              <bdi>{typeof value === "number" ? formatter.format(value) : value}</bdi>
            </p>
          </div>
        </article>
      ))}
    </div>
  );
}

export function PlatformTable<T>({ title, rows, columns, rowKey }: {
  title: string;
  rows: readonly T[];
  columns: readonly { title: string; render: (row: T) => ReactNode }[];
  rowKey: (row: T, index: number) => string;
}) {
  const t = useUiText();
  if (!rows.length) {
    return <p className="local-empty">{t("No stored records.")}</p>;
  }

  return (
    <div className="local-table-scroll" role="region" aria-label={title} tabIndex={0}>
      <table className="local-table">
        <thead>
          <tr>{columns.map((column) => <th key={column.title} scope="col">{column.title}</th>)}</tr>
        </thead>
        <tbody>
          {rows.map((row, index) => (
            <tr key={rowKey(row, index)}>
              {columns.map((column) => <td key={column.title}>{column.render(row)}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function PlatformPager({ page, total, size, change }: {
  page: number;
  total: number;
  size: number;
  change: (page: number) => void;
}) {
  const t = useUiText();
  return (
    <div className="local-pagination">
      <button type="button" className="df-btn" disabled={page <= 1} onClick={() => change(page - 1)}>{t("Previous")}</button>
      <span>{t("Page ")}{page} · {total} {t("records")}</span>
      <button type="button" className="df-btn" disabled={page * size >= total} onClick={() => change(page + 1)}>{t("Next")}</button>
    </div>
  );
}

export function PlatformDate({ value, withTime }: { value: string | null | undefined; withTime?: boolean }) {
  const { language } = useLanguage();
  if (!value) return "—";
  const date = new Date(value);
  if (!Number.isFinite(date.valueOf())) return <bdi>{value}</bdi>;
  const locale = language === "ar" ? "ar-EG" : "en-US";
  return <time dateTime={value} className="whitespace-nowrap">
    {withTime ? date.toLocaleString(locale, { dateStyle: "medium", timeStyle: "short" }) : date.toLocaleDateString(locale)}
  </time>;
}

export function PlatformLabel({ value }: { value: string }) {
  const t = useUiText();
  return <span className="inline-flex rounded-full bg-[var(--df-raised)] px-2.5 py-1 text-xs font-semibold text-[var(--df-text-secondary)]">{t(value)}</span>;
}

export function usePlatformAction() {
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");

  async function run(action: () => Promise<unknown>, onSuccess?: () => void) {
    if (pending) return;
    setPending(true);
    setError("");
    try {
      await action();
      onSuccess?.();
    } catch (failure) {
      setError(errorMessage(failure));
    } finally {
      setPending(false);
    }
  }

  return { pending, error, run, clear: () => setError("") };
}

