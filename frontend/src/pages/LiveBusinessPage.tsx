import { useCallback, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useUiText } from "../context/LanguageContext";
import AriesWorkspace from "../components/layout/AriesWorkspace";
import {
  ResourceMessage,
  useWorkspaceResource,
} from "../components/workspace/WorkspaceUI";
import { useAuth } from "../context/AuthContext";
import { hasPermission } from "../types/auth";
import { apiRequest } from "../services/api";
import { errorMessage } from "../services/workspaceService";
import { AccountPanel, AuditPanel } from "./LiveAccountPanel";
import LiveReportsPanel from "./LiveReportsPanel";
import OrderLedgerPanel from "./OrderLedgerPanel";
import LedgerActionsPanel, { BusinessAlertsPanel } from "./LedgerActionsPanel";
import { TonedIcon, V22Icon } from "../components/ui";
import type { V22Tone } from "../components/ui";

type Cell = string | number | boolean | null;
type Row = Record<string, Cell>;
type Column = [string, string];

type Page<T> = {
  items: T[];
  total: number;
  page: number;
  size: number;
};

type Note = {
  id: string;
  title: string;
  body: string;
  code: string;
  document_id: string | null;
  read: boolean;
  at: string;
};

type Overview = {
  source: string;
  orders: Row[];
  payables: Row[];
  exceptions: Row[];
  orders_without_versions: number;
};

const ownCounters: Column[] = [
  ["processing", "Processing"],
  ["awaiting_review", "Awaiting review"],
  ["approved", "Approved"],
  ["rejected", "Rejected"],
];

const COUNTER_INFO: Record<string, { to?: string; tone: V22Tone }> = {
  processing: { to: "/documents?status=PROCESSING", tone: "blue" },
  uploaded: { to: "/documents", tone: "blue" },
  processed: { to: "/documents?bucket=processed", tone: "cyan" },
  awaiting_review: { to: "/documents?bucket=review", tone: "amber" },
  approved: { to: "/documents?status=APPROVED", tone: "green" },
  rejected: { to: "/documents", tone: "red" },
  potential_duplicates: { to: "/documents?bucket=duplicates", tone: "purple" },
  unacknowledged_validation_errors: {
    to: "/documents?bucket=warnings",
    tone: "red",
  },
  low_confidence_warnings: { to: "/documents?bucket=warnings", tone: "amber" },
  pending_approvals: { to: "/documents?bucket=review", tone: "amber" },
  documents_with_open_anomalies: { to: "/documents", tone: "red" },
};

const counters: Column[] = [
  ["uploaded", "Uploaded"],
  ["processed", "Processed"],
  ["awaiting_review", "Awaiting review"],
  ["approved", "Approved"],
  ["potential_duplicates", "Potential duplicates"],
  ["unacknowledged_validation_errors", "Unacknowledged validation errors"],
  ["low_confidence_warnings", "Low-confidence warnings"],
  ["pending_approvals", "Pending approvals"],
  ["documents_with_open_anomalies", "Documents with open anomalies"],
];

