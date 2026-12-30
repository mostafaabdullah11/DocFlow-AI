import { useUiText } from "../context/LanguageContext";
import { useCallback, useRef, useState } from "react";
import type { FormEvent } from "react";
import { Link } from "react-router-dom";

import AriesWorkspace from "../components/layout/AriesWorkspace";
import { useAuth } from "../context/AuthContext";

import {
  ResourceMessage,
  WorkspaceNotice,
  useWorkspaceResource,
} from "../components/workspace/WorkspaceUI";

import { apiRequest } from "../services/api";
import { errorMessage } from "../services/workspaceService";
import { LifecycleBadge, V22Icon } from "../components/ui";

type Money = string;

type Activity = {
  id: string;
  actor: string;
  action: string;
  reason: string;
  at: string;
};

type Comment = {
  id: string;
  author: string;
  body: string;
  at: string;
};

type Duplicate = {
  id: string;
  matched_document_id: string;
  matched_file_name: string;
  basis: string[];
  resolution: string;
};

type Document = {
  id: string;
  name: string;
  number: string;
  supplier: string | null;

  amount: Money | null;
  currency: string | null;

  status: string;
  archived: boolean;

  revision: string;

  can_review: boolean;
  can_approve: boolean;
  denial: string | null;

  required_steps: number;
  completed_steps: number;

  validation_errors: number;
  low_confidence: number;

  duplicates: Duplicate[];
  comments: Comment[];
  timeline: Activity[];
};

type Note = {
  id: string;
  document_id: string;
  code: string;
  title: string;
  read: boolean;
  at: string;
};

type Line = {
  id: string;
  number: string;
  quantity: Money;
  gross: Money;
  supplier: string;
  currency: string;
  kind: string;
  uom: string;
};

type Order = Line & {
  invoiced: Money;
  remaining: Money;

  invoiced_quantity: Money;
  remaining_quantity: Money;

  progress: Money | null;

  invoicing_status: string;
  execution_status: string;
  payment_status: string;
  document_status: string;

  provenance: string[];
};

type Event = {
  key: string;
  actor: string;
  invoice: string;
  order: string;
  quantity: Money;
  gross: Money;
  kind: string;
  target: string | null;
  reason: string;
};

type Totals = {
  total: Money;
  invoiced: Money;
  remaining: Money;
};

type Financial = {
  orders: Order[];
  invoices: Line[];
  events: Event[];
  analytics: Record<string, Totals>;
};

type Snapshot = {
  mode: "MEMORY";
  documents: Document[];
  notifications: Note[];
  financial: Financial | null;
};

type Answer = {
  intent: string;
  answer: string;
  data: {
    currency: string;
    amount: Money;
  }[];
  citations: string[];
};

type Impact = {
  proposed_total: Money;
  remaining: Money;
  requires_review: boolean;
  applied: boolean;
  provenance: string[];
};

type Tab =
  | "Documents"
  | "Notifications"
  | "Matching"
  | "Orders"
  | "Analytics"
  | "Copilot";

const tabs: Tab[] = [
  "Documents",
  "Notifications",
  "Matching",
  "Orders",
  "Analytics",
  "Copilot",
];

function request<T>(
  path = "",
  body?: object,
  signal?: AbortSignal,
) {
  return apiRequest<T>(`/operations${path}`, {
    requiresAuth: true,
    signal,
    method: body ? "POST" : "GET",
    body,
  });
}

const format = (value: Money | null) =>
  value === null
    ? "—"
    : Number(value).toLocaleString("en-US", {
        maximumFractionDigits: 3,
      });

const label = (value: string) =>
  value.replaceAll("_", " ");

const date = (value: string) =>
  new Date(value).toLocaleString();

function orderStatusTone(status: string) {
  const s = status.toUpperCase();
  if (s === "FULLY_INVOICED" || s === "ACTIVE") return "local-status--approved";
  if (s === "PARTIALLY_INVOICED") return "local-status--pending_review";
  if (s === "OVER_INVOICED" || s === "CANCELLED") return "local-status--failed";
  return "df-ledger-status--neutral";
}

