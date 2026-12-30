import { useUiText } from "../context/LanguageContext";
import { useCallback, useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import { Link, useSearchParams } from "react-router-dom";
import AriesWorkspace from "../components/layout/AriesWorkspace";
import {
  ResourceMessage,
  WorkspaceNotice,
  useWorkspaceResource,
} from "../components/workspace/WorkspaceUI";
import { useAuth } from "../context/AuthContext";
import {
  apiRequest,
  apiRequestBlob,
  ApiClientError,
} from "../services/api";
import type { ApiRequestOptions } from "../services/api";
import { errorMessage } from "../services/workspaceService";
import { LifecycleBadge } from "../components/ui";

type Row = Record<string, unknown>;

type Document = {
  id: string;
  name: string;
  revision: string;
  amount: string | null;
  currency: string | null;
  status: string;
  language: string;
  risk_level: string;
  has_open_flags: boolean;
  can_approve: boolean;
  can_review: boolean;
  can_reject: boolean;
  required_steps: number;
  completed_steps: number;
  next_step_roles: string[];
  denial: string | null;
  timeline: Row[];
  archived: boolean;
};

type Queue = {
  items: Document[];
  total: number;
  size: number;
  counters: Record<string, number>;
};

type Group = {
  id: string;
  number: string;
  supplier: string;
  currency: string;
  revision: string;
  order_status: string;
  gross: string;
  invoiced: string;
  remaining: string;
  progress: string | null;
  invoicing_status: string;
  execution_status: string;
  payment_status: string;
  document_status: string;
  lines: Row[];
  linked_invoices: Row[];
  timeline: Row[];
  references: string[];
};

type Change = {
  revision: string;
  reason: string;
  cancel: boolean;
  changes: Record<string, Record<string, string>>;
};

type Candidate = {
  po_id: string;
  candidate_score: number;
  calibrated_confidence: number;
  ambiguity_margin: number;
  reasons: string[];
  conflicts: string[];
  proposed_line_links: Row[];
};

type Intelligence = {
  revision: string;
  candidates: Candidate[];
  duplicates: {
    candidate_id: string;
    basis: string;
    similarity_score: number;
  }[];
  decisions: {
    kind: string;
    target: string;
    action: string;
  }[];
};

type Comparison = {
  left: {
    name: string;
    items: Row[];
  };
  right: {
    name: string;
    items: Row[];
  };
  fields: Row[];
};

const root = "/operations/extended";

const request = <T,>(
  path: string,
  options: ApiRequestOptions = {},
) => apiRequest<T>(
  path,
  Object.assign(
    {},
    options,
    { requiresAuth: true },
  ),
);

const post = <T,>(
  path: string,
  body: unknown,
) => request<T>(
  path,
  {
    method: "POST",
    body,
  },
);

const label = (value: unknown): string =>
  value == null
    ? "—"
    : typeof value === "object"
      ? JSON.stringify(value)
      : String(value);

const pretty = (value: string) =>
  value.replaceAll("_", " ");

const button = "df-button";
const primary = "df-button df-button-primary";


function Table({
  rows,
}: {
  rows: Row[];
}) {
  if (!rows.length) {
    return <p>No matching records.</p>;
  }

  const keys = Array.from(
    new Set(
      rows.flatMap(row => Object.keys(row)),
    ),
  );

  return (
    <div className="operations-scroll">
      <table>
        <thead>
          <tr>
            {keys.map(k => (
              <th key={k}>{pretty(k)}</th>
            ))}
          </tr>
        </thead>

        <tbody>
          {rows.map((row, i) => (
            <tr key={i}>
              {keys.map(k => {
                const raw = row[k];
                const text = label(raw);
                const isHash =
                  typeof raw === "string" &&
                  /^[0-9a-f]{40,64}$/i.test(raw);
                return (
                  <td
                    key={k}
                    className={
                      isHash
                        ? "whitespace-nowrap"
                        : text.length > 42
                          ? "min-w-[180px] max-w-[320px] break-words"
                          : "whitespace-nowrap"
                    }
                  >
                    {k === "document_id" &&
                    typeof raw === "string" ? (
                      <Link
                        to={`/documents/${raw}`}
                        className="operations-link"
                      >
                        {raw}
                      </Link>
                    ) : isHash ? (
                      <span
                        className="font-mono text-[11.5px] text-[#475467]"
                        title={text}
                      >
                        {text.slice(0, 12)}…
                      </span>
                    ) : (
                      text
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


function useWrite(refresh: () => void) {

  const lock = useRef(false);

  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  async function run(
    task: () => Promise<unknown>,
    reload = true,
  ) {

    if (lock.current) return;

    lock.current = true;

    setBusy(true);
    setError("");
    setMessage("");

    try {

      await task();

      setMessage("Operation completed.");

      if (reload) refresh();

    } catch (e) {

      setError(
        e instanceof ApiClientError && e.status === 409
          ? "Data changed. Review the refreshed state before retrying."
          : errorMessage(e),
      );

      if (
        reload ||
        e instanceof ApiClientError && e.status === 409
      ) {
        refresh();
      }

    } finally {

      lock.current = false;
      setBusy(false);

    }
  }

  return {
    busy,
    message,
    error,
    run,
  };
}


function Feedback({
  state,
}: {
  state: ReturnType<typeof useWrite>;
}) {
  return (
    <>
      {state.error && (
        <p
          role="alert"
          className="local-message local-message--error"
        >
          {state.error}
        </p>
      )}

      {state.message && (
        <p role="status">
          {state.message}
        </p>
      )}
    </>
  );
}


function Filter({
  name,
  params,
  set,
  options,
}: {
  name: string;
  params: URLSearchParams;
  set: (key: string, value: string) => void;
  options?: string[];
}) {
  return (
    <label className="capitalize">
      {pretty(name)}

      {options ? (
        <select
          value={params.get(name) || options[0]}
          onChange={e => set(name, e.target.value)}
        >
          {options.map(v => (
            <option key={v}>
              {v}
            </option>
          ))}
        </select>
      ) : (
        <input
          type={
            name === "start" || name === "end"
              ? "date"
              : "text"
          }
          value={params.get(name) || ""}
          onChange={e => set(name, e.target.value)}
        />
      )}
    </label>
  );
}


const denial: Record<string, string> = {
  SOD_UPLOADER:
    "You uploaded this document; another approver is required.",

  SOD_REVIEWER:
    "You reviewed this document; another approver is required.",

  SECOND_APPROVER_MUST_DIFFER:
    "The next approver must be a different person.",

  LIMIT_EXCEEDED:
    "The amount exceeds your approval limit.",

  ADMIN_REQUIRED_HIGH_RISK:
    "High risk requires an administrator or owner.",

  ADMIN_REQUIRED_FOREIGN_CURRENCY:
    "Foreign currency requires an administrator or owner.",

  PRECONDITIONS_FAILED:
    "Review the current extraction and validation evidence again.",

  RISK_REVIEW_REQUIRED:
    "Resolve high-risk signals before approval.",

  NOT_REVIEWED:
    "The document is not ready for approval.",
};


function Approval({
  doc,
  refresh,
}: {
  doc: Document;
  refresh: () => void;
}) {
  const uiText = useUiText();


  const state = useWrite(refresh);

  const [reason, setReason] = useState("");
  const [confirm, setConfirm] = useState("");

  return (
    <article className="df-card">

      <h3 className="font-semibold">
        {doc.name}
      </h3>

      <p>{uiText("Approval ")}{doc.completed_steps}{uiText(" of ")}{doc.required_steps};
        next roles: {doc.next_step_roles.join(", ")}
      </p>

      <progress
        max={doc.required_steps}
        value={doc.completed_steps}
        aria-label="Approval progress"
      />

      <p>
        {doc.denial
          ? denial[doc.denial] || pretty(doc.denial)
          : "Eligible to approve"}
      </p>

      <Table rows={doc.timeline} />

      <Feedback state={state} />

      <label>
        Reason

        <textarea
          dir="auto"
          value={reason}
          maxLength={1000}
          onChange={e => {
            setReason(e.target.value);
            setConfirm("");
          }}
        />
      </label>

      <div className="operations-controls">

        <button
          className={button}
          disabled={state.busy || !doc.can_review}
          onClick={() => setConfirm("review")}
        >{uiText("Mark reviewed")}</button>

        <button
          className={primary}
          disabled={state.busy || !doc.can_approve}
          onClick={() => setConfirm("approve")}
        >
          Approve
        </button>

        <button
          className={button}
          disabled={
            state.busy ||
            !doc.can_reject ||
            reason.trim().length < 10
          }
          onClick={() => setConfirm("reject")}
        >
          Reject
        </button>

        <Link
          className={button}
          to={`/operations/business?tab=work&document=${doc.id}`}
        >
          Comments and archive
        </Link>

        <Link
          className={button}
          to={`/documents/${doc.id}`}
        >
          Original document
        </Link>
      </div>

      {confirm && (
        <div
          className="operations-detail"
          role="group"
          aria-label="Confirm approval action"
        >
          <p>Confirm {confirm}?</p>

          <button
            className={primary}
            disabled={state.busy}
            onClick={() => {
              const action = confirm;

              setConfirm("");

              void state.run(() =>
                post(
                  `/documents/${doc.id}/${action}`,
                  {
                    revision: doc.revision,
                    reason,
                  },
                ),
              );
            }}
          >
            Confirm {confirm}
          </button>

          <button
            className={button}
            onClick={() => setConfirm("")}
          >{uiText("Cancel")}</button>
        </div>
      )}

    </article>
  );
}


function Documents({
  params,
  set,
}: {
  params: URLSearchParams;
  set: (key: string, value: string) => void;
}) {
  const uiText = useUiText();


  const { isAdmin } = useAuth();

  const query = params.toString();

  const load = useCallback(
    (signal: AbortSignal) => {
      const p = new URLSearchParams(query);

      return request<Queue>(
        `${root}/documents`,
        {
          signal,
          query: {
            search: p.get("search"),
            currency: p.get("currency") || undefined,
            supplier: p.get("supplier") || undefined,
            status: p.get("status") || "ALL",
            archive: p.get("archive") || "ACTIVE",
            risk: p.get("risk") || "ALL",
            language: p.get("language") || "ALL",
            start: p.get("start") || undefined,
            end: p.get("end") || undefined,
            amount_min: p.get("amount_min") || undefined,
            amount_max: p.get("amount_max") || undefined,
            uploader: p.get("uploader") || undefined,
            flags: p.get("flags") === "yes",
            mine: p.get("mine") === "yes",
            fixture: p.get("scope") !== "workspace",
            sort: p.get("sort") || "DATE",
            page: p.get("page") || 1,
          },
        },
      );
    },
    [query],
  );

  const resource = useWorkspaceResource(load);
  const state = useWrite(resource.refresh);

  const [selected, setSelected] = useState<string[]>([]);
  const [reason, setReason] = useState("");
  const [results, setResults] = useState<Row[]>([]);

  const page = Math.max(
    1,
    Number(params.get("page")) || 1,
  );

  const row = resource.data?.items.find(
    d => d.id === params.get("document"),
  );

  function filter(k: string, v: string) {
    setSelected([]);
    set(k, v);
  }

  async function batch(action: string) {
    const items = resource.data?.items
      .filter(d => selected.includes(d.id))
      .map(d => ({
        id: d.id,
        revision: d.revision,
      })) || [];

    if (
      !items.length ||
      !window.confirm(`${action} ${items.length} documents?`)
    ) return;

    await state.run(async () => {

      const r = await post<{
        results: Row[];
        export_ids: string[];
      }>(
        `${root}/documents/bulk`,
        {
          action,
          items,
          reason,
        },
      );

      setResults(r.results);
      setSelected([]);

      if (action === "export" && r.export_ids.length) {

        const blob = await apiRequestBlob(
          `${root}/documents/export`,
          {
            requiresAuth: true,
            method: "POST",
            body: {
              ids: r.export_ids,
              format: "csv",
            },
          },
        );

        const url = URL.createObjectURL(blob);

        const a = document.createElement("a");

        a.href = url;
        a.download = "docflow-selection.csv";

        a.click();

        window.setTimeout(
          () => URL.revokeObjectURL(url),
          1000,
        );
      }

    });
  }

  return (
    <section className="df-card operations-panel">

      <h2>Document management and approval queue</h2>

      <Feedback state={state} />

      <div className="operations-controls">

        {[
          "search",
          "supplier",
          "currency",
          "start",
          "end",
          "amount_min",
          "amount_max",
          "uploader",
        ].map(name => (
          <Filter
            key={name}
            name={name}
            params={params}
            set={filter}
          />
        ))}

        <Filter
          name="scope"
          params={params}
          set={filter}
          options={["fixture", "workspace"]}
        />

        <Filter
          name="risk"
          params={params}
          set={filter}
          options={[
            "ALL",
            "LOW",
            "MEDIUM",
            "HIGH",
            "NOT_EVALUATED",
          ]}
        />

        <Filter
          name="language"
          params={params}
          set={filter}
          options={[
            "ALL",
            "AR",
            "EN",
            "MIXED",
            "UNKNOWN",
          ]}
        />

        <Filter
          name="status"
          params={params}
          set={filter}
          options={[
            "ALL",
            "UPLOADED",
            "PROCESSING",
            "PENDING_REVIEW",
            "REVIEWED",
            "APPROVED",
            "REJECTED",
            "FAILED",
            "DUPLICATE",
            "PROCESSED",
            "REVIEW_REQUIRED",
          ]}
        />

        <Filter
          name="archive"
          params={params}
          set={filter}
          options={[
            "ACTIVE",
            "ARCHIVED",
            "ALL",
          ]}
        />

        <Filter
          name="sort"
          params={params}
          set={filter}
          options={[
            "DATE",
            "AMOUNT",
            "STATUS",
            "RISK",
          ]}
        />

        <label>
          <input
            type="checkbox"
            checked={params.get("flags") === "yes"}
            onChange={e =>
              filter(
                "flags",
                e.target.checked ? "yes" : "",
              )
            }
          />

          Open flags only
        </label>

        <label>
          <input
            type="checkbox"
            checked={params.get("mine") === "yes"}
            onChange={e =>
              filter(
                "mine",
                e.target.checked ? "yes" : "",
              )
            }
          />

          My approvals only
        </label>

      </div>

      <ResourceMessage
        loading={resource.loading}
        error={resource.error}
      >

        {resource.data && (
          <>

            <div className="operations-metrics">
              {Object.entries(resource.data.counters)
                .map(([key, value]) => (

                <article className="df-card" key={key}>
                  <p>{pretty(key)}</p>

                  <strong className="df-kpi-value">
                    {value}
                  </strong>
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
                    <th>{uiText("Risk")}</th>
                    <th>{uiText("Language")}</th>
                    <th>{uiText("Amount")}</th>
                  </tr>
                </thead>

                <tbody>
                  {resource.data.items.map(d => (
                    <tr key={d.id}>

                      {isAdmin && (
                        <td>
                          <input
                            type="checkbox"
                            aria-label={`Select ${d.name}`}
                            checked={selected.includes(d.id)}
                            onChange={e =>
                              setSelected(prev =>
                                e.target.checked
                                  ? prev.concat(d.id)
                                  : prev.filter(id => id !== d.id),
                              )
                            }
                          />
                        </td>
                      )}

                      <td>
                        <button
                          className="operations-link"
                          onClick={() =>
                            set("document", d.id)
                          }
                        >
                          {d.name}
                        </button>
                      </td>

                      <td><LifecycleBadge status={d.status} /></td>
                      <td>{pretty(d.risk_level)}</td>
                      <td>{d.language}</td>

                      <td className="tabular-nums">
                        {d.amount ?? "—"} {d.currency}
                      </td>
                    </tr>
                  ))}
                </tbody>

              </table>
            </div>

            {!resource.data.items.length && (
              <p>No matching documents.</p>
            )}

            <div className="local-pagination">

              <button
                type="button"
                className="df-btn !min-h-[34px] !px-3 !text-[12px]"
                disabled={page <= 1}
                onClick={() =>
                  filter("page", String(page - 1))
                }
              >{uiText("Previous")}</button>

              <span className="tabular-nums">{uiText("Page ")}{page} · {resource.data.total}
              </span>

              <button
                type="button"
                className="df-btn !min-h-[34px] !px-3 !text-[12px]"
                disabled={
                  page * resource.data.size >= resource.data.total
                }
                onClick={() =>
                  filter("page", String(page + 1))
                }
              >{uiText("Next")}</button>
            </div>

            {isAdmin && (
              <fieldset
                disabled={state.busy}
                className="operations-fieldset"
              >
                <label>
                  Batch reason

                  <input
                    value={reason}
                    onChange={e => setReason(e.target.value)}
                  />
                </label>

                <div className="operations-controls">

                  {[
                    "archive",
                    "restore",
                    "reprocess",
                    "export",
                  ].map(a => (

                    <button
                      key={a}
                      disabled={
                        !selected.length ||
                        reason.trim().length < 10
                      }
                      onClick={() => void batch(a)}
                    >
                      {pretty(a)} selected
                    </button>

                  ))}
                </div>
              </fieldset>
            )}

            {row && (
              <Approval
                key={`${row.id}:${row.revision}`}
                doc={row}
                refresh={resource.refresh}
              />
            )}

          </>
        )}

      </ResourceMessage>

      {results.length > 0 && (
        <Table rows={results} />
      )}

    </section>
  );
}


function PreviewImage({
  id,
}: {
  id: string;
}) {

  const [url, setUrl] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {

    const c = new AbortController();

    let object = "";

    apiRequestBlob(
      `/documents/${id}/preview/1`,
      {
        requiresAuth: true,
        signal: c.signal,
      },
    )
      .then(blob => {
        if (!c.signal.aborted) {
          object = URL.createObjectURL(blob);
          setUrl(object);
        }
      })
      .catch(e => {
        if (!c.signal.aborted) {
          setError(errorMessage(e));
        }
      });

    return () => {
      c.abort();

      if (object) {
        URL.revokeObjectURL(object);
      }
    };

  }, [id]);

  return error
    ? <p role="alert">{error}</p>
    : url
      ? (
        <img
          src={url}
          alt="First page of original document"
          className="w-full rounded-xl"
        />
      )
      : <p role="status">Loading preview…</p>;
}


function Compare({
  left,
  right,
}: {
  left: string;
  right: string;
}) {

  const load = useCallback(
    (signal: AbortSignal) =>
      request<Comparison>(
        `${root}/compare/${left}/${right}`,
        { signal },
      ),
    [left, right],
  );

  const resource = useWorkspaceResource(load);

  return (
    <ResourceMessage
      loading={resource.loading}
      error={resource.error}
    >

      {resource.data && (
        <>

          <div className="operations-metrics">

            <article className="df-card">
              <h3>{resource.data.left.name}</h3>

              <PreviewImage
                key={left}
                id={left}
              />
            </article>

            <article className="df-card">
              <h3>{resource.data.right.name}</h3>

              <PreviewImage
                key={right}
                id={right}
              />
            </article>

          </div>

          <Table rows={resource.data.fields} />

          <h4>
            Line differences by row index
            (not semantic alignment)
          </h4>

          <Table rows={
            Array.from(
              {
                length: Math.max(
                  resource.data.left.items.length,
                  resource.data.right.items.length,
                ),
              },
              (_, i) => ({
                row: i + 1,
                left: resource.data?.left.items[i],
                right: resource.data?.right.items[i],
                different:
                  JSON.stringify(resource.data?.left.items[i]) !==
                  JSON.stringify(resource.data?.right.items[i]),
              }),
            )
          } />

        </>
      )}

    </ResourceMessage>
  );
}


function CandidateReview({
  id,
}: {
  id: string;
}) {
  const uiText = useUiText();


  const load = useCallback(
    (signal: AbortSignal) =>
      request<Intelligence>(
        `/operations/intelligence/documents/${id}`,
        { signal },
      ),
    [id],
  );

  const resource = useWorkspaceResource(load);

  const state = useWrite(resource.refresh);

  const [reason, setReason] = useState("");
  const [selected, setSelected] = useState("");

  function decide(
    kind: string,
    target: string,
    action: string,
  ) {
    const data = resource.data;

    if (
      !data ||
      !window.confirm(
        `${action} this evidence? No financial posting will occur.`,
      )
    ) return;

    void state.run(() =>
      post(
        `/operations/intelligence/documents/${id}/decisions`,
        {
          kind,
          target,
          action,
          reason,
          revision: data.revision,
        },
      ),
    );
  }

  return (
    <ResourceMessage
      loading={resource.loading}
      error={resource.error}
    >

      {resource.data && (
        <>

          <Feedback state={state} />

          <label>
            Review reason

            <textarea
              dir="auto"
              value={reason}
              onChange={e => setReason(e.target.value)}
            />
          </label>

          <h3>Top three PO suggestions</h3>

          <div className="operations-metrics">

            {resource.data.candidates.slice(0, 3).map(c => (

              <article className="df-card" key={c.po_id}>

                <Link to={`/documents/${c.po_id}`}>
                  {c.po_id}
                </Link>

                <p>
                  Score {(c.candidate_score * 100).toFixed(1)}%
                </p>

                <progress
                  max={1}
                  value={c.candidate_score}
                  aria-label="Candidate score"
                />

                <p>
                  Confidence {(c.calibrated_confidence * 100).toFixed(1)}%
                  {" · ambiguity margin "}
                  {(c.ambiguity_margin * 100).toFixed(1)}%
                </p>

                <p>{c.reasons.join(", ")}</p>

                <p>
                  Conflicts: {c.conflicts.join(", ") || "None detected"}
                </p>

                <Table rows={c.proposed_line_links} />

                <div className="operations-controls">

                  <button
                    onClick={() => setSelected(c.po_id)}
                  >
                    Compare source
                  </button>

                  <button
                    disabled={
                      state.busy ||
                      reason.trim().length < 10 ||
                      !!c.conflicts.length ||
                      resource.data?.decisions.some(
                        d =>
                          d.kind === "candidate" &&
                          (
                            d.target === c.po_id ||
                            d.action === "ACCEPT"
                          ),
                      )
                    }
                    onClick={() =>
                      decide(
                        "candidate",
                        c.po_id,
                        "ACCEPT",
                      )
                    }
                  >
                    Accept suggestion
                  </button>

                  <button
                    disabled={
                      state.busy ||
                      reason.trim().length < 10 ||
                      resource.data?.decisions.some(
                        d =>
                          d.kind === "candidate" &&
                          d.target === c.po_id,
                      )
                    }
                    onClick={() =>
                      decide(
                        "candidate",
                        c.po_id,
                        "DISMISS",
                      )
                    }
                  >{uiText("Dismiss")}</button>

                </div>
              </article>

            ))}

          </div>

          <h3>Duplicate comparison</h3>

          {resource.data.duplicates.map(d => (

            <article
              className="operations-detail"
              key={d.candidate_id}
            >

              <p>
                {d.basis}
                {" · "}
                {(d.similarity_score * 100).toFixed(1)}%
              </p>

              <button
                onClick={() =>
                  setSelected(d.candidate_id)
                }
              >
                Compare duplicate
              </button>

              <button
                disabled={
                  state.busy ||
                  reason.trim().length < 10 ||
                  resource.data?.decisions.some(
                    r =>
                      r.kind === "duplicate" &&
                      r.target === d.candidate_id,
                  )
                }
                onClick={() =>
                  decide(
                    "duplicate",
                    d.candidate_id,
                    "RESOLVE",
                  )
                }
              >
                Resolve
              </button>

              <button
                disabled={
                  state.busy ||
                  reason.trim().length < 10 ||
                  resource.data?.decisions.some(
                    r =>
                      r.kind === "duplicate" &&
                      r.target === d.candidate_id,
                  )
                }
                onClick={() =>
                  decide(
                    "duplicate",
                    d.candidate_id,
                    "DISMISS",
                  )
                }
              >{uiText("Dismiss")}</button>

            </article>

          ))}

          {selected && (
            <Compare
              key={`${id}:${selected}`}
              left={id}
              right={selected}
            />
          )}

          <p>
            Suggestions are advisory; use the
            reviewed allocation workflow to post.
          </p>

          <Link
            className={button}
            to="/operations/business?tab=fixtures"
          >
            Manual reviewed allocation
          </Link>

          <Link
            className={button}
            to={`/operations/intelligence?document=${id}`}
          >
            Risk signals and decisions
          </Link>

        </>
      )}

    </ResourceMessage>
  );
}


function Matching() {
  const uiText = useUiText();


  const [id, setId] = useState("");

  const load = useCallback(
    (signal: AbortSignal) =>
      request<{
        id: string;
        name: string;
      }[]>(
        "/operations/intelligence/documents",
        { signal },
      ),
    [],
  );

  const resource = useWorkspaceResource(load);

  return (
    <section className="df-card operations-panel">

      <h2>Matching workstation</h2>

      <ResourceMessage
        loading={resource.loading}
        error={resource.error}
      >

        {resource.data && (
          <>
            <label>{uiText("Invoice")}<select
                value={id}
                onChange={e => setId(e.target.value)}
              >
                <option value="">
                  Select invoice
                </option>

                {resource.data.map(d => (
                  <option key={d.id} value={d.id}>
                    {d.name}
                  </option>
                ))}
              </select>
            </label>

            {id && (
              <CandidateReview
                key={id}
                id={id}
              />
            )}

          </>
        )}

      </ResourceMessage>

    </section>
  );
}


function OrderDetail({
  group,
  refresh,
}: {
  group: Group;
  refresh: () => void;
}) {

  const state = useWrite(refresh);

  const [proposal, setProposal] = useState<{
    input: Change;
    after: Group;
  } | null>(null);

  const [lineId, setLineId] = useState(
    String(
      group.lines.find(
        l => l.order_status === "ACTIVE",
      )?.id || "",
    ),
  );

  const line = group.lines.find(
    l => l.id === lineId,
  );

  const [cancel, setCancel] = useState(false);

  function preview(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();

    const fields = new FormData(e.currentTarget);

    const changes: Change["changes"] = {};

    if (!cancel && line) {
      changes[lineId] = Object.fromEntries(
        [
          "quantity",
          "gross",
          "net",
          "tax",
          "discount",
        ].map(k => [
          k,
          String(fields.get(k)),
        ]),
      );
    }

    const input = {
      revision: group.revision,
      reason: String(fields.get("reason")),
      cancel,
      changes,
    };

    setProposal(null);

    void state.run(async () => {

      const result = await post<{
        after: Group;
      }>(
        `${root}/orders/${group.id}/change/preview`,
        input,
      );

      setProposal({
        input,
        after: result.after,
      });

    }, false);
  }

  return (
    <article className="df-card">

      <h3 className="font-semibold">
        {group.number} · {group.supplier}
      </h3>

      <p>
        Gross {group.gross}
        {" · Invoiced "}
        {group.invoiced}
        {" · Remaining "}
        {group.remaining}
        {" "}
        {group.currency}
      </p>

      <p>
        {group.invoicing_status}
        {" · "}
        {group.execution_status}
        {" · "}
        {group.payment_status}
        {" · "}
        {group.document_status}
      </p>

      {group.progress !== null && (
        <progress
          max={100}
          value={
            Math.min(
              100,
              Math.max(0, Number(group.progress)),
            )
          }
          aria-label="Posted invoicing progress"
        />
      )}

      <Table rows={
        group.lines.map(l =>
          Object.fromEntries(
            [
              "id",
              "line_no",
              "quantity",
              "invoiced_quantity",
              "remaining_quantity",
              "uom",
              "net",
              "tax",
              "discount",
              "gross",
              "invoiced",
              "remaining",
              "version",
            ].map(k => [k, l[k]]),
          ),
        )
      } />

      <h4>
        Linked invoice balances
        (not PO-specific payments)
      </h4>

      <Table rows={group.linked_invoices} />

      <h4>Version and posting timeline</h4>

      <Table rows={group.timeline} />

      <p>
        References: {group.references.join(", ") || "None"}
      </p>

      <Link
        className={button}
        to="/operations/business?tab=fixtures"
      >
        Verified fixture events and allocation
      </Link>

      <Feedback state={state} />

      {group.order_status !== "CANCELLED" && (
        <form
          onSubmit={preview}
          onChange={() => setProposal(null)}
        >

          <fieldset
            disabled={state.busy}
            className="operations-fieldset"
          >

            <label>
              <input
                type="checkbox"
                checked={cancel}
                onChange={e => setCancel(e.target.checked)}
              />

              Cancel entire order
            </label>

            {!cancel && (
              <>

                <label>
                  Active line

                  <select
                    value={lineId}
                    onChange={e => setLineId(e.target.value)}
                  >

                    {group.lines
                      .filter(l => l.order_status === "ACTIVE")
                      .map(l => (

                      <option
                        key={String(l.id)}
                        value={String(l.id)}
                      >
                        {String(l.id)}
                      </option>

                    ))}

                  </select>
                </label>

                {line && (
                  <div
                    key={lineId}
                    className="operations-controls"
                  >

                    {[
                      "quantity",
                      "net",
                      "tax",
                      "discount",
                      "gross",
                    ].map(k => (

                      <label key={k}>
                        {k}

                        <input
                          name={k}
                          defaultValue={label(line[k])}
                          inputMode="decimal"
                          required
                        />
                      </label>

                    ))}
                  </div>
                )}

              </>
            )}

            <label>
              Reason

              <input
                name="reason"
                required
                minLength={10}
                maxLength={500}
              />
            </label>

            <button className={button}>
              Preview change
            </button>

          </fieldset>

        </form>
      )}

      {proposal && (
        <div className="operations-detail">

          <Table rows={[
            {
              stage: "Before",
              gross: group.gross,
              invoiced: group.invoiced,
              remaining: group.remaining,
            },
            {
              stage: "After",
              gross: proposal.after.gross,
              invoiced: proposal.after.invoiced,
              remaining: proposal.after.remaining,
            },
          ]} />

          <p>
            Preview only; linked postings remain unchanged.
          </p>

          <button
            className={primary}
            disabled={state.busy}
            onClick={() =>
              void state.run(async () => {
                await post(
                  `${root}/orders/${group.id}/change/apply`,
                  proposal.input,
                );

                setProposal(null);
              })
            }
          >
            Confirm change
          </button>

          <button onClick={() => setProposal(null)}>
            Discard
          </button>

        </div>
      )}

    </article>
  );
}


function Orders({
  params,
  set,
}: {
  params: URLSearchParams;
  set: (key: string, value: string) => void;
}) {
  const uiText = useUiText();


  const query = params.toString();

  const load = useCallback(
    (signal: AbortSignal) => {

      const p = new URLSearchParams(query);

      return request<{
        items: Group[];
        total: number;
      }>(
        `${root}/orders`,
        {
          signal,
          query: {
            q: p.get("q") || "",
            currency: p.get("currency") || undefined,
            status: p.get("order_status") || "ALL",
            invoicing: p.get("invoicing") || "ALL",
            source: p.get("source") || "ALL",
            page: p.get("page") || 1,
          },
        },
      );
    },
    [query],
  );

  const resource = useWorkspaceResource(load);

  const state = useWrite(resource.refresh);

  const page = Math.max(
    1,
    Number(params.get("page")) || 1,
  );

  const selected = resource.data?.items.find(
    g => g.id === params.get("order"),
  );

  return (
    <section className="df-card operations-panel">

      <h2>Multi-line purchase orders</h2>

      <p>Synthetic posted ledger only.</p>

      <Feedback state={state} />

      <button
        onClick={() =>
          void state.run(
            () => post("/operations/financial/fixtures", {}),
          )
        }
      >
        Load test scenario
      </button>

      <div className="operations-controls">

        <Filter
          name="q"
          params={params}
          set={set}
        />

        <Filter
          name="currency"
          params={params}
          set={set}
        />

        <Filter
          name="order_status"
          params={params}
          set={set}
          options={[
            "ALL",
            "ACTIVE",
            "CANCELLED",
          ]}
        />

        <Filter
          name="invoicing"
          params={params}
          set={set}
          options={[
            "ALL",
            "NOT_INVOICED",
            "PARTIALLY_INVOICED",
            "FULLY_INVOICED",
            "OVER_INVOICED",
          ]}
        />

        <Filter
          name="source"
          params={params}
          set={set}
          options={[
            "ALL",
            "MANUAL",
            "EMAIL",
            "ETA",
          ]}
        />

      </div>

      <ResourceMessage
        loading={resource.loading}
        error={resource.error}
      >

        {resource.data && (
          <>

            <div className="operations-scroll">

              <table>
                <thead>
                  <tr>
                    <th>PO</th>
                    <th>{uiText("Supplier")}</th>
                    <th>Remaining</th>
                    <th>{uiText("Status")}</th>
                  </tr>
                </thead>

                <tbody>
                  {resource.data.items.map(g => (
                    <tr key={g.id}>

                      <td>
                        <button
                          className="operations-link"
                          onClick={() =>
                            set("order", g.id)
                          }
                        >
                          {g.number}
                        </button>
                      </td>

                      <td>{g.supplier}</td>

                      <td>
                        {g.remaining} {g.currency}
                      </td>

                      <td>
                        {g.invoicing_status}
                      </td>

                    </tr>
                  ))}
                </tbody>
              </table>

            </div>

            {!resource.data.items.length && (
              <p>No matching orders.</p>
            )}

            <div className="operations-controls">

              <button
                disabled={page <= 1}
                onClick={() =>
                  set("page", String(page - 1))
                }
              >{uiText("Previous")}</button>

              <span>{page}</span>

              <button
                disabled={page * 10 >= resource.data.total}
                onClick={() =>
                  set("page", String(page + 1))
                }
              >{uiText("Next")}</button>

            </div>

            {selected && (
              <OrderDetail
                key={`${selected.id}:${selected.revision}`}
                group={selected}
                refresh={resource.refresh}
              />
            )}

          </>
        )}

      </ResourceMessage>

    </section>
  );
}


function Insights() {

  const [currency, setCurrency] = useState("EGP");

  const load = useCallback(
    (signal: AbortSignal) =>
      request<{
        profiles: Row[];
        forecast: {
          status: string;
          explanation: string;
          forecast: Row[];
        };
      }>(
        `${root}/suppliers`,
        {
          signal,
          query: { currency },
        },
      ),
    [currency],
  );

  const resource = useWorkspaceResource(load);

  const metricsLoad = useCallback(
    (signal: AbortSignal) =>
      request<{
        currencies: Record<string, Row>;
        exceptions: Row[];
        receivables: Row[];
      }>(
        `${root}/metrics`,
        { signal },
      ),
    [],
  );

  const metrics = useWorkspaceResource(metricsLoad);

  const state = useWrite(() => {
    resource.refresh();
    metrics.refresh();
  });

  return (
    <section className="df-card operations-panel">

      <h2>Financial operations insights</h2>

      <Feedback state={state} />

      <button
        onClick={() =>
          void state.run(
            () => post("/operations/financial/fixtures", {}),
          )
        }
      >
        Load test scenario
      </button>

      <button
        disabled={state.busy}
        onClick={() =>
          void state.run(
            () => post(`${root}/alerts/evaluate`, {}),
          )
        }
      >
        Evaluate financial alerts
      </button>

      <label>
        Currency

        <select
          value={currency}
          onChange={e => setCurrency(e.target.value)}
        >
          {["EGP", "USD", "EUR"].map(c => (
            <option key={c}>
              {c}
            </option>
          ))}
        </select>
      </label>

      <ResourceMessage
        loading={metrics.loading}
        error={metrics.error}
      >

        {metrics.data && (
          <>
            <h3>Order metrics by currency</h3>

            <Table rows={
              Object.entries(metrics.data.currencies)
                .map(([c, r]) =>
                  Object.assign({ currency: c }, r),
                )
            } />

            <h3>Exceptions</h3>

            <Table rows={metrics.data.exceptions} />

            <h3>Receivables (synthetic)</h3>

            <Table rows={metrics.data.receivables} />

          </>
        )}

      </ResourceMessage>

      <ResourceMessage
        loading={resource.loading}
        error={resource.error}
      >

        {resource.data && (
          <>

            <h3>
              Supplier profiles — {currency}
            </h3>

            {resource.data.profiles.map((p, i) => (

              <article
                className="operations-detail"
                key={i}
              >

                <h4>{label(p.supplier)}</h4>

                <p>
                  Gross {label(p.gross)}
                  {" · share "}
                  {p.share == null
                    ? "Unavailable"
                    : `${(Number(p.share) * 100).toFixed(1)}%`}
                </p>

                <Table rows={
                  Array.isArray(p.monthly)
                    ? p.monthly
                    : []
                } />

                <p>
                  References: {
                    Array.isArray(p.references)
                      ? p.references.join(", ")
                      : "None"
                  }
                </p>

              </article>

            ))}

            <h3>Forecast with 80% interval</h3>

            <p>
              {resource.data.forecast.status}
              {": "}
              {resource.data.forecast.explanation}
            </p>

            <Table rows={resource.data.forecast.forecast} />

          </>
        )}

      </ResourceMessage>

      <Link
        className={button}
        to="/operations/business?tab=reports"
      >
        Six reports and exports
      </Link>

    </section>
  );
}


export default function BusinessExtendedPage() {
  const uiText = useUiText();


  const { isAdmin } = useAuth();

  const [params, setParams] = useSearchParams();

  const allowed = isAdmin
    ? [
        "documents",
        "matching",
        "orders",
        "insights",
      ]
    : ["documents"];

  const view = allowed.includes(params.get("view") || "")
    ? params.get("view")!
    : "documents";

  function set(key: string, value: string) {

    setParams(old => {

      const p = new URLSearchParams(old);

      if (value) {
        p.set(key, value);
      } else {
        p.delete(key);
      }

      if (!["page", "document", "order"].includes(key)) {
        p.delete("page");
      }

      return p;

    });
  }

  return (
    <AriesWorkspace
      active="business"
      title={uiText("Business Workspace")}
      description="Advanced document and financial operations"
    >

      <WorkspaceNotice />

      <div className="financial-operations">

        <nav
          className="operations-tabs"
          aria-label="Advanced business views"
        >

          {allowed.map(v => {
            const viewNames: Record<string, string> = {
              documents: "Documents",
              matching: "PO Matching",
              orders: "Purchase Orders",
              insights: "Financial Insights",
            };
            return (
              <button
                type="button"
                key={v}
                aria-pressed={view === v}
                onClick={() => set("view", v)}
              >
                {uiText(viewNames[v] ?? pretty(v))}
              </button>
            );
          })}

          <Link to="/operations/business">
            Business Workspace
          </Link>

          <Link to="/operations">
            Financial Operations
          </Link>

        </nav>

        {view === "documents"
          ? <Documents params={params} set={set} />
          : view === "matching"
            ? <Matching />
            : view === "orders"
              ? <Orders params={params} set={set} />
              : <Insights />}

      </div>

    </AriesWorkspace>
  );
}