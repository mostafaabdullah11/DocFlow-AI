import { useCallback, useState } from "react";
import { Link } from "react-router-dom";
import { useUiText } from "../context/LanguageContext";
import { useWorkspaceResource } from "../components/workspace/WorkspaceUI";
import { apiRequest } from "../services/api";
import { errorMessage } from "../services/workspaceService";
import { LifecycleBadge, TonedIcon } from "../components/ui";

type Connection = {
  id: string;
  account_label: string;
  readiness: string;
  disconnected_at: string | null;
  last_error_category: string | null;
};

type Status = {
  connections: Connection[];
  last_record_checked_at: string | null;
};

type EtaRecord = {
  id: string;
  official_uuid: string;
  internal_id: string | null;
  issuer_tax_id: string | null;
  receiver_tax_id: string | null;
  record_type: string;
  external_status: string;
  reported_currency: string;
  reported_total: string | null;
  status_checked_at: string | null;
  canonical_document_id: string | null;
  local_approval_status: string | null;
  archived_at: string | null;
};

type Event = {
  id: string;
  old_status: string | null;
  new_status: string;
  observed_at: string;
};

type Page<T> = {
  items: T[];
  page: number;
  size: number;
};

type Filters = {
  status: string;
  direction: string;
  tax_id: string;
  q: string;
};

const empty: Filters = {
  status: "",
  direction: "",
  tax_id: "",
  q: "",
};

const states = ["VALID", "INVALID", "SUBMITTED", "REJECTED", "CANCELLED"];

const day = (offset: number) =>
  new Date(Date.now() + offset * 86400000).toISOString().slice(0, 10);

function Timeline({ record }: { record: EtaRecord }) {
  const uiText = useUiText();
  const [page, setPage] = useState(1);

  const load = useCallback(
    (signal: AbortSignal) =>
      apiRequest<Page<Event>>(
        `/eta/documents/${encodeURIComponent(record.id)}/timeline`,
        {
          requiresAuth: true,
          signal,
          query: { page, size: 50 },
        },
      ),
    [record.id, page],
  );

  const resource = useWorkspaceResource(load);

  return (
    <section className="email-card space-y-4">
      <h2 className="text-[15.5px] font-bold text-[#101828]">
        {uiText("Status history: ")}
        {record.official_uuid}
      </h2>

      {resource.loading && (
        <p role="status" className="text-[13px] text-[#667085]">
          {uiText("Loading history…")}
        </p>
      )}

      {resource.error && (
        <p
          role="alert"
          className="local-message local-message--error flex items-center justify-between gap-2"
        >
          <span>{resource.error}</span>
          <button
            type="button"
            className="df-btn !min-h-[30px]"
            onClick={resource.refresh}
          >
            {uiText("Retry history")}
          </button>
        </p>
      )}

      {resource.data && (
        <>
          {!resource.data.items.length && (
            <p className="text-[13px] text-[#667085]">
              {uiText("No recorded status changes.")}
            </p>
          )}

          <div className="space-y-2">
            {resource.data.items.map((event) => (
              <p
                key={event.id}
                className="rounded-lg border border-[#EAECF0] bg-[#F8FAFC] px-3.5 py-2.5 text-[13px] text-[#344054]"
              >
                {event.observed_at}:{" "}
                <strong className="font-semibold text-[#101828]">
                  {event.old_status ?? "First observation"} → {event.new_status}
                </strong>
              </p>
            ))}
          </div>

          <div className="local-pagination">
            <button
              type="button"
              className="df-btn !min-h-[34px] !px-3 !text-[12px]"
              disabled={page === 1}
              onClick={() => setPage((p) => p - 1)}
            >
              {uiText("Previous history")}
            </button>

            <span className="tabular-nums">
              {uiText("Page ")}
              {page}
            </span>

            <button
              type="button"
              className="df-btn !min-h-[34px] !px-3 !text-[12px]"
              disabled={resource.data.items.length < 50}
              onClick={() => setPage((p) => p + 1)}
            >
              {uiText("Next history")}
            </button>
          </div>
        </>
      )}
    </section>
  );
}

