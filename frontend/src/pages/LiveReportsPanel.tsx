import { useCallback, useState } from "react";
import { useLanguage, useUiText } from "../context/LanguageContext";
import { apiRequest, apiRequestBlob } from "../services/api";
import { errorMessage } from "../services/workspaceService";
import {
  ResourceMessage,
  useWorkspaceResource,
} from "../components/workspace/WorkspaceUI";
import { TonedIcon, V22HorizontalBars, V22Icon } from "../components/ui";
import LiveForecastPanel from "./LiveForecastPanel";

const reports = [
  ["spend-by-supplier", "Spend by supplier"],
  ["monthly-spend", "Monthly spend"],
  ["approval-turnaround", "Approval turnaround"],
  ["extraction-quality", "Extraction quality"],
  ["anomalies", "Anomalies"],
  ["po-matching", "PO matching"],
] as const;

type Report = (typeof reports)[number][0];

const reportCharts = {
  "spend-by-supplier": { labels: ["supplier_name"], metric: "approved_total", unit: "money" },
  "monthly-spend": { labels: ["month"], metric: "approved_total", unit: "money" },
  "approval-turnaround": { labels: ["decided_role", "decision"], metric: "mean_seconds", unit: "seconds" },
  "extraction-quality": { labels: ["field_name", "language", "method"], metric: "mean_confidence", unit: "percent" },
  anomalies: { labels: ["code", "severity", "status"], metric: "flag_count", unit: "count" },
  "po-matching": { labels: ["currency"], metric: "match_rate", unit: "percent" },
} as const satisfies Record<Report, { labels: readonly string[]; metric: string; unit: string }>;

type Filters = {
  type: Report;
  from: string;
  to: string;
};

type Result = {
  columns: string[];
  items: Record<string, string | number | null>[];
  total: number;
};

