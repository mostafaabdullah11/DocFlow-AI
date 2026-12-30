import { useUiText } from "../context/LanguageContext";
import { useCallback, useEffect, useRef, useState } from "react";
import type { FormEvent, ReactNode } from "react";
import { Link, useSearchParams } from "react-router-dom";
import AriesWorkspace from "../components/layout/AriesWorkspace";
import { useAuth } from "../context/AuthContext";
import { ResourceMessage, WorkspaceNotice, useWorkspaceResource } from "../components/workspace/WorkspaceUI";
import { apiRequest, apiRequestBlob } from "../services/api";
import type { ApiRequestOptions } from "../services/api";
import { errorMessage } from "../services/workspaceService";
import {
  LifecycleBadge,
  RiskBadge,
  SeverityBadge,
  V22Accordion,
  V22HorizontalBars,
  V22MeterBar,
} from "../components/ui";

type Row = Record<string, unknown>;

type Comment = {
  id: string;
  body: string;
  author: string;
  author_id?: string;
  at: string;
};

type Document = {
  id: string;
  name: string;
  number: string | null;
  supplier: string | null;
  date: string | null;
  amount: string | null;
  currency: string | null;
  status: string;
  archived: boolean;
  revision: string;
  document_type: string;
  can_review: boolean;
  can_approve: boolean;
  can_reject: boolean;
  denial: string | null;
  risk_level: string;
  required_steps: number;
  completed_steps: number;
  next_step_roles: string[];
  validation_errors: number;
  low_confidence: number;
  comments: Comment[];
  timeline: Row[];
};

type Queue = {
  items: Document[];
  total: number;
  size: number;
  counters: Record<string, number>;
};

type Note = {
  id: string;
  document_id: string | null;
  title: string;
  code: string;
  at: string;
  read: boolean;
};

type NoteList = {
  items: Note[];
  total: number;
  unread: number;
};

type Preferences = {
  disabled: string[];
  mandatory: string[];
};

type Report = {
  source: string;
  date_basis: string;
  rows: Row[];
  references: string[];
};

type Analytics = {
  balances_as_of_now: Record<string, {
    total: string;
    invoiced: string;
    remaining: string;
  }>;
  monthly: Row[];
  suppliers: Row[];
  orders: Row[];
  outstanding: Row[];
  verifications: Row[];
  source: string;
};

type Forecast = {
  status: string;
  explanation: string;
  forecast: Row[];
  references: string[];
};

type Answer = {
  language: string;
  intent: string;
  answer_text: string;
  explanation: string;
  data: Row[];
  citations: string[];
  source: string;
  suggestions: string[];
  chart_spec: {
    currency: string;
    x: string[];
    y: string[];
  }[] | null;
};

type Suggestion = {
  intent: string;
  en: string;
  ar: string;
};

type MatchInput = {
  invoice: string;
  order: string;
  quantity: string;
  gross: string;
  reason: string;
  target: string | null;
};

type MatchPreview = {
  revision: string;
  before: Row;
  after: Row;
  allocation: Row;
};

const kinds = [
  "spend-by-supplier",
  "monthly-spend",
  "approval-turnaround",
  "extraction-quality",
  "anomalies",
  "po-matching",
];

const codes = [
  "N1", "N2", "N3", "N4", "N5",
  "N6", "N7", "N8", "N9", "N10",
];

function request<T>(path: string, options: ApiRequestOptions = {}) {
  return apiRequest<T>(`/operations${path}`, {
    ...options,
    requiresAuth: true,
  });
}

const post = <T,>(path: string, body: unknown) =>
  request<T>(path, { method: "POST", body });

const text = (value: unknown) =>
  value == null
    ? "—"
    : typeof value === "object"
      ? JSON.stringify(value)
      : String(value);

const pretty = (value: string) => value.replaceAll("_", " ");

function reference(id: string, source = "WORKSPACE_DOCUMENTS") {
  return source !== "SYNTHETIC_LEDGER" &&
    /^[\da-f]{8}-[\da-f]{4}-[\da-f]{4}-[\da-f]{4}-[\da-f]{12}$/i.test(id)
    ? <Link to={`/documents/${encodeURIComponent(id)}`}>{id}</Link>
    : <Link to="/operations/intelligence?view=orders">{id} (ledger reference)</Link>;
}

const NUMERIC_COLUMNS = new Set([
  "gross",
  "amount",
  "total",
  "invoiced",
  "remaining",
  "paid",
  "credits",
  "outstanding",
  "quantity",
  "count",
  "forecast",
  "lower_80",
  "upper_80",
]);