export default function EtaPanel() {
  const uiText = useUiText();

  const loadStatus = useCallback(
    (signal: AbortSignal) =>
      apiRequest<Status>("/eta/sync-status", {
        requiresAuth: true,
        signal,
      }),
    [],
  );

  const status = useWorkspaceResource(loadStatus);

  const [draft, setDraft] = useState<Filters>(empty);
  const [filters, setFilters] = useState<Filters>(empty);
  const [page, setPage] = useState(1);
  const [selected, setSelected] = useState<string | null>(null);
  const [account, setAccount] = useState("");
  const [direction, setDirection] = useState<"Sent" | "Received">("Received");
  const [start, setStart] = useState(() => day(-7));
  const [end, setEnd] = useState(() => day(0));
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");

  const loadRecords = useCallback(
    (signal: AbortSignal) =>
      apiRequest<Page<EtaRecord>>("/eta/documents", {
        requiresAuth: true,
        signal,
        query: {
          page,
          size: 20,
          status: filters.status || undefined,
          direction: filters.direction || undefined,
          tax_id: filters.tax_id || undefined,
          q: filters.q,
        },
      }),
    [page, filters],
  );

  const records = useWorkspaceResource(loadRecords);

  const connections = (status.data?.connections ?? []).filter(
    (c) => !c.disconnected_at,
  );
  const connection =
    connections.find((c) => c.id === account) ?? connections[0];
  const current = records.data?.items.find((r) => r.id === selected);

  async function sync() {
    if (!connection || busy) return;

    setNotice("");

    const from = new Date(`${start}T00:00:00Z`);
    const to = new Date(`${end}T23:59:59Z`);

    if (
      !Number.isFinite(+from) ||
      !Number.isFinite(+to) ||
      to <= from ||
      +to - +from > 30 * 86400000
    ) {
      setNotice("Choose a UTC date range of at most 30 days.");
      return;
    }

    setBusy(true);

    try {
      const result = await apiRequest<{
        observed_records: number;
        status_events: number;
      }>(`/eta/connections/${encodeURIComponent(connection.id)}/sync`, {
        method: "POST",
        requiresAuth: true,
        timeoutMs: 120000,
        body: {
          start: from.toISOString(),
          end: to.toISOString(),
          direction,
        },
      });

      setNotice(
        `Read-only sync completed: ${result.observed_records} observed records, ${result.status_events} status changes.`,
      );
      status.refresh();
      records.refresh();
    } catch (e) {
      setNotice(errorMessage(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="email-inbox" aria-label={uiText("ETA eInvoicing")}>
      <div className="email-card space-y-4">
        <div className="flex items-start justify-between gap-3">
          <div>
            <h2 className="text-[16px] font-bold text-[#101828]">
              {uiText("ETA eInvoicing — read only")}
            </h2>
            <p className="text-[12.5px] text-[#667085] mt-0.5">
              {uiText(
                "External tax status is not local approval or proof of payment. No issuing, cancellation, rejection or payment operations are available.",
              )}
            </p>
          </div>
          <TonedIcon name="building" tone="blue" />
        </div>

        {status.loading && (
          <p role="status" className="text-[13px] text-[#667085]">
            {uiText("Loading ETA connections…")}
          </p>
        )}

        {status.error && (
          <p
            role="alert"
            className="local-message local-message--error flex items-center justify-between gap-2"
          >
            <span>{status.error}</span>
            <button
              type="button"
              className="df-btn !min-h-[30px]"
              onClick={status.refresh}
            >
              {uiText("Retry ETA connections")}
            </button>
          </p>
        )}

        {status.data && (
          <>
            <p className="text-[12.5px] text-[#475467]">
              {uiText("Latest observed record:")}{" "}
              <strong>{status.data.last_record_checked_at ?? "None"}</strong>
            </p>

            {!connection ? (
              <div className="rounded-xl border border-amber-200 bg-amber-50/75 p-4 flex items-start gap-3">
                <TonedIcon name="shield" tone="amber" className="shrink-0 mt-0.5" />
                <div className="space-y-1">
                  <strong className="text-[13px] font-bold text-amber-900 block">
                    {uiText("Provisioned ETA connection required")}
                  </strong>
                  <p className="text-[12.5px] text-amber-800 leading-relaxed">
                    {uiText(
                      "EXTERNAL_ACCESS_PENDING — contact the authorized integration administrator to provision tenant credentials.",
                    )}
                  </p>
                </div>
              </div>
            ) : (
              <form
                className="space-y-4"
                onSubmit={(e) => {
                  e.preventDefault();
                  void sync();
                }}
              >
                <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
                  <label>
                    {uiText("ETA account")}
                    <select
                      value={connection.id}
                      onChange={(e) => setAccount(e.target.value)}
                    >
                      {connections.map((c) => (
                        <option key={c.id} value={c.id}>
                          {c.account_label}
                        </option>
                      ))}
                    </select>
                  </label>

                  <label>
                    {uiText("Sync direction")}
                    <select
                      value={direction}
                      onChange={(e) =>
                        setDirection(e.target.value as "Sent" | "Received")
                      }
                    >
                      <option value="Sent">{uiText("Issued")}</option>
                      <option value="Received">{uiText("Received")}</option>
                    </select>
                  </label>

                  <label>
                    {uiText("From UTC")}
                    <input
                      type="date"
                      required
                      value={start}
                      onChange={(e) => setStart(e.target.value)}
                    />
                  </label>

                  <label>
                    {uiText("To UTC")}
                    <input
                      type="date"
                      required
                      value={end}
                      onChange={(e) => setEnd(e.target.value)}
                    />
                  </label>
                </div>

                <p className="text-[12.5px] text-[#475467]">
                  {uiText("Readiness:")} <strong>{connection.readiness}</strong>
                  {connection.last_error_category &&
                    ` · ${connection.last_error_category}`}
                </p>

                <div className="flex flex-wrap items-center justify-between gap-2">
                  <button
                    className="df-btn df-btn--primary"
                    disabled={busy}
                    type="submit"
                  >
                    {busy ? "Synchronizing…" : "Sync ETA records"}
                  </button>

                  <small className="text-[11.5px] text-[#667085]">
                    {uiText(
                      "Requires deployment-provisioned read-only authorization. Never enter a normal account password here.",
                    )}
                  </small>
                </div>
              </form>
            )}
          </>
        )}

        {notice && (
          <p role="status" className="local-notice">
            {notice}
          </p>
        )}
      </div>

      <div className="email-card space-y-4">
        <h2 className="text-[16px] font-bold text-[#101828]">
          {uiText("Stored ETA documents")}
        </h2>

        <form
          className="space-y-4"
          onSubmit={(e) => {
            e.preventDefault();
            if (draft.direction && !draft.tax_id.trim()) return;
            setSelected(null);
            setPage(1);
            setFilters({ ...draft });
          }}
        >
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            <label>
              {uiText("UUID or internal ID")}
              <input
                value={draft.q}
                maxLength={128}
                onChange={(e) => setDraft((p) => ({ ...p, q: e.target.value }))}
              />
            </label>

            <label>
              {uiText("External status")}
              <select
                value={draft.status}
                onChange={(e) =>
                  setDraft((p) => ({ ...p, status: e.target.value }))
                }
              >
                <option value="">{uiText("All statuses")}</option>
                {states.map((s) => (
                  <option key={s} value={s}>
                    {s}
                  </option>
                ))}
              </select>
            </label>

            <label>
              {uiText("Document direction")}
              <select
                value={draft.direction}
                onChange={(e) =>
                  setDraft((p) => ({ ...p, direction: e.target.value }))
                }
              >
                <option value="">{uiText("All documents")}</option>
                <option value="Sent">{uiText("Issued")}</option>
                <option value="Received">{uiText("Received")}</option>
              </select>
            </label>

            <label>
              {uiText("Tax ID for direction filter")}
              <input
                value={draft.tax_id}
                required={!!draft.direction}
                maxLength={256}
                onChange={(e) =>
                  setDraft((p) => ({ ...p, tax_id: e.target.value }))
                }
              />
            </label>
          </div>

          <button type="submit" className="df-btn df-btn--primary">
            {uiText("Apply ETA filters")}
          </button>
        </form>

        {records.loading && (
          <p role="status" className="text-[13px] text-[#667085]">
            {uiText("Loading ETA documents…")}
          </p>
        )}

        {records.error && (
          <p
            role="alert"
            className="local-message local-message--error flex items-center justify-between gap-2"
          >
            <span>{records.error}</span>
            <button
              type="button"
              className="df-btn !min-h-[30px]"
              onClick={records.refresh}
            >
              {uiText("Retry ETA documents")}
            </button>
          </p>
        )}

        {records.data && (
          <>
            {!records.data.items.length && (
              <div className="rounded-2xl border border-dashed border-[#D0D5DD] bg-[#F8FAFC] py-10 px-6 text-center space-y-2">
                <TonedIcon name="building" tone="slate" className="mx-auto" />
                <p className="text-[13.5px] font-semibold text-[#344054]">
                  {uiText("No stored ETA records match these filters.")}
                </p>
              </div>
            )}

            <div className="space-y-3">
              {records.data.items.map((r) => (
                <article
                  className="rounded-xl border border-[#EAECF0] bg-[#FCFCFD] p-4 space-y-2 text-[13px]"
                  key={r.id}
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <h3
                      dir="auto"
                      className="text-[15px] font-bold text-[#101828]"
                    >
                      {r.internal_id ?? r.official_uuid}
                    </h3>
                    <LifecycleBadge status={r.external_status} />
                  </div>

                  <p className="text-[12px] text-[#667085] font-mono">
                    {uiText("Official UUID: ")}
                    {r.official_uuid}
                  </p>

                  <p>
                    {r.record_type}
                    {uiText(" · External status:")}{" "}
                    <strong>{r.external_status}</strong>
                  </p>

                  <p className="text-[#475467]">
                    {uiText("Issuer: ")}
                    {r.issuer_tax_id ?? "Unknown"}
                    {" · "}
                    {uiText("Receiver: ")}
                    {r.receiver_tax_id ?? "Unknown"}
                  </p>

                  <p className="font-semibold text-[#101828] tabular-nums">
                    {uiText("Reported amount:")} {r.reported_total ?? "Unknown"}{" "}
                    {r.reported_currency}
                  </p>

                  <p className="text-[12px] text-[#667085]">
                    {uiText("Last checked:")} {r.status_checked_at ?? "Unknown"}
                  </p>

                  <p>
                    {uiText("Local approval:")}{" "}
                    {r.local_approval_status ?? "Not linked"}
                    {r.archived_at && " · Archived"}
                  </p>

                  <p className="text-[12px] text-[#667085]">
                    {uiText("Payment: not established by ETA.")}
                  </p>

                  <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-[#EAECF0]">
                    {r.canonical_document_id ? (
                      <Link
                        to={`/documents/${encodeURIComponent(r.canonical_document_id)}`}
                        className="font-semibold text-[#1D63ED] hover:underline"
                      >
                        {uiText("Open linked internal document")}
                      </Link>
                    ) : (
                      <p className="text-[12px] text-amber-700 font-medium">
                        {uiText("Canonical linkage requires human review.")}
                      </p>
                    )}

                    <button
                      type="button"
                      className="df-btn !min-h-[32px] !px-3 !text-[12px]"
                      aria-pressed={selected === r.id}
                      onClick={() => setSelected(r.id)}
                    >
                      {uiText("View status history")}
                    </button>
                  </div>
                </article>
              ))}
            </div>

            <div className="local-pagination">
              <button
                type="button"
                className="df-btn !min-h-[34px] !px-3 !text-[12px]"
                disabled={page === 1}
                onClick={() => {
                  setSelected(null);
                  setPage((p) => p - 1);
                }}
              >
                {uiText("Previous ETA page")}
              </button>

              <span className="tabular-nums">
                {uiText("Page ")}
                {page}
              </span>

              <button
                type="button"
                className="df-btn !min-h-[34px] !px-3 !text-[12px]"
                disabled={records.data.items.length < 20}
                onClick={() => {
                  setSelected(null);
                  setPage((p) => p + 1);
                }}
              >
                {uiText("Next ETA page")}
              </button>
            </div>
          </>
        )}
      </div>

      {current && <Timeline key={current.id} record={current} />}
    </section>
  );
}