function localDate(d: Date) {
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(
    2,
    "0",
  )}-${String(d.getDate()).padStart(2, "0")}`;
}

function defaults(): Filters {
  const now = new Date();
  return {
    type: "monthly-spend",
    from: localDate(new Date(now.getFullYear(), 0, 1)),
    to: localDate(now),
  };
}

export default function LiveReportsPanel() {
  const uiText = useUiText();
  const { language } = useLanguage();
  const locale = language === "ar" ? "ar-EG" : "en-US";

  const [draft, setDraft] = useState(defaults);
  const [filters, setFilters] = useState(defaults);
  const [page, setPage] = useState(1);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const path = `/reports/${filters.type}`;

  const load = useCallback(
    (signal: AbortSignal) =>
      apiRequest<Result>(path, {
        requiresAuth: true,
        signal,
        query: {
          from: filters.from,
          to: filters.to,
          format: "json",
          page,
          size: 25,
        },
      }),
    [path, filters, page],
  );

  const resource = useWorkspaceResource(load);

  async function download(format: "csv" | "xlsx") {
    if (busy) return;

    setBusy(true);
    setError("");

    try {
      const blob = await apiRequestBlob(path, {
        requiresAuth: true,
        query: {
          from: filters.from,
          to: filters.to,
          format,
        },
      });

      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `${filters.type}.${format}`;
      document.body.appendChild(a);
      a.click();
      a.remove();

      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-5">
      <section className="card-crisp p-6 space-y-5">
        <div className="flex items-start justify-between gap-3">
          <div>
            <span className="text-[11px] font-bold uppercase tracking-wider text-[#1D63ED]">
              {uiText("FINANCIAL INTELLIGENCE")}
            </span>
            <h2 className="text-[17px] font-bold text-[#101828] mt-0.5">
              {uiText("Reports center")}
            </h2>
            <p className="text-[12.5px] text-[#667085] mt-0.5">
              <bdi dir="ltr">{filters.from} – {filters.to}</bdi>.{" "}
              {uiText("Financial amounts are grouped by currency.")}
            </p>
          </div>
          <TonedIcon name="analytics" tone="blue" />
        </div>

        <form
          className="space-y-4"
          onSubmit={(e) => {
            e.preventDefault();
            setError("");

            if (draft.from > draft.to) {
              setError("Invalid date range.");
              return;
            }

            setPage(1);
            setFilters({ ...draft });
          }}
        >
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            <label className="local-field">
              <span>{uiText("Report")}</span>
              <select
                value={draft.type}
                onChange={(e) =>
                  setDraft((p) => ({
                    ...p,
                    type: e.target.value as Report,
                  }))
                }
              >
                {reports.map(([key, label]) => (
                  <option key={key} value={key}>
                    {uiText(label)}
                  </option>
                ))}
              </select>
            </label>

            <label className="local-field">
              <span>{uiText("From")}</span>
              <input
                type="date"
                required
                value={draft.from}
                onChange={(e) =>
                  setDraft((p) => ({ ...p, from: e.target.value }))
                }
              />
            </label>

            <label className="local-field">
              <span>{uiText("To")}</span>
              <input
                type="date"
                required
                value={draft.to}
                onChange={(e) =>
                  setDraft((p) => ({ ...p, to: e.target.value }))
                }
              />
            </label>
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            <button type="submit" className="df-btn df-btn--primary">
              <V22Icon name="analytics" size={15} />
              <span>{uiText("Run report")}</span>
            </button>

            <button
              type="button"
              className="df-btn"
              disabled={busy || resource.loading || !!resource.error}
              onClick={() => void download("csv")}
            >
              <V22Icon name="export" size={15} />
              <span>CSV</span>
            </button>

            <button
              type="button"
              className="df-btn"
              disabled={busy || resource.loading || !!resource.error}
              onClick={() => void download("xlsx")}
            >
              <V22Icon name="export" size={15} />
              <span>Excel</span>
            </button>
          </div>
        </form>

        {error && (
          <p role="alert" className="local-message local-message--error">
            {error}
          </p>
        )}

        <ResourceMessage loading={resource.loading} error={resource.error}>
          {resource.data && (
            <>
              {(() => {
                const { labels, metric, unit } = reportCharts[filters.type];
                const groups = new Map<string, { label: string; value: number }[]>();

                for (const row of resource.data.items) {
                  const raw = row[metric];
                  if (raw == null || raw === "" || !Number.isFinite(Number(raw))) continue;
                  const currency = typeof row.currency === "string" ? row.currency : "";
                  const group = unit === "money" ? currency : "";
                  const label = labels.map((key) => {
                    const value = String(row[key] ?? "—");
                    return key === "supplier_name" ? value : uiText(value);
                  }).join(" · ");
                  const entries = groups.get(group) ?? [];
                  entries.push({ label, value: Number(raw) });
                  groups.set(group, entries);
                }

                if (!groups.size) return null;

                function formatValue(value: number, currency: string) {
                  if (unit === "percent") {
                    return value.toLocaleString(locale, { style: "percent", maximumFractionDigits: 1 });
                  }
                  const formatted = value.toLocaleString(locale, {
                    minimumFractionDigits: unit === "money" ? 2 : 0,
                    maximumFractionDigits: 2,
                  });
                  if (unit === "seconds") return `${formatted} ${uiText("seconds")}`;
                  return currency ? `${formatted} ${currency}` : formatted;
                }

                return (
                  <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
                    {[...groups].map(([curr, rows]) => (
                        <div
                          key={curr || "all"}
                          className="rounded-xl border border-[#EAECF0] bg-[#FCFCFD] p-4 space-y-3"
                        >
                          <div className="flex items-center justify-between gap-2">
                            <span className="text-[12px] font-bold uppercase tracking-wider text-[#667085]">
                              {uiText(metric.replaceAll("_", " "))}
                            </span>
                            {curr && (
                              <span className="px-2 py-0.5 rounded-md bg-blue-50 text-[#1D63ED] border border-blue-200 text-[11px] font-bold">
                                {curr}
                              </span>
                            )}
                          </div>
                          <V22HorizontalBars
                            rows={rows.slice(0, 8)}
                            formatValue={(value) => formatValue(value, curr)}
                          />
                        </div>
                    ))}
                  </div>
                );
              })()}

              <div className="local-table-scroll" role="region" aria-label={uiText("Report results")} tabIndex={0}>
                <table className="local-table">
                  <thead>
                    <tr>
                      {resource.data.columns.map((c) => (
                        <th key={c} scope="col">
                          {uiText(c.replaceAll("_", " "))}
                        </th>
                      ))}
                    </tr>
                  </thead>

                  <tbody>
                    {resource.data.items.map((row, i) => (
                      <tr key={i}>
                        {resource.data!.columns.map((c) => (
                          <td key={c} className="tabular-nums">
                            <bdi className={c === "month" ? "whitespace-nowrap" : undefined}>{row[c] ?? "—"}</bdi>
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              {!resource.data.items.length && (
                <p className="local-empty">
                  {uiText("No records in this date range.")}
                </p>
              )}

              <div className="local-pagination">
                <button
                  type="button"
                  className="df-btn !min-h-[34px] !px-3 !text-[12px]"
                  disabled={page <= 1}
                  onClick={() => setPage((p) => p - 1)}
                >
                  {uiText("Previous")}
                </button>

                <span className="tabular-nums">
                  {uiText("Page ")}
                  {page} · {resource.data.total}
                  {uiText(" records")}
                </span>

                <button
                  type="button"
                  className="df-btn !min-h-[34px] !px-3 !text-[12px]"
                  disabled={page * 25 >= resource.data.total}
                  onClick={() => setPage((p) => p + 1)}
                >
                  {uiText("Next")}
                </button>
              </div>
            </>
          )}
        </ResourceMessage>
      </section>

      <LiveForecastPanel />
    </div>
  );
}