function DataTable({ rows }: { rows: Row[] }) {
  const headers = [...new Set(rows.flatMap(row => Object.keys(row)))];

  if (!rows.length) return <p className="local-empty">No matching records.</p>;

  return (
    <div className="operations-scroll">
      <table>
        <thead>
          <tr>
            {headers.map((h) => (
              <th
                key={h}
                className={NUMERIC_COLUMNS.has(h) ? "text-end" : undefined}
              >
                {pretty(h)}
              </th>
            ))}
          </tr>
        </thead>

        <tbody>
          {rows.map((row, i) => (
            <tr key={i}>
              {headers.map((h) => {
                const raw = row[h];
                const isNumeric = NUMERIC_COLUMNS.has(h);
                const isStatusCol = h === "status" && typeof raw === "string";
                const isRiskCol =
                  (h === "risk_level" || h === "severity") &&
                  typeof raw === "string";

                return (
                  <td
                    key={h}
                    className={
                      isNumeric
                        ? "text-end font-semibold tabular-nums whitespace-nowrap"
                        : undefined
                    }
                    style={
                      isNumeric
                        ? undefined
                        : { whiteSpace: "normal", overflowWrap: "anywhere" }
                    }
                  >
                    {h === "document_id" && typeof raw === "string" ? (
                      reference(raw)
                    ) : isStatusCol ? (
                      <LifecycleBadge status={raw} />
                    ) : isRiskCol ? (
                      <SeverityBadge severity={raw} />
                    ) : isNumeric ? (
                      <bdi>{text(raw)}</bdi>
                    ) : (
                      text(raw)
                    )}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function useMutation(refresh: () => void) {
  const lock = useRef(false);

  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  async function run(
    task: () => Promise<unknown>,
    message = "Operation completed.",
    reload = true,
  ) {
    if (lock.current) return;

    lock.current = true;
    setBusy(true);
    setError("");
    setSuccess("");

    try {
      await task();
      setSuccess(message);

      if (reload) refresh();

    } catch (e) {
      setError(errorMessage(e));

      if (reload) refresh();

    } finally {
      lock.current = false;
      setBusy(false);
    }
  }

  return { busy, error, success, run };
}

function Feedback({ error, success }: { error: string; success: string }) {
  return (
    <>
      {error && (
        <p role="alert" className="local-message local-message--error">
          {error}
        </p>
      )}

      {success && <p role="status">{success}</p>}
    </>
  );
}

function Select({
  label,
  value,
  onChange,
  options,
}: {
  label: string;
  value: string;
  onChange: (v: string) => void;
  options: string[];
}) {
  return (
    <label>
      {label}

      <select value={value} onChange={e => onChange(e.target.value)}>
        {options.map(v => (
          <option key={v} value={v}>{pretty(v)}</option>
        ))}
      </select>
    </label>
  );
}

function Field({
  label,
  value,
  onChange,
  type = "text",
}: {
  label: string;
  value: string;
  onChange: (v: string) => void;
  type?: string;
}) {
  return (
    <label>
      {label}

      <input
        type={type}
        value={value}
        onChange={e => onChange(e.target.value)}
      />
    </label>
  );
}

function QueueDetail({
  doc,
  userId,
  busy,
  run,
  isAdmin,
}: {
  doc: Document;
  userId?: string;
  busy: boolean;
  run: ReturnType<typeof useMutation>["run"];
  isAdmin: boolean;
}) {
  const uiText = useUiText();

  const [reason, setReason] = useState("");
  const [confirm, setConfirm] = useState<string | null>(null);
  const [edit, setEdit] = useState<Comment | null>(null);

  function action(name: string) {
    void run(() =>
      post(`/documents/${doc.id}/actions`, {
        action: name,
        revision: doc.revision,
        reason,
      }),
    );

    setConfirm(null);
  }

  function editComment(deleting: boolean) {
    if (!edit) return;

    void run(() =>
      request(`/comments/${edit.id}`, {
        method: deleting ? "DELETE" : "PATCH",
        body: {
          document_id: doc.id,
          revision: doc.revision,
          text: deleting ? null : reason,
        },
      }),
    );

    setEdit(null);
  }

  return (
    <article className="operations-detail">
      <h3>{doc.name}</h3>

      <Link to={`/documents/${doc.id}`}>Original document</Link>

      {isAdmin && doc.document_type === "INVOICE" && (
        <div className="operations-controls">
          <Link to={`/operations/intelligence?document=${doc.id}`}>
            Review risks and matches
          </Link>

          <button
            disabled={busy}
            onClick={() =>
              void run(
                () => post(`/intelligence/documents/${doc.id}/notify`, {}),
                "Risk notifications evaluated.",
              )
            }
          >
            Evaluate risk alerts
          </button>
        </div>
      )}

      <div className="flex flex-wrap items-center gap-2 text-[12.5px]">
        <LifecycleBadge status={doc.status} />
        <RiskBadge level={doc.risk_level} />
        <span className="font-semibold text-[#344054] tabular-nums">
          Approval {doc.completed_steps}/{doc.required_steps}
        </span>
      </div>

      <p>
        Eligible roles: {doc.next_step_roles.join(", ")}
        {" · "}
        {doc.denial ? pretty(doc.denial) : "Eligible to approve"}
      </p>

      <V22MeterBar
        value={doc.completed_steps}
        max={Math.max(1, doc.required_steps)}
        tone={
          doc.completed_steps >= doc.required_steps && doc.required_steps > 0
            ? "green"
            : "blue"
        }
      />

      <progress
        className="sr-only"
        max={doc.required_steps}
        value={doc.completed_steps}
        aria-label="Approval steps"
      />

      <fieldset disabled={busy} className="operations-fieldset">
        <label>
          {edit ? "Edit comment" : "Comment or action reason"}

          <textarea
            value={reason}
            maxLength={1000}
            dir="auto"
            onChange={e => setReason(e.target.value)}
          />
        </label>

        {edit ? (
          <div className="operations-controls">
            <button
              disabled={!reason.trim()}
              onClick={() => editComment(false)}
            >
              Save comment
            </button>

            <button onClick={() => setEdit(null)}>
              Cancel editing
            </button>
          </div>
        ) : (
          <div className="operations-controls">
            {doc.status !== "APPROVED" && (
              <>
                <button
                  disabled={!doc.can_review}
                  onClick={() => action("review")}
                >{uiText("Mark reviewed")}</button>

                <button
                  disabled={!doc.can_approve}
                  onClick={() => setConfirm("approve")}
                >
                  Approve
                </button>

                <button
                  disabled={!doc.can_reject || reason.trim().length < 10}
                  onClick={() => setConfirm("reject")}
                >
                  Reject
                </button>
              </>
            )}

            <button
              disabled={doc.archived || !reason.trim()}
              onClick={() => action("comment")}
            >
              Add comment
            </button>

            {isAdmin && doc.status === "REJECTED" && !doc.archived && (
              <button onClick={() => setConfirm("reopen")}>
                Reopen
              </button>
            )}

            {isAdmin && !["APPROVED", "UPLOADED", "PROCESSING"].includes(doc.status) && (
              <button onClick={() => setConfirm(doc.archived ? "restore" : "archive")}>
                {doc.archived ? "Restore" : "Archive"}
              </button>
            )}
          </div>
        )}

        {confirm && (
          <div
            className="operations-detail"
            role="group"
            aria-label="Confirm workflow action"
          >
            <p>Confirm {confirm} on {doc.name}?</p>

            <button onClick={() => action(confirm)}>
              Confirm {confirm}
            </button>

            {" "}

            <button onClick={() => setConfirm(null)}>{uiText("Cancel")}</button>
          </div>
        )}

        <h4>Comments</h4>

        {doc.comments.map(c => (
          <div key={c.id}>
            <p dir="auto">{c.author}: {c.body}</p>

            {c.author_id === userId && !doc.archived && (
              <div className="operations-controls">
                <button onClick={() => {
                  setEdit(c);
                  setReason(c.body);
                }}>
                  Edit
                </button>

                <button onClick={() => {
                  if (window.confirm("Delete your comment?")) {
                    void run(() =>
                      request(`/comments/${c.id}`, {
                        method: "DELETE",
                        body: {
                          document_id: doc.id,
                          revision: doc.revision,
                        },
                      }),
                    );
                  }
                }}>
                  Delete
                </button>
              </div>
            )}
          </div>
        ))}
      </fieldset>

      <h4>Timeline</h4>

      <DataTable rows={doc.timeline} />
    </article>
  );
}

function WorkQueue({
  params,
  update,
}: {
  params: URLSearchParams;
  update: (key: string, value: string) => void;
}) {
  const uiText = useUiText();

  const { isAdmin, user } = useAuth();

  const query = params.toString();

  const load = useCallback((signal: AbortSignal) => {
    const p = new URLSearchParams(query);

    return request<Queue>("/work-queue", {
      signal,
      query: {
        search: p.get("q") || "",
        status: p.get("status") || "ALL",
        currency: p.get("currency") || undefined,
        supplier: p.get("supplier") || undefined,
        start: p.get("start") || undefined,
        end: p.get("end") || undefined,
        amount_min: p.get("min") || undefined,
        amount_max: p.get("max") || undefined,
        archive: p.get("archive") || "ACTIVE",
        fixture: p.get("scope") !== "workspace",
        sort: p.get("sort") || "DATE",
        mine: p.get("mine") === "yes",
        page: p.get("page") || 1,
      },
    });
  }, [query]);

  const resource = useWorkspaceResource(load);
  const operation = useMutation(resource.refresh);

  const [checked, setChecked] = useState<string[]>([]);
  const [reason, setReason] = useState("");
  const [bulkResult, setBulkResult] = useState<Row[]>([]);

  const page = Math.max(1, Number(params.get("page")) || 1);

  const set = (key: string, value: string) => {
    setChecked([]);
    update(key, value);
  };

  const data = resource.data;

  const selected = data?.items.find(d => d.id === params.get("document"));

  function bulk(action: "archive" | "restore") {
    const items = data?.items
      .filter(d => checked.includes(d.id))
      .map(d => ({
        id: d.id,
        revision: d.revision,
      })) ?? [];

    if (
      !items.length ||
      !window.confirm(`${action} ${items.length} selected documents?`)
    ) return;

    void operation.run(async () => {
      const result = await post<{ results: Row[] }>("/work-queue/bulk", {
        action,
        items,
        reason,
      });

      setBulkResult(result.results);
      setChecked([]);
    }, "Batch processed; review each result.");
  }

  return (
    <section className="aries-panel operations-panel">
      <h2>Work queue & dashboard</h2>

      <Feedback {...operation} />

      <div className="operations-controls">
        <Select
          label="Document source"
          value={params.get("scope") || "fixture"}
          onChange={v => set("scope", v)}
          options={["fixture", "workspace"]}
        />

        <Field label={uiText("Search")} value={params.get("q") || ""} onChange={v => set("q", v)} />
        <Field label={uiText("Supplier")} value={params.get("supplier") || ""} onChange={v => set("supplier", v)} />
        <Field label="Currency" value={params.get("currency") || ""} onChange={v => set("currency", v.toUpperCase())} />
        <Field label={uiText("From")} type="date" value={params.get("start") || ""} onChange={v => set("start", v)} />
        <Field label={uiText("To")} type="date" value={params.get("end") || ""} onChange={v => set("end", v)} />
        <Field label="Minimum amount" value={params.get("min") || ""} onChange={v => set("min", v)} />
        <Field label="Maximum amount" value={params.get("max") || ""} onChange={v => set("max", v)} />

        <Select
          label={uiText("Status")}
          value={params.get("status") || "ALL"}
          onChange={v => set("status", v)}
          options={[
            "ALL",
            "PENDING_REVIEW",
            "REVIEWED",
            "APPROVED",
            "REJECTED",
            "FAILED",
          ]}
        />

        <Select
          label="Archive"
          value={params.get("archive") || "ACTIVE"}
          onChange={v => set("archive", v)}
          options={["ACTIVE", "ARCHIVED", "ALL"]}
        />

        <Select
          label="Sort"
          value={params.get("sort") || "DATE"}
          onChange={v => set("sort", v)}
          options={["DATE", "STATUS", "AMOUNT"]}
        />

        <label>
          <input
            type="checkbox"
            checked={params.get("mine") === "yes"}
            onChange={e => set("mine", e.target.checked ? "yes" : "")}
          />

          My approval queue
        </label>
      </div>

      <ResourceMessage loading={resource.loading} error={resource.error}>
        {data && (
          <>
            <div className="operations-metrics">
              {Object.entries(data.counters).map(([k, v]) => (
                <article className="operations-detail" key={k}>
                  <strong>{pretty(k)}</strong>
                  <p>{v}</p>
                </article>
              ))}
            </div>

            <div className="operations-scroll">
              <table>
                <thead>
                  <tr>
                    {isAdmin && <th>Select</th>}
                    <th>{uiText("Document")}</th>
                    <th>{uiText("Status")}</th>
                    <th>{uiText("Amount")}</th>
                    <th>{uiText("Approval")}</th>
                  </tr>
                </thead>

                <tbody>
                  {data.items.map(d => (
                    <tr key={d.id}>
                      {isAdmin && (
                        <td>
                          <input
                            type="checkbox"
                            aria-label={`Select ${d.name}`}
                            checked={checked.includes(d.id)}
                            disabled={operation.busy}
                            onChange={e =>
                              setChecked(prev =>
                                e.target.checked
                                  ? [...prev, d.id]
                                  : prev.filter(id => id !== d.id),
                              )
                            }
                          />
                        </td>
                      )}

                      <td>
                        <div className="space-y-0.5">
                          <button
                            className="operations-link"
                            onClick={() => update("document", d.id)}
                          >
                            {d.name}
                          </button>
                          {(d.supplier || d.number) && (
                            <div
                              dir="auto"
                              className="text-[11.5px] text-[#667085] truncate max-w-[260px]"
                            >
                              {[d.number, d.supplier].filter(Boolean).join(" · ")}
                            </div>
                          )}
                        </div>
                      </td>

                      <td>
                        <div className="flex flex-wrap items-center gap-1.5">
                          <LifecycleBadge status={d.status} />
                          {d.risk_level && d.risk_level !== "NONE" && (
                            <RiskBadge level={d.risk_level} />
                          )}
                        </div>
                      </td>
                      <td className="tabular-nums font-semibold whitespace-nowrap">
                        <bdi>
                          {d.amount ?? "—"} {d.currency}
                        </bdi>
                      </td>
                      <td className="tabular-nums min-w-[120px]">
                        <div className="flex items-center gap-2">
                          <span className="font-semibold">
                            {d.completed_steps}/{d.required_steps}
                          </span>
                          <div className="w-16">
                            <V22MeterBar
                              value={d.completed_steps}
                              max={Math.max(1, d.required_steps)}
                              tone={
                                d.completed_steps >= d.required_steps &&
                                d.required_steps > 0
                                  ? "green"
                                  : "blue"
                              }
                            />
                          </div>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            {!data.items.length && <p>No documents match these filters.</p>}

            <div className="local-pagination">
              <button
                type="button"
                className="df-btn !min-h-[34px] !px-3 !text-[12px]"
                disabled={page <= 1}
                onClick={() => set("page", String(page - 1))}
              >{uiText("Previous")}</button>

              <span className="tabular-nums">{uiText("Page ")}{page} · {data.total} matches</span>

              <button
                type="button"
                className="df-btn !min-h-[34px] !px-3 !text-[12px]"
                disabled={page * data.size >= data.total}
                onClick={() => set("page", String(page + 1))}
              >{uiText("Next")}</button>
            </div>

            {isAdmin && (
              <fieldset disabled={operation.busy} className="operations-fieldset">
                <Field label="Batch reason" value={reason} onChange={setReason} />

                <button
                  disabled={!checked.length || reason.trim().length < 10}
                  onClick={() => bulk("archive")}
                >
                  Archive selected
                </button>

                {" "}

                <button
                  disabled={!checked.length || reason.trim().length < 10}
                  onClick={() => bulk("restore")}
                >
                  Restore selected
                </button>
              </fieldset>
            )}

            {selected && (
              <QueueDetail
                key={`${selected.id}:${selected.revision}`}
                doc={selected}
                userId={user?.id}
                isAdmin={isAdmin}
                busy={operation.busy}
                run={operation.run}
              />
            )}
          </>
        )}
      </ResourceMessage>

      {bulkResult.length > 0 && (
        <>
          <h3>Batch results</h3>
          <DataTable rows={bulkResult} />
        </>
      )}
    </section>
  );
}

function NotificationCenter() {
  const uiText = useUiText();

  const [unread, setUnread] = useState(false);
  const [code, setCode] = useState("ALL");
  const [page, setPage] = useState(1);

  const load = useCallback(
    (signal: AbortSignal) =>
      request<NoteList>("/notifications", {
        signal,
        query: {
          unread_only: unread,
          code: code === "ALL" ? undefined : code,
          page,
        },
      }),
    [unread, code, page],
  );

  const resource = useWorkspaceResource(load);

  const loadPrefs = useCallback(
    (signal: AbortSignal) =>
      request<Preferences>("/notification-preferences", { signal }),
    [],
  );

  const prefs = useWorkspaceResource(loadPrefs);

  const operation = useMutation(() => {
    resource.refresh();
    prefs.refresh();
  });

  const refresh = resource.refresh;

  useEffect(() => {
    const timer = window.setInterval(refresh, 30000);

    return () => window.clearInterval(timer);
  }, [refresh]);

  function save(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();

    const fields = new FormData(e.currentTarget);

    void operation.run(() =>
      request("/notification-preferences", {
        method: "PUT",
        body: {
          disabled: codes.filter(c => c !== "N9" && !fields.has(c)),
        },
      }),
    );
  }

  return (
    <section className="aries-panel operations-panel">
      <h2>{uiText("Notifications")}</h2>

      <Feedback {...operation} />

      <div className="operations-controls">
        <label>
          <input
            type="checkbox"
            checked={unread}
            onChange={e => {
              setUnread(e.target.checked);
              setPage(1);
            }}
          />{uiText("Unread only")}</label>

        <Select
          label="Event type"
          value={code}
          options={["ALL", ...codes]}
          onChange={v => {
            setCode(v);
            setPage(1);
          }}
        />
      </div>

      <ResourceMessage loading={resource.loading} error={resource.error}>
        {resource.data && (
          <>
            <p>{resource.data.unread} unread</p>

            <button
              disabled={operation.busy || !resource.data.unread}
              onClick={() =>
                void operation.run(() => post("/notifications/read-all", {}))
              }
            >{uiText("Mark all read")}</button>

            {resource.data.items.map(n => (
              <article className="operations-detail" key={n.id}>
                <strong>{n.title}</strong>

                <p>{n.code} · {n.at} · {n.read ? "Read" : "Unread"}</p>

                {n.document_id && (
                  <Link to={`/documents/${encodeURIComponent(n.document_id)}`}>{uiText("Open document")}</Link>
                )}

                {" "}

                <button
                  disabled={n.read || operation.busy}
                  onClick={() =>
                    void operation.run(() => post(`/notifications/${n.id}/read`, {}))
                  }
                >{uiText("Mark read")}</button>
              </article>
            ))}

            {!resource.data.items.length && <p>{uiText("No notifications.")}</p>}

            <div className="local-pagination">
              <button
                type="button"
                className="df-btn !min-h-[34px] !px-3 !text-[12px]"
                disabled={page <= 1}
                onClick={() => setPage(p => p - 1)}
              >{uiText("Previous")}</button>

              <span className="tabular-nums">{uiText("Page ")}{page}</span>

              <button
                type="button"
                className="df-btn !min-h-[34px] !px-3 !text-[12px]"
                disabled={page * 20 >= resource.data.total}
                onClick={() => setPage(p => p + 1)}
              >{uiText("Next")}</button>
            </div>
          </>
        )}
      </ResourceMessage>

      <h3>{uiText("Notification preferences")}</h3>

      <ResourceMessage loading={prefs.loading} error={prefs.error}>
        {prefs.data && (
          <form onSubmit={save}>
            <fieldset disabled={operation.busy} className="operations-fieldset">
              {codes.map(c => (
                <label key={c}>
                  <input
                    type="checkbox"
                    name={c}
                    defaultChecked={!prefs.data?.disabled.includes(c)}
                    disabled={c === "N9"}
                  />

                  {c}{c === "N9" ? " — mandatory security" : ""}
                </label>
              ))}

              <button>Save preferences</button>
            </fieldset>
          </form>
        )}
      </ResourceMessage>
    </section>
  );
}

function ChartRows({
  rows,
  field,
  value,
}: {
  rows: Row[];
  field: string;
  value: string;
}) {
  const currencies = [...new Set(rows.map(r => String(r.currency)))];

  return (
    <>
      {currencies.map(currency => {
        const selected = rows.filter(r => r.currency === currency);
        const max = Math.max(1, ...selected.map(r => Math.abs(Number(r[value]))));

        return (
          <article className="operations-detail" key={currency}>
            <h4>{currency}</h4>

            <V22HorizontalBars
              rows={selected.map((r) => ({
                label: text(r[field]),
                value: Number(r[value]) || 0,
              }))}
              formatValue={(v) =>
                `${v.toLocaleString("en-US", { maximumFractionDigits: 2 })} ${currency}`
              }
            />

            <div className="sr-only">
              {selected.map((r, i) => (
                <div key={i}>
                  <label>
                    {text(r[field])}: {text(r[value])}
                    <progress
                      max={max}
                      value={Math.abs(Number(r[value]))}
                      aria-label={`${text(r[field])} absolute magnitude`}
                    />
                  </label>
                </div>
              ))}
            </div>
          </article>
        );
      })}
    </>
  );
}

function ReportsPanel() {
  const uiText = useUiText();

  const [kind, setKind] = useState(kinds[0]);
  const [currency, setCurrency] = useState("");
  const [supplier, setSupplier] = useState("");
  const [start, setStart] = useState("");
  const [end, setEnd] = useState("");
  const [fixture, setFixture] = useState(true);

  const load = useCallback(
    (signal: AbortSignal) =>
      request<Report>(`/reports/${kind}`, {
        signal,
        query: {
          currency: currency || undefined,
          supplier: supplier || undefined,
          start: start || undefined,
          end: end || undefined,
          fixture,
        },
      }),
    [kind, currency, supplier, start, end, fixture],
  );

  const resource = useWorkspaceResource(load);

  const loadAnalytics = useCallback(
    (signal: AbortSignal) =>
      request<Analytics>("/analytics/overview", {
        signal,
        query: {
          currency: currency || undefined,
          supplier: supplier || undefined,
          start: start || undefined,
          end: end || undefined,
        },
      }),
    [currency, supplier, start, end],
  );

  const overview = useWorkspaceResource(loadAnalytics);

  const [prediction, setPrediction] = useState<Forecast | null>(null);

  const operation = useMutation(() => {
    resource.refresh();
    overview.refresh();
    setPrediction(null);
  });

  async function download(format: string) {
    const blob = await apiRequestBlob(`/operations/reports/${kind}`, {
      requiresAuth: true,
      query: {
        format,
        currency: currency || undefined,
        supplier: supplier || undefined,
        start: start || undefined,
        end: end || undefined,
        fixture,
      },
    });

    const url = URL.createObjectURL(blob);

    try {
      const a = document.createElement("a");
      a.href = url;
      a.download = `${kind}.${format}`;
      a.click();

    } finally {
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    }
  }

  return (
    <section className="aries-panel operations-panel">
      <h2>Analytics & six reports</h2>

      <p className="operations-warning">
        Financial values are synthetic signed gross postings, not paid amounts.
        Documents and ledger reports are never combined.
      </p>

      <Feedback {...operation} />

      <button
        disabled={operation.busy}
        onClick={() =>
          void operation.run(() => post("/financial/fixtures", {}))
        }
      >
        Load financial test scenario
      </button>

      <fieldset disabled={operation.busy} className="operations-fieldset">
        <div className="operations-controls">
          <Field
            label="Currency"
            value={currency}
            onChange={v => {
              setCurrency(v.toUpperCase());
              setPrediction(null);
            }}
          />

          <Field
            label={uiText("Supplier")}
            value={supplier}
            onChange={v => {
              setSupplier(v);
              setPrediction(null);
            }}
          />

          <Field label={uiText("From")} value={start} onChange={setStart} type="date" />
          <Field label={uiText("To")} value={end} onChange={setEnd} type="date" />

          <Select
            label={uiText("Report")}
            value={kind}
            options={kinds}
            onChange={setKind}
          />

          <label>
            <input
              type="checkbox"
              checked={fixture}
              onChange={e => setFixture(e.target.checked)}
            />

            Use test document records
          </label>
        </div>

        <ResourceMessage loading={overview.loading} error={overview.error}>
          {overview.data && (
            <>
              <h3>Current ledger balances (not date filtered)</h3>

              <DataTable rows={
                Object.entries(overview.data.balances_as_of_now)
                  .map(([c, amounts]) => ({ currency: c, ...amounts }))
              } />

              <h3>Monthly postings</h3>

              <ChartRows
                rows={overview.data.monthly}
                field="month"
                value="gross"
              />

              <h3>Supplier totals</h3>

              <ChartRows
                rows={overview.data.suppliers}
                field="supplier"
                value="gross"
              />

              <h3>Outstanding against recorded fixture evidence</h3>

              <DataTable rows={overview.data.outstanding} />
            </>
          )}
        </ResourceMessage>

        <button
          disabled={currency.length !== 3}
          onClick={() =>
            void operation.run(async () => {
              setPrediction(
                await request<Forecast>("/analytics/forecast", {
                  query: {
                    currency,
                    supplier: supplier || undefined,
                  },
                }),
              );
            }, "Forecast evaluated.", false)
          }
        >
          Run forecast (all available months)
        </button>

        {prediction && (
          <>
            <p>{prediction.status}: {prediction.explanation}</p>

            <DataTable rows={prediction.forecast} />

            <p>References: {prediction.references.join(", ")}</p>
          </>
        )}

        <ResourceMessage loading={resource.loading} error={resource.error}>
          {resource.data && (
            <>
              <h3>{kind}</h3>

              <p>{resource.data.source} · {resource.data.date_basis}</p>

              <DataTable rows={resource.data.rows} />

              <button onClick={() =>
                void operation.run(() => download("csv"), "CSV downloaded.", false)
              }>
                CSV
              </button>

              {" "}

              <button onClick={() =>
                void operation.run(() => download("xlsx"), "XLSX downloaded.", false)
              }>
                XLSX
              </button>

              {" "}

              <button onClick={() => window.print()}>
                Print
              </button>
            </>
          )}
        </ResourceMessage>
      </fieldset>
    </section>
  );
}

function CopilotPanel() {
  const [question, setQuestion] = useState("");

  const [history, setHistory] = useState<{
    question: string;
    answer: Answer;
  }[]>([]);

  const [fixture, setFixture] = useState(true);

  const load = useCallback(
    (signal: AbortSignal) =>
      request<Suggestion[]>("/copilot/suggestions", { signal }),
    [],
  );

  const resource = useWorkspaceResource(load);
  const operation = useMutation(() => {});

  function ask(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();

    const input = question.trim();

    if (!input) return;

    void operation.run(async () => {
      const answer = await post<Answer>("/copilot/query", {
        question: input,
        fixture,
      });

      setHistory(h => [{ question: input, answer }, ...h].slice(0, 20));
    }, "Answer ready.", false);
  }

  return (
    <section className="aries-panel operations-panel">
      <h2>Financial Copilot</h2>

      <p>
        Read-only. Answers are scoped to this company and display their source.
      </p>

      <Feedback {...operation} />

      <form onSubmit={ask}>
        <fieldset className="operations-fieldset" disabled={operation.busy}>
          <label>
            Question

            <textarea
              dir="auto"
              maxLength={500}
              value={question}
              onChange={e => setQuestion(e.target.value)}
              required
            />
          </label>

          <label>
            <input
              type="checkbox"
              checked={fixture}
              onChange={e => setFixture(e.target.checked)}
            />

            Use test document records
          </label>

          <button disabled={!question.trim()}>Ask</button>
        </fieldset>
      </form>

      <ResourceMessage loading={resource.loading} error={resource.error}>
        {resource.data && (
          <V22Accordion title="Suggested questions (English / Arabic)">
            <div className="space-y-2">
              {resource.data.map(s => (
                <div key={s.intent} className="flex flex-wrap gap-2">
                  <button
                    type="button"
                    disabled={operation.busy}
                    onClick={() => setQuestion(s.en)}
                  >
                    {s.en}
                  </button>

                  <button
                    type="button"
                    disabled={operation.busy}
                    onClick={() => setQuestion(s.ar)}
                    dir="rtl"
                  >
                    {s.ar}
                  </button>
                </div>
              ))}
            </div>
          </V22Accordion>
        )}
      </ResourceMessage>

      <button onClick={() => setHistory([])}>
        Clear session history
      </button>

      {history.map((h, i) => (
        <article className="operations-detail" key={i}>
          <h3 dir="auto">{h.question}</h3>

          <p dir="auto">{h.answer.answer_text}</p>

          <p>{h.answer.intent} · {h.answer.source}</p>

          <p>{h.answer.explanation}</p>

          <DataTable rows={h.answer.data} />

          {h.answer.chart_spec?.map(chart => (
            <ChartRows
              key={chart.currency}
              rows={chart.x.map((x, j) => ({
                currency: chart.currency,
                label: x,
                amount: chart.y[j],
              }))}
              field="label"
              value="amount"
            />
          ))}

          <p>
            References: {
              [...new Set(h.answer.citations)].map(id => (
                <span key={id}>
                  {reference(id, h.answer.source)}{" · "}
                </span>
              ))
            }
          </p>

          {h.answer.suggestions.map(q => (
            <button key={q} onClick={() => setQuestion(q)}>{q}</button>
          ))}
        </article>
      ))}
    </section>
  );
}

function ReviewedAllocation({ refresh }: { refresh: () => void }) {
  const operation = useMutation(refresh);

  const [proposal, setProposal] = useState<{
    input: MatchInput;
    preview: MatchPreview;
    decisionKey: string;
    postingKey: string;
    confirmed: boolean;
  } | null>(null);

  function preview(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();

    const fields = new FormData(e.currentTarget);

    const input: MatchInput = {
      invoice: String(fields.get("invoice")),
      order: String(fields.get("order")),
      quantity: String(fields.get("quantity")),
      gross: String(fields.get("gross")),
      reason: String(fields.get("reason")),
      target: String(fields.get("target") || "") || null,
    };

    setProposal(null);

    void operation.run(async () => {
      const preview = await post<MatchPreview>("/financial/match-preview", input);

      setProposal({
        input,
        preview,
        decisionKey: crypto.randomUUID(),
        postingKey: crypto.randomUUID(),
        confirmed: false,
      });
    }, "Preview only; no allocation posted.", false);
  }

  function decide(action: "CONFIRM" | "REJECT") {
    if (!proposal) return;

    void operation.run(async () => {
      await post("/financial/match-decisions", {
        ...proposal.input,
        key: proposal.decisionKey,
        revision: proposal.preview.revision,
        action,
      });

      setProposal(
        action === "CONFIRM"
          ? { ...proposal, confirmed: true }
          : null,
      );

    }, action === "CONFIRM" ? "Decision confirmed, not posted." : "Match rejected.", false);
  }

  function allocate() {
    if (!proposal?.confirmed) return;

    void operation.run(async () => {
      await post("/financial/allocations", {
        ...proposal.input,
        key: proposal.postingKey,
        decision_id: proposal.decisionKey,
      });

      setProposal(null);
    }, "Synthetic allocation posted.");
  }

  return (
    <article className="operations-detail">
      <h3>Reviewed financial match</h3>

      <Feedback {...operation} />

      <form onSubmit={preview} onChange={() => setProposal(null)}>
        <fieldset disabled={operation.busy} className="operations-fieldset">
          <div className="operations-controls">
            {([
              ["invoice", "Invoice line ID"],
              ["order", "PO line ID"],
              ["quantity", "Quantity"],
              ["gross", "Gross"],
              ["reason", "Reason"],
              ["target", "Original posting (credit only)"],
            ] as const).map(([name, label]) => (
              <label key={name}>
                {label}

                <input
                  name={name}
                  required={name !== "target"}
                  minLength={name === "reason" ? 10 : undefined}
                />
              </label>
            ))}
          </div>

          <button>Preview allocation</button>
        </fieldset>
      </form>

      {proposal && (
        <>
          <DataTable rows={[
            {
              stage: "Before",
              gross: proposal.preview.before.gross,
              remaining: proposal.preview.before.remaining,
            },
            {
              stage: "After",
              gross: proposal.preview.after.gross,
              remaining: proposal.preview.after.remaining,
            },
          ]} />

          <DataTable rows={[proposal.preview.allocation]} />

          <p>
            Preview is revision-bound. Nothing is posted until explicit
            confirmation and posting.
          </p>

          {proposal.confirmed ? (
            <button disabled={operation.busy} onClick={allocate}>
              Post confirmed allocation
            </button>
          ) : (
            <div className="operations-controls">
              <button
                disabled={operation.busy}
                onClick={() => decide("CONFIRM")}
              >
                Confirm match
              </button>

              <button
                disabled={operation.busy}
                onClick={() => decide("REJECT")}
              >
                Reject match
              </button>
            </div>
          )}
        </>
      )}
    </article>
  );
}

function FixturePanel() {
  const uiText = useUiText();

  const load = useCallback(
    (signal: AbortSignal) =>
      request<{ rows: Row[]; balanced: boolean }>("/reconciliation", {
        signal,
      }),
    [],
  );

  const resource = useWorkspaceResource(load);
  const operation = useMutation(resource.refresh);

  const [result, setResult] = useState<Row | null>(null);

  const keys = useRef(new Map<string, string>());

  function importLine(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();

    const fields = Object.fromEntries(new FormData(e.currentTarget).entries());

    void operation.run(async () => {
      setResult(
        await post<Row>("/financial/canonical-fixtures", {
          ...fields,
          line_no: Number(fields.line_no),
          due_date: fields.due_date || null,
        }),
      );
    });
  }

  function verify(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();

    const fields = Object.fromEntries(new FormData(e.currentTarget).entries());

    const signature = JSON.stringify(fields);

    let key = keys.current.get(signature);

    if (!key) {
      key = crypto.randomUUID();
      keys.current.set(signature, key);
    }

    void operation.run(async () => {
      setResult(
        await post<Row>("/financial/verified-fixtures", {
          ...fields,
          key,
        }),
      );

      keys.current.delete(signature);
    });
  }

  const inputs: [string, string, string][] = [
    ["id", "Local line ID", ""],
    ["number", "Business document number", ""],
    ["supplier", "Supplier", ""],
    ["tax_identity", "Reviewed synthetic supplier tax ID", ""],
    ["source_id", "Synthetic source reference", ""],
    ["line_no", "Line number", "1"],
    ["currency", "Currency", "EGP"],
    ["uom", "Unit", "EA"],
    ["quantity", "Quantity", ""],
    ["net", "Net after discount", ""],
    ["tax", "Tax", "0"],
    ["discount", "Discount", "0"],
    ["gross", "Gross (net + tax)", ""],
    ["reason", "Review reason (10+ characters)", ""],
  ];

  return (
    <section className="aries-panel operations-panel">
      <h2>Canonical identity & verification fixtures</h2>

      <p className="operations-warning">
        Synthetic test contracts only. No email, ETA, bank or delivery
        provider is called. Never enter actual credentials or treat these
        attestations as verified live records.
      </p>

      <Feedback {...operation} />

      <button
        disabled={operation.busy}
        onClick={() =>
          void operation.run(() => post("/financial/fixtures", {}))
        }
      >
        Load test scenario
      </button>

      <form onSubmit={importLine}>
        <fieldset disabled={operation.busy} className="operations-fieldset">
          <h3>Review synthetic source identity</h3>

          <div className="operations-controls">
            <label>{uiText("Document type")}<select name="kind">
                <option>INVOICE</option>
                <option>PO</option>
                <option>CREDIT</option>
              </select>
            </label>

            <label>
              Source type

              <select name="source_type">
                <option>MANUAL</option>
                <option>EMAIL</option>
                <option>ETA</option>
              </select>
            </label>

            {inputs.map(([name, label, value]) => (
              <label key={name}>
                {label}

                <input
                  name={name}
                  defaultValue={value}
                  required
                  minLength={name === "reason" ? 10 : 1}
                />
              </label>
            ))}

            <label>
              Due date (optional)

              <input name="due_date" type="date" />
            </label>
          </div>

          <button>Confirm synthetic identity</button>
        </fieldset>
      </form>

      <form onSubmit={verify}>
        <fieldset disabled={operation.busy} className="operations-fieldset">
          <h3>Human attestation fixture</h3>

          <div className="operations-controls">
            <label>
              Event

              <select name="kind">
                <option>PAYMENT</option>
                <option>DELIVERY</option>
              </select>
            </label>

            <label>
              Target line ID

              <input name="target" required />
            </label>

            <label>
              Amount / quantity

              <input name="amount" inputMode="decimal" required />
            </label>

            <label>
              Unique synthetic evidence

              <input name="evidence" required />
            </label>

            <label>
              Reason

              <input name="reason" minLength={10} required />
            </label>
          </div>

          <button>Confirm synthetic attestation</button>
        </fieldset>
      </form>

      <ReviewedAllocation refresh={resource.refresh} />

      {result && <DataTable rows={[result]} />}

      <ResourceMessage loading={resource.loading} error={resource.error}>
        {resource.data && (
          <>
            <h3>
              Reconciliation: {
                resource.data.balanced
                  ? "Balanced"
                  : "Review required"
              }
            </h3>

            <DataTable rows={resource.data.rows} />
          </>
        )}
      </ResourceMessage>
    </section>
  );
}

export default function BusinessWorkspacePage() {
  const uiText = useUiText();

  const { isAdmin } = useAuth();

  const [params, setParams] = useSearchParams();

  const allowed = isAdmin
    ? ["work", "notifications", "reports", "copilot", "fixtures"]
    : ["work", "notifications", "copilot"];

  const tab = allowed.includes(params.get("tab") || "")
    ? params.get("tab")!
    : "work";

  function update(key: string, value: string) {
    setParams(old => {
      const next = new URLSearchParams(old);

      if (value) {
        next.set(key, value);
      } else {
        next.delete(key);
      }

      if (!["page", "document"].includes(key)) {
        next.delete("page");
      }

      return next;
    });
  }

  const views: Record<string, ReactNode> = {
    work: <WorkQueue params={params} update={update} />,
    notifications: <NotificationCenter />,
    reports: <ReportsPanel />,
    copilot: <CopilotPanel />,
    fixtures: <FixturePanel />,
  };

  const tabLabels: Record<string, string> = {
    work: "Work Queue",
    notifications: "Notifications",
    reports: "Analytics & Reports",
    copilot: "AI Copilot",
    fixtures: "Verification Fixtures",
  };

  return (
    <AriesWorkspace
      active="business"
      title={uiText("Business Workspace")}
      description="Work queues, notifications, reconciled reports and read-only queries."
    >
      <WorkspaceNotice />

      <div className="financial-operations">
        <nav
          className="operations-tabs"
          aria-label="Business workspace tabs"
        >
          {allowed.map(t => (
            <button
              type="button"
              key={t}
              aria-pressed={tab === t}
              onClick={() => update("tab", t)}
            >
              {uiText(tabLabels[t] ?? pretty(t))}
            </button>
          ))}

          <Link to="/operations">Financial Operations</Link>

          {isAdmin && (
            <>
              <Link to="/operations/intelligence">Order Intelligence</Link>
              <Link to="/operations/business/extended">Extended Workspace</Link>
            </>
          )}
        </nav>

        {views[tab]}
      </div>
    </AriesWorkspace>
  );
}