function Table({
  title,
  columns,
  rows,
}: {
  title: string;
  columns: Column[];
  rows: Row[];
}) {
  const uiText = useUiText();

  return (
    <section className="card-crisp overflow-hidden">
      <div className="px-6 py-4 border-b border-[#EAECF0]">
        <h2 className="text-[15.5px] font-bold text-[#101828]">{title}</h2>
      </div>

      {!rows.length ? (
        <p className="local-empty">{uiText("No stored records.")}</p>
      ) : (
        <div className="local-table-scroll !border-0 !rounded-none" role="region" aria-label={title} tabIndex={0}>
          <table className="local-table">
            <thead>
              <tr>
                {columns.map(([key, name]) => (
                  <th key={key} scope="col">
                    {uiText(name)}
                  </th>
                ))}
              </tr>
            </thead>

            <tbody>
              {rows.map((row, index) => (
                <tr
                  key={String(row.id ?? row.purchase_order_id ?? index)}
                >
                  {columns.map(([key]) => (
                    <td key={key} className="tabular-nums">
                      <bdi className={key === "spend_month" ? "whitespace-nowrap" : undefined}>
                        {row[key] == null ? "—" : String(row[key])}
                      </bdi>
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

function Pager({
  page,
  hasNext,
  setPage,
}: {
  page: number;
  hasNext: boolean;
  setPage: (page: number) => void;
}) {
  const uiText = useUiText();

  return (
    <div className="local-pagination">
      <button
        type="button"
        className="df-btn !min-h-[34px] !px-3 !text-[12px]"
        disabled={page <= 1}
        onClick={() => setPage(page - 1)}
      >
        {uiText("Previous")}
      </button>

      <span className="tabular-nums">
        {uiText("Page ")}
        {page}
      </span>

      <button
        type="button"
        className="df-btn !min-h-[34px] !px-3 !text-[12px]"
        disabled={!hasNext}
        onClick={() => setPage(page + 1)}
      >
        {uiText("Next")}
      </button>
    </div>
  );
}

function OverviewPanel({ financial }: { financial: boolean }) {
  const uiText = useUiText();

  const load = useCallback(
    async (signal: AbortSignal) => {
      const dashboard = financial
        ? await apiRequest<Record<string, number>>(
            "/operations/live/dashboard",
            { requiresAuth: true, signal },
          )
        : (
            await apiRequest<{ my_work: Record<string, number> }>(
              "/dashboard/v2",
              { requiresAuth: true, signal },
            )
          ).my_work;

      const analytics = financial
        ? await apiRequest<Overview>("/analytics/overview", {
            requiresAuth: true,
            signal,
          })
        : null;

      return { dashboard, analytics };
    },
    [financial],
  );

  const resource = useWorkspaceResource(load);

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2">
          <Link to="/upload" className="df-btn df-btn--primary !min-h-[36px]">
            <V22Icon name="upload" size={14} />
            <span>{uiText("Upload")}</span>
          </Link>
          <Link
            to="/documents?bucket=review"
            className="df-btn !min-h-[36px]"
          >
            <V22Icon name="review" size={14} />
            <span>{uiText("Review queue")}</span>
          </Link>
        </div>

        <button
          type="button"
          className="df-btn !min-h-[36px] !text-[12.5px]"
          onClick={resource.refresh}
        >
          <V22Icon name="refresh" size={14} />
          <span>{uiText("Refresh overview")}</span>
        </button>
      </div>

      <ResourceMessage loading={resource.loading} error={resource.error}>
        {resource.data && (
          <div className="space-y-5">
            <div
              className={`grid grid-cols-1 sm:grid-cols-2 ${
                financial ? "lg:grid-cols-3" : "lg:grid-cols-4"
              } gap-3.5`}
            >
              {(financial ? counters : ownCounters).map(([key, name]) => {
                const info = COUNTER_INFO[key];
                const content = (
                  <div className="flex items-center justify-between gap-3">
                    <span className="text-[13px] font-semibold text-[#667085] leading-snug min-w-0 flex-1">
                      {uiText(name)}
                    </span>
                    <strong className="text-[24px] font-extrabold text-[#101828] tabular-nums leading-none shrink-0">
                      {resource.data?.dashboard[key] ?? "—"}
                    </strong>
                  </div>
                );

                return info?.to ? (
                  <Link
                    key={key}
                    to={info.to}
                    className="card-crisp px-4 py-4 block hover:border-[#1D63ED]/45 transition"
                  >
                    {content}
                  </Link>
                ) : (
                  <div key={key} className="card-crisp px-4 py-4">
                    {content}
                  </div>
                );
              })}
            </div>

            {resource.data.analytics && (
              <>
                <p className="text-[12.5px] text-[#667085]">
                  {uiText("Orders without canonical versions:")}{" "}
                  <strong>
                    {resource.data.analytics.orders_without_versions}
                  </strong>
                  {". "}{uiText("These records are excluded from order balances.")}
                </p>

                <Table
                  title={uiText("Effective purchase orders by currency")}
                  columns={[
                    ["currency", "Currency"],
                    ["ordered", "Ordered"],
                    ["invoiced", "Invoiced"],
                    ["remaining", "Remaining"],
                  ]}
                  rows={resource.data.analytics.orders}
                />

                <Table
                  title={uiText("Approved invoice payables by currency")}
                  columns={[
                    ["currency", "Currency"],
                    ["invoice_gross", "Gross"],
                    ["credited", "Credits"],
                    ["paid", "Recorded payments"],
                    ["outstanding", "Outstanding"],
                  ]}
                  rows={resource.data.analytics.payables}
                />

                <p className="text-[12.5px] text-[#667085]">
                  {uiText("These balances are provisional. Reconcile payments and reversals before using them in accounting reports.")}
                </p>

                <Table
                  title={uiText("Open business exceptions")}
                  columns={[
                    ["code", "Code"],
                    ["severity", "Severity"],
                    ["case_count", "Cases"],
                  ]}
                  rows={resource.data.analytics.exceptions}
                />

                <div className="flex flex-wrap items-center gap-2.5">
                  <Link
                    className="df-btn df-btn--primary"
                    to="/operations/business?tab=orders"
                  >
                    {uiText("Purchase orders")}
                  </Link>

                  <Link
                    className="df-btn"
                    to="/operations/business?tab=actions"
                  >
                    {uiText("Financial actions")}
                  </Link>

                  <Link
                    className="df-btn"
                    to="/operations/business?tab=alerts"
                  >
                    {uiText("Business alerts")}
                  </Link>
                </div>
              </>
            )}
          </div>
        )}
      </ResourceMessage>
    </div>
  );
}

function ReportsPanel() {
  const uiText = useUiText();
  const [page, setPage] = useState(1);

  const load = useCallback(
    async (signal: AbortSignal) => {
      const [monthly, suppliers] = await Promise.all([
        apiRequest<{ items: Row[] }>("/analytics/spend/monthly", {
          requiresAuth: true,
          signal,
        }),
        apiRequest<{ items: Row[] }>("/analytics/suppliers", {
          requiresAuth: true,
          signal,
          query: { page, size: 20 },
        }),
      ]);
      return { monthly, suppliers };
    },
    [page],
  );

  const resource = useWorkspaceResource(load);

  return (
    <ResourceMessage loading={resource.loading} error={resource.error}>
      {resource.data && (
        <div className="space-y-5 mb-5">
          <Table
            title={uiText("Monthly approved spend (past 12 months)")}
            columns={[
              ["spend_month", "Month"],
              ["currency", "Currency"],
              ["approved_total", "Approved spend"],
              ["document_count", "Documents"],
            ]}
            rows={resource.data.monthly.items}
          />

          <p className="text-[12.5px] text-[#667085]">
            {uiText(
              "Approved document spend is distinct from posted ledger spend and actual payments.",
            )}
          </p>

          <Table
            title={uiText("Supplier summary")}
            columns={[
              ["supplier_name", "Supplier"],
              ["currency", "Currency"],
              ["spend_12m", "Spend"],
              ["invoice_count", "Invoices"],
              ["open_anomaly_count", "Open anomalies"],
            ]}
            rows={resource.data.suppliers.items}
          />

          <Pager
            page={page}
            hasNext={resource.data.suppliers.items.length === 20}
            setPage={setPage}
          />
        </div>
      )}
    </ResourceMessage>
  );
}

function noteTime(value: string) {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString();
}

function NotificationsPanel() {
  const uiText = useUiText();

  const [page, setPage] = useState(1);
  const [unreadOnly, setUnreadOnly] = useState(false);
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState("");

  const load = useCallback(
    (signal: AbortSignal) =>
      apiRequest<Page<Note> & { unread: number }>("/notifications", {
        requiresAuth: true,
        signal,
        query: {
          page,
          size: 20,
          unread_only: unreadOnly,
        },
      }),
    [page, unreadOnly],
  );

  const resource = useWorkspaceResource(load);

  async function mark(id?: string) {
    if (busy) return;

    setBusy(true);
    setFailure("");

    try {
      await apiRequest(
        id
          ? `/notifications/${encodeURIComponent(id)}/read`
          : "/notifications/read-all",
        {
          requiresAuth: true,
          method: "POST",
          body: {},
        },
      );
      setPage(1);
      resource.refresh();
    } catch (e) {
      setFailure(errorMessage(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="card-crisp p-6 space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3 pb-3 border-b border-[#EAECF0]">
        <label className="inline-flex items-center gap-2 text-[13px] font-semibold text-[#344054] cursor-pointer">
          <input
            type="checkbox"
            checked={unreadOnly}
            onChange={(e) => {
              setUnreadOnly(e.target.checked);
              setPage(1);
            }}
            className="rounded border-[#D0D5DD] text-[#1D63ED]"
          />
          <span>{uiText("Unread only")}</span>
        </label>

        <div className="flex items-center gap-2">
          <button
            type="button"
            className="df-btn !min-h-[34px] !px-3 !text-[12px]"
            disabled={busy || !resource.data?.unread}
            onClick={() => void mark()}
          >
            {uiText("Mark all read")}
          </button>

          <button
            type="button"
            className="df-btn !min-h-[34px] !px-3 !text-[12px]"
            onClick={resource.refresh}
          >
            <V22Icon name="refresh" size={14} />
            <span>{uiText("Refresh")}</span>
          </button>
        </div>
      </div>

      {failure && (
        <p role="alert" className="local-message local-message--error">
          {failure}
        </p>
      )}

      <ResourceMessage loading={resource.loading} error={resource.error}>
        {resource.data && (
          <div className="space-y-3">
            <p
              className="text-[12.5px] font-bold text-[#1D63ED]"
              aria-live="polite"
            >
              {uiText("Unread: ")}
              {resource.data.unread}
            </p>

            {!resource.data.items.length && (
              <div className="py-10 text-center space-y-1">
                <TonedIcon name="bell" tone="slate" className="mx-auto mb-2" />
                <strong className="block text-[14px] font-semibold text-[#101828]">
                  {uiText("No notifications.")}
                </strong>
                <span className="text-[12.5px] text-[#667085]">
                  {uiText(
                    "You're all caught up. Messages about your documents appear here.",
                  )}
                </span>
              </div>
            )}

            <div className="space-y-2.5">
              {resource.data.items.map((note) => (
                <article
                  key={note.id}
                  className={`rounded-xl border p-4 space-y-2 ${
                    note.read
                      ? "border-[#EAECF0] bg-white"
                      : "border-[var(--df-selected-border)] bg-[var(--df-selected-bg)]"
                  }`}
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <h3 className="text-[14px] font-bold text-[#101828] flex items-center gap-2">
                      {!note.read && (
                        <span
                          className="w-2 h-2 rounded-full bg-[#1D63ED]"
                          aria-hidden="true"
                        />
                      )}
                      <span dir="auto">{uiText(note.title)}</span>
                      {!note.read && (
                        <span className="px-2 py-0.5 rounded-full text-[10.5px] font-bold bg-[#1D63ED] text-white">
                          {uiText("New")}
                        </span>
                      )}
                    </h3>

                    <time
                      dateTime={note.at}
                      className="text-[11.5px] text-[#667085]"
                    >
                      {noteTime(note.at)}
                    </time>
                  </div>

                  <p dir="auto" className="text-[13px] text-[#475467]">
                    {uiText(note.body)}
                  </p>

                  <div className="flex flex-wrap items-center gap-2 pt-1">
                    {note.document_id && (
                      <Link
                        className="df-btn !min-h-[32px] !px-3 !text-[12px]"
                        to={`/documents/${encodeURIComponent(note.document_id)}`}
                      >
                        {uiText("Open document")}
                      </Link>
                    )}

                    {!note.read && (
                      <button
                        type="button"
                        className="df-btn !min-h-[32px] !px-3 !text-[12px]"
                        disabled={busy}
                        onClick={() => void mark(note.id)}
                      >
                        {uiText("Mark read")}
                      </button>
                    )}
                  </div>
                </article>
              ))}
            </div>

            <Pager
              page={page}
              hasNext={page * 20 < resource.data.total}
              setPage={setPage}
            />
          </div>
        )}
      </ResourceMessage>
    </section>
  );
}

export default function LiveBusinessPage() {
  const uiText = useUiText();
  const { user } = useAuth();
  const [params, setParams] = useSearchParams();

  const administrator = hasPermission(user, "audit:view");
  const financial = hasPermission(user, "analytics:view");

  const tabs = financial
    ? [
        "overview",
        "orders",
        "actions",
        "reports",
        "alerts",
        "notifications",
        "settings",
      ]
    : ["overview", "notifications", "settings"];

  if (administrator) {
    tabs.push("audit");
  }

  const requested = params.get("tab") ?? "overview";

  if (!tabs.includes(requested)) {
    return (
      <AriesWorkspace active="business" title={uiText("Access denied")}>
        <div className="card-crisp p-6 space-y-4">
          <p role="alert" className="local-message local-message--error">
            {uiText(
              "403 — You do not have permission to access this business view.",
            )}
          </p>
          <Link to="/operations/business" className="df-btn">
            {uiText("Back to overview")}
          </Link>
        </div>
      </AriesWorkspace>
    );
  }

  const tab = tabs.includes(requested) ? requested : "overview";

  const labels: Record<string, string> = {
    overview: "Overview",
    orders: "Purchase Orders",
    actions: "Financial Actions",
    reports: "Reports",
    alerts: "Business Alerts",
    notifications: "Notifications",
    settings: "Settings",
    audit: "Activity Log",
  };

  return (
    <AriesWorkspace
      active="business"
      title={uiText("Business Workspace")}
      description={uiText(
        "Your company's documents, orders, alerts and settings in one place.",
      )}
    >
      <div className="space-y-5">
        <nav className="bw-tabs" aria-label={uiText("Business views")}>
          {tabs.map((name) => (
            <button
              type="button"
              key={name}
              aria-pressed={tab === name}
              className="bw-tab"
              onClick={() => setParams({ tab: name })}
            >
              {uiText(labels[name] ?? name)}
            </button>
          ))}
        </nav>

        {tab === "overview" && (
          <OverviewPanel
            key={`${user?.id}:${financial}`}
            financial={financial}
          />
        )}

        {tab === "orders" && financial && (
          <OrderLedgerPanel key={`${user?.company_id}:${user?.id}`} />
        )}

        {tab === "actions" && financial && (
          <LedgerActionsPanel
            key={`${user?.company_id}:${user?.id}:${user?.role}`}
          />
        )}

        {tab === "reports" && financial && (
          <>
            <ReportsPanel />
            <LiveReportsPanel />
          </>
        )}

        {tab === "alerts" && financial && (
          <BusinessAlertsPanel key={`${user?.company_id}:${user?.id}`} />
        )}

        {tab === "notifications" && <NotificationsPanel key={user?.id} />}

        {tab === "settings" && <AccountPanel key={user?.id} />}

        {tab === "audit" && administrator && <AuditPanel key={user?.id} />}
      </div>
    </AriesWorkspace>
  );
}