function OrdersTable({ orders }: { orders: Order[] }) {
  const uiText = useUiText();

  return (
    <div className="operations-scroll">
      <table>
        <thead>
          <tr>
            <th>{uiText("Order")}</th>
            <th>{uiText("Currency")}</th>
            <th>{uiText("Gross")}</th>
            <th>{uiText("Invoiced")}</th>
            <th>{uiText("Remaining")}</th>
            <th>{uiText("Status")}</th>
          </tr>
        </thead>

        <tbody>
          {orders.map((order) => (
            <tr key={order.id}>
              <td className="font-semibold">{order.number}</td>
              <td>{order.currency}</td>
              <td className="tabular-nums">{format(order.gross)}</td>
              <td className="tabular-nums">{format(order.invoiced)}</td>
              <td className="tabular-nums">{format(order.remaining)}</td>
              <td>
                <span className={`local-status ${orderStatusTone(order.invoicing_status)}`}>
                  {label(order.invoicing_status)}
                </span>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export default function FinancialOperationsPage() {
  const uiText = useUiText();

  const { isAdmin } = useAuth();

  const load = useCallback(
    (signal: AbortSignal) =>
      request<Snapshot>("", undefined, signal),
    [],
  );

  const resource = useWorkspaceResource(load);

  const [tab, setTab] = useState<Tab>("Documents");

  const [search, setSearch] = useState("");
  const [filter, setFilter] = useState("ACTIVE");
  const [selected, setSelected] = useState("");
  const [reason, setReason] = useState("");

  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");

  const [orderId, setOrderId] = useState("PO-001");
  const [invoiceId, setInvoiceId] = useState("INV-003");

  const [selectedCreditTarget, setCreditTarget] =
    useState("seed-1");

  const [selectedReversalTarget, setReversalTarget] =
    useState("seed-1");

  const [qty, setQty] = useState("10");
  const [gross, setGross] = useState("100000");

  const [financialReason, setFinancialReason] =
    useState("");

  const [total, setTotal] = useState("300000");

  const [impact, setImpact] =
    useState<Impact | null>(null);

  const [question, setQuestion] =
    useState("Remaining to invoice");

  const [answer, setAnswer] =
    useState<Answer | null>(null);

  const inFlight = useRef(false);

  // Retain each unresolved request key until
  // its own request succeeds.
  const pendingKeys = useRef(
    new Map<string, string>(),
  );

  const data = resource.data;

  const doc = data?.documents.find(
    (document) => document.id === selected,
  );

  const ledger = data?.financial;

  const order = ledger?.orders.find(
    (item) => item.id === orderId,
  );

  const invoice = ledger?.invoices.find(
    (item) => item.id === invoiceId,
  );

  const unread =
    data?.notifications.filter(
      (note) => !note.read,
    ).length ?? 0;

  const activeEvents = (
    ledger?.events ?? []
  ).filter(
    (event) =>
      event.kind !== "REVERSAL" &&
      !ledger?.events.some(
        (reversal) =>
          reversal.kind === "REVERSAL" &&
          reversal.target === event.key,
      ),
  );

  const creditTargets = activeEvents.filter(
    (event) =>
      event.kind === "INVOICE" &&
      event.order === orderId,
  );

  const creditTarget = creditTargets.some(
    (event) => event.key === selectedCreditTarget,
  )
    ? selectedCreditTarget
    : creditTargets[0]?.key ?? "";

  const reversalTarget = activeEvents.some(
    (event) => event.key === selectedReversalTarget,
  )
    ? selectedReversalTarget
    : activeEvents[0]?.key ?? "";

  async function run(
    task: () => Promise<unknown>,
    refresh = true,
  ) {
    if (inFlight.current) return;

    inFlight.current = true;

    setBusy(true);
    setError("");
    setMessage("");

    try {
      await task();

      if (refresh) {
        setImpact(null);
        setAnswer(null);

        resource.refresh();

        setMessage("Operation completed.");
      }
    } catch (error) {
      setError(errorMessage(error));

      if (refresh) {
        setImpact(null);
        setAnswer(null);

        resource.refresh();
      }
    } finally {
      inFlight.current = false;
      setBusy(false);
    }
  }

  function action(name: string) {
    if (!doc) return;

    void run(async () => {
      await request(`/documents/${doc.id}/actions`, {
        action: name,
        revision: doc.revision,
        reason,
      });

      setReason("");
    });
  }

  function post(path: string, payload: object) {
    if (inFlight.current) return;

    const signature = JSON.stringify([
      path,
      payload,
    ]);

    let key = pendingKeys.current.get(signature);

    if (!key) {
      key = crypto.randomUUID();
      pendingKeys.current.set(signature, key);
    }

    void run(async () => {
      await request(path, {
        ...payload,
        key,
      });

      pendingKeys.current.delete(signature);

      setFinancialReason("");
      setImpact(null);
      setAnswer(null);
    });
  }

  function allocate(e: FormEvent) {
    e.preventDefault();

    if (
      !invoice ||
      !order ||
      (
        invoice.kind === "CREDIT" &&
        !creditTarget
      ) ||
      !window.confirm("Confirm synthetic allocation?")
    ) {
      return;
    }

    post("/financial/allocations", {
      invoice: invoice.id,
      order: order.id,
      quantity: qty,
      gross,
      reason: financialReason,
      target:
        invoice.kind === "CREDIT"
          ? creditTarget
          : null,
    });
  }

  const visibleDocuments = (
    data?.documents ?? []
  ).filter(
    (document) =>
      (
        filter === "ALL" ||
        (
          filter === "ARCHIVED"
            ? document.archived
            : filter === "APPROVALS"
              ? document.can_approve
              : !document.archived
        )
      ) &&
      `${document.name} ${document.number} ${document.supplier ?? ""} ${document.status}`
        .toLowerCase()
        .includes(search.toLowerCase()),
  );

  return (
    <AriesWorkspace
      active="operations"
      title={uiText("Financial Operations")}
      description={uiText(
        "Document controls, matching and financial analytics in the company workspace.",
      )}
      action={
        <button
          type="button"
          className="df-btn !px-2.5 sm:!px-3.5"
          aria-label={uiText("Refresh")}
          title={uiText("Refresh")}
          disabled={busy || resource.loading}
          onClick={() => {
            setImpact(null);
            setAnswer(null);
            resource.refresh();
          }}
        >
          <V22Icon name="refresh" size={15} />
          <span className="hidden sm:inline">{uiText("Refresh")}</span>
        </button>
      }
    >
      <WorkspaceNotice />

      <div className="financial-operations">
        <nav
          className="operations-tabs"
          aria-label="Operations navigation"
        >
          {tabs
            .filter(
              (item) =>
                isAdmin ||
                item === "Documents" ||
                item === "Notifications",
            )
            .map((item) => (
              <button
                type="button"
                key={item}
                aria-pressed={item === tab}
                disabled={busy}
                onClick={() => {
                  setTab(item);
                  setError("");
                  setMessage("");
                }}
              >
                {uiText(item)}

                {item === "Notifications"
                  ? ` (${unread})`
                  : ""}
              </button>
            ))}
        </nav>

        {error && (
          <p
            className="local-message local-message--error"
            role="alert"
          >
            {error}
          </p>
        )}

        {message && (
          <p
            className="local-message local-message--success"
            role="status"
          >
            {message}
          </p>
        )}

        <fieldset
          disabled={busy}
          className="operations-fieldset"
        >
          <ResourceMessage
            loading={resource.loading}
            error={resource.error}
          >
            {/* A1: Document workflow */}

            {data && tab === "Documents" && (
              <section className="aries-panel operations-panel">
                <h2>{uiText("Document workflow")}</h2>

                <p>
                  {uiText(
                    "Uses the documents in your current memory workspace. Rejection and archive are local operations metadata.",
                  )}
                </p>

                <div className="operations-controls">
                  <label>
                    {uiText("Search")}
                    <input
                      value={search}
                      placeholder={uiText("Search documents, numbers, suppliers...")}
                      onChange={(e) =>
                        setSearch(e.target.value)
                      }
                    />
                  </label>

                  <label>
                    {uiText("Filter")}

                    <select
                      value={filter}
                      onChange={(e) =>
                        setFilter(e.target.value)
                      }
                    >
                      <option value="ACTIVE">{uiText("Active")}</option>

                      <option value="APPROVALS">
                        {uiText("My approval queue")}
                      </option>

                      <option value="ARCHIVED">{uiText("Archived")}</option>

                      <option value="ALL">{uiText("All")}</option>
                    </select>
                  </label>

                  <Link
                    className="aries-btn aries-btn--outline"
                    to="/upload"
                  >{uiText("Upload")}</Link>
                </div>

                <div className="operations-scroll">
                  <table>
                    <thead>
                      <tr>
                        <th>{uiText("Document")}</th>
                        <th>{uiText("Status")}</th>
                        <th>{uiText("Supplier")}</th>
                        <th>{uiText("Amount")}</th>
                        <th>{uiText("Validation errors")}</th>
                        <th>{uiText("Low confidence")}</th>
                        <th>{uiText("Steps")}</th>
                      </tr>
                    </thead>

                    <tbody>
                      {visibleDocuments.map((document) => (
                        <tr key={document.id}>
                          <td>
                            <button
                              className="operations-link"
                              onClick={() => {
                                setSelected(document.id);
                                setReason("");
                              }}
                            >
                              {document.name}
                            </button>
                          </td>

                          <td>
                            <LifecycleBadge status={document.status} />
                            {document.archived ? (
                              <span className="ms-1.5 text-[11.5px] text-[#667085]">
                                / Archived
                              </span>
                            ) : null}
                          </td>

                          <td>
                            {document.supplier ?? "—"}
                          </td>

                          <td>
                            {format(document.amount)}
                            {" "}
                            {document.currency}
                          </td>

                          <td>
                            {document.validation_errors}
                          </td>

                          <td>
                            {document.low_confidence}
                          </td>

                          <td>
                            {document.completed_steps}/
                            {document.required_steps}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>

                {!visibleDocuments.length && (
                  <p>
                    {uiText(
                      "No documents yet. Upload an invoice or purchase order to get started.",
                    )}
                  </p>
                )}

                {doc && (
                  <article className="operations-detail">
                    <h3>{doc.name}</h3>

                    <Link to={`/documents/${doc.id}`}>
                      Open original document and checks
                    </Link>

                    <p>
                      {doc.can_approve
                        ? "Eligible to approve"
                        : label(
                            doc.denial ??
                              "No approval pending",
                          )}
                    </p>

                    <label>
                      Comment or action reason

                      <textarea
                        value={reason}
                        maxLength={1000}
                        dir="auto"
                        onChange={(e) =>
                          setReason(e.target.value)
                        }
                      />
                    </label>

                    <div className="operations-controls">
                      {doc.status !== "APPROVED" && (
                        <>
                          <button
                            disabled={busy || !doc.can_review}
                            onClick={() => action("review")}
                          >{uiText("Mark reviewed")}</button>

                          <button
                            disabled={busy || !doc.can_approve}
                            onClick={() => action("approve")}
                          >
                            Approve
                          </button>

                          <button
                            disabled={
                              busy ||
                              !doc.can_approve ||
                              reason.trim().length < 10
                            }
                            onClick={() => action("reject")}
                          >
                            Reject
                          </button>
                        </>
                      )}

                      <button
                        disabled={
                          busy ||
                          doc.archived ||
                          !reason.trim()
                        }
                        onClick={() => action("comment")}
                      >
                        Add comment
                      </button>

                      {isAdmin && (
                        <>
                          <button
                            disabled={
                              busy ||
                              [
                                "APPROVED",
                                "UPLOADED",
                                "PROCESSING",
                              ].includes(doc.status)
                            }
                            onClick={() =>
                              action(
                                doc.archived
                                  ? "restore"
                                  : "archive",
                              )
                            }
                          >
                            {doc.archived
                              ? "Restore"
                              : "Archive"}
                          </button>

                          {doc.status === "REJECTED" && (
                            <button
                              disabled={
                                busy || doc.archived
                              }
                              onClick={() =>
                                action("reopen")
                              }
                            >
                              Reopen
                            </button>
                          )}
                        </>
                      )}
                    </div>

                    <h4>Duplicate flags</h4>

                    {doc.duplicates.length ? (
                      doc.duplicates.map((duplicate) => (
                        <p key={duplicate.id}>
                          <Link
                            to={`/documents/${duplicate.matched_document_id}`}
                          >
                            {duplicate.matched_file_name}
                          </Link>

                          {" · "}
                          {duplicate.basis.join(", ")}
                          {" · "}
                          {duplicate.resolution}
                        </p>
                      ))
                    ) : (
                      <p>No duplicate flags.</p>
                    )}

                    <h4>Comments</h4>

                    {doc.comments.length ? (
                      doc.comments.map((comment) => (
                        <p key={comment.id} dir="auto">
                          <b>{comment.author}</b>
                          {" · "}
                          {date(comment.at)}:
                          {" "}
                          {comment.body}
                        </p>
                      ))
                    ) : (
                      <p>No comments.</p>
                    )}

                    <h4>Activity timeline</h4>

                    {doc.timeline.length ? (
                      doc.timeline.map((event) => (
                        <p key={event.id} dir="auto">
                          {date(event.at)}
                          {" · "}
                          {event.actor}
                          {" · "}
                          {label(event.action)}
                          {" "}
                          {event.reason}
                        </p>
                      ))
                    ) : (
                      <p>No workflow events.</p>
                    )}
                  </article>
                )}
              </section>
            )}

            {/* A1: Notifications */}

            {data && tab === "Notifications" && (
              <section className="aries-panel operations-panel">
                <h2>
                  Notifications ({unread} unread)
                </h2>

                <button
                  disabled={busy || !unread}
                  onClick={() =>
                    void run(() =>
                      request("/notifications/read-all", {}),
                    )
                  }
                >{uiText("Mark all read")}</button>

                {!data.notifications.length && (
                  <p>{uiText("No notifications.")}</p>
                )}

                {data.notifications.map((note) => (
                  <article
                    className="operations-detail"
                    key={note.id}
                  >
                    <strong>{note.title}</strong>

                    <p>
                      {note.code}
                      {" · "}
                      {date(note.at)}
                      {" · "}
                      {note.read ? "Read" : "Unread"}
                    </p>

                    <button
                      onClick={() => {
                        setSelected(note.document_id);
                        setFilter("ALL");
                        setSearch("");
                        setTab("Documents");
                      }}
                    >{uiText("Open document")}</button>

                    {" "}

                    <button
                      disabled={busy || note.read}
                      onClick={() =>
                        void run(() =>
                          request(
                            `/notifications/${note.id}/read`,
                            {},
                          ),
                        )
                      }
                    >{uiText("Mark read")}</button>
                  </article>
                ))}
              </section>
            )}

            {/* A2 / A3: Financial operations */}

            {data &&
              isAdmin &&
              !["Documents", "Notifications"].includes(
                tab,
              ) && (
                <section className="aries-panel operations-panel">
                  <h2>{tab}</h2>

                  <p className="operations-warning">
                    Synthetic financial scenario only.
                    Uploaded documents are not posted to
                    this ledger. No payment or delivery
                    is verified.
                  </p>

                  {!ledger && (
                    <button
                      disabled={busy}
                      onClick={() =>
                        void run(() =>
                          request("/financial/fixtures", {}),
                        )
                      }
                    >
                      Load financial test scenario
                    </button>
                  )}

                  {/* A2: Matching */}

                  {ledger && tab === "Matching" && (
                    <>
                      <p>
                        Manual matching of synthetic invoice
                        lines. No automatic posting or AI
                        confidence is implied.
                      </p>

                      <form onSubmit={allocate}>
                        <div className="operations-controls">
                          <label>
                            Invoice line

                            <select
                              value={invoiceId}
                              onChange={(e) => {
                                setInvoiceId(e.target.value);
                                setAnswer(null);
                              }}
                            >
                              {ledger.invoices.map(
                                (invoice) => (
                                  <option
                                    key={invoice.id}
                                    value={invoice.id}
                                  >
                                    {invoice.number}
                                    {" · "}
                                    {invoice.kind}
                                    {" · "}
                                    {format(invoice.gross)}
                                    {" "}
                                    {invoice.currency}
                                  </option>
                                ),
                              )}
                            </select>
                          </label>

                          <label>
                            PO line

                            <select
                              disabled={busy}
                              value={orderId}
                              onChange={(e) => {
                                setOrderId(e.target.value);
                                setImpact(null);
                              }}
                            >
                              {ledger.orders.map((order) => (
                                <option
                                  key={order.id}
                                  value={order.id}
                                >
                                  {order.number}
                                  {" · Remaining "}
                                  {format(order.remaining)}
                                </option>
                              ))}
                            </select>
                          </label>
                        </div>

                        {invoice && order && (
                          <p>
                            Supplier: {invoice.supplier}
                            {" / "}
                            {order.supplier}
                            {" · Currency: "}
                            {invoice.currency}
                            {" / "}
                            {order.currency}
                            {" · UOM: "}
                            {invoice.uom}
                            {" / "}
                            {order.uom}
                          </p>
                        )}

                        {invoice?.kind === "CREDIT" && (
                          <label>
                            Original invoice posting

                            <select
                              value={creditTarget}
                              onChange={(e) =>
                                setCreditTarget(e.target.value)
                              }
                            >
                              {creditTargets.map((event) => (
                                <option key={event.key}>
                                  {event.key}
                                </option>
                              ))}
                            </select>
                          </label>
                        )}

                        <div className="operations-controls">
                          <label>
                            Quantity

                            <input
                              required
                              inputMode="decimal"
                              value={qty}
                              onChange={(e) =>
                                setQty(e.target.value)
                              }
                            />
                          </label>

                          <label>
                            Gross amount

                            <input
                              required
                              inputMode="decimal"
                              value={gross}
                              onChange={(e) =>
                                setGross(e.target.value)
                              }
                            />
                          </label>
                        </div>

                        <label>
                          Reason

                          <input
                            required
                            minLength={3}
                            maxLength={500}
                            value={financialReason}
                            onChange={(e) =>
                              setFinancialReason(e.target.value)
                            }
                          />
                        </label>

                        <button
                          disabled={
                            busy ||
                            financialReason.trim().length < 3 ||
                            (
                              invoice?.kind === "CREDIT" &&
                              !creditTarget
                            )
                          }
                        >
                          Confirm synthetic allocation
                        </button>
                      </form>
                    </>
                  )}

                  {/* A2: Order ledger */}

                  {ledger && tab === "Orders" && (
                    <>
                      <OrdersTable orders={ledger.orders} />

                      <label>
                        Order

                        <select
                          disabled={busy}
                          value={orderId}
                          onChange={(e) => {
                            setOrderId(e.target.value);
                            setImpact(null);
                          }}
                        >
                          {ledger.orders.map((order) => (
                            <option key={order.id}>
                              {order.id}
                            </option>
                          ))}
                        </select>
                      </label>

                      {order && (
                        <article className="operations-detail">
                          <h3>
                            {order.number}
                            {" · "}
                            {order.supplier}
                          </h3>

                          <p>
                            Quantity:
                            {" "}
                            {format(order.invoiced_quantity)}
                            {" / "}
                            {format(order.quantity)}
                            {" · Invoicing: "}
                            {format(order.progress)}%
                          </p>

                          <progress
                            aria-label="Invoicing progress"
                            max={100}
                            value={Math.min(
                              100,
                              Math.max(
                                0,
                                Number(order.progress ?? 0),
                              ),
                            )}
                          />

                          <p>
                            Execution:
                            {" "}
                            {label(order.execution_status)}
                            {" · Payment: "}
                            {label(order.payment_status)}
                            {" · Document: "}
                            {label(order.document_status)}
                          </p>

                          <p>
                            Ledger references:
                            {" "}
                            {order.provenance.join(", ") ||
                              "None"}
                          </p>

                          <label>
                            Proposed gross amount

                            <input
                              disabled={busy}
                              inputMode="decimal"
                              value={total}
                              onChange={(e) => {
                                setTotal(e.target.value);
                                setImpact(null);
                              }}
                            />
                          </label>

                          <button
                            disabled={busy}
                            onClick={() =>
                              void run(
                                async () =>
                                  setImpact(
                                    await request<Impact>(
                                      `/financial/orders/${order.id}/impact?total=${
                                        encodeURIComponent(
                                          total,
                                        )
                                      }`,
                                    ),
                                  ),
                                false,
                              )
                            }
                          >
                            Preview change (read only)
                          </button>

                          {impact && (
                            <p>
                              Remaining would be
                              {" "}
                              {format(impact.remaining)}
                              {" "}
                              {order.currency}.
                              {" "}
                              {impact.requires_review
                                ? "Review required."
                                : "Within proposed balance."}
                              {" "}Not applied.
                            </p>
                          )}
                        </article>
                      )}

                      <h3>Ledger events</h3>

                      <div className="operations-scroll">
                        <table>
                          <thead>
                            <tr>
                              <th>Reference</th>
                              <th>Type</th>
                              <th>{uiText("Invoice")}</th>
                              <th>Order</th>
                              <th>Gross</th>
                              <th>Reason</th>
                            </tr>
                          </thead>

                          <tbody>
                            {ledger.events.map((event) => (
                              <tr key={event.key}>
                                <td>{event.key}</td>
                                <td>{event.kind}</td>
                                <td>{event.invoice}</td>
                                <td>{event.order}</td>
                                <td>{format(event.gross)}</td>
                                <td>{event.reason}</td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>

                      <label>
                        Reverse posting

                        <select
                          value={reversalTarget}
                          onChange={(e) =>
                            setReversalTarget(e.target.value)
                          }
                        >
                          {activeEvents.map((event) => (
                            <option key={event.key}>
                              {event.key}
                            </option>
                          ))}
                        </select>
                      </label>

                      <label>
                        Reversal reason

                        <input
                          maxLength={500}
                          value={financialReason}
                          onChange={(e) =>
                            setFinancialReason(e.target.value)
                          }
                        />
                      </label>

                      <button
                        disabled={
                          busy ||
                          !reversalTarget ||
                          financialReason.trim().length < 3
                        }
                        onClick={() => {
                          if (
                            window.confirm(
                              "Reverse this synthetic posting?",
                            )
                          ) {
                            post("/financial/reversals", {
                              target: reversalTarget,
                              reason: financialReason,
                            });
                          }
                        }}
                      >
                        Confirm reversal
                      </button>
                    </>
                  )}

                  {/* A3: Analytics */}

                  {ledger && tab === "Analytics" && (
                    <>
                      <div className="operations-metrics">
                        {Object.entries(ledger.analytics).map(
                          ([currency, amounts]) => (
                            <article
                              className="operations-detail"
                              key={currency}
                            >
                              <h3>{currency}</h3>

                              <p>
                                Orders:
                                {" "}
                                <b>{format(amounts.total)}</b>
                              </p>

                              <p>
                                Invoiced:
                                {" "}
                                <b>
                                  {format(amounts.invoiced)}
                                </b>
                              </p>

                              <p>
                                Remaining:
                                {" "}
                                <b>
                                  {format(amounts.remaining)}
                                </b>
                              </p>
                            </article>
                          ),
                        )}
                      </div>

                      <OrdersTable orders={ledger.orders} />

                      <p>
                        Forecast and historical reports are
                        unavailable: no historical ledger data.
                      </p>
                    </>
                  )}

                  {/* A3: Copilot */}

                  {ledger && tab === "Copilot" && (
                    <>
                      <form
                        className="flex flex-col sm:flex-row sm:items-end gap-2.5"
                        onSubmit={(event) => {
                          event.preventDefault();

                          void run(
                            async () =>
                              setAnswer(
                                await request<Answer>(
                                  "/financial/copilot",
                                  { question },
                                ),
                              ),
                            false,
                          );
                        }}
                      >
                        <label className="flex-1 min-w-0">
                          {uiText("Ask about the synthetic ledger")}

                          <input
                            disabled={busy}
                            maxLength={500}
                            dir="auto"
                            placeholder={uiText("Remaining to invoice...")}
                            value={question}
                            onChange={(e) => {
                              setQuestion(e.target.value);
                              setAnswer(null);
                            }}
                          />
                        </label>

                        <button
                          type="submit"
                          className="df-btn df-btn--primary !min-h-[40px] !px-5 shrink-0"
                          disabled={
                            busy || !question.trim()
                          }
                        >
                          {uiText("Ask")}
                        </button>
                      </form>

                      <div className="operations-controls">
                        {[
                          "Remaining to invoice",
                          "Total invoiced",
                          "Total purchase orders",
                          "المتبقي للفوترة",
                        ].map((question) => (
                          <button
                            disabled={busy}
                            key={question}
                            onClick={() => {
                              setQuestion(question);
                              setAnswer(null);
                            }}
                          >
                            {question}
                          </button>
                        ))}
                      </div>

                      {answer && (
                        <article className="operations-detail">
                          <p dir="auto">
                            {answer.answer}
                          </p>

                          {answer.data.map((row) => (
                            <p key={row.currency}>
                              {row.currency}:
                              {" "}
                              {format(row.amount)}
                            </p>
                          ))}

                          <p>
                            References:
                            {" "}
                            {answer.citations.join(", ") ||
                              "None"}
                          </p>
                        </article>
                      )}
                    </>
                  )}
                </section>
              )}
          </ResourceMessage>
        </fieldset>
      </div>
    </AriesWorkspace>
  );
}