import {
    useCallback,
    useState,
} from "react";

import type {
    FormEvent,
} from "react";

import {
    Link,
    useSearchParams,
} from "react-router-dom";

import {
    apiRequest,
} from "../services/api";

import {
    errorMessage,
} from "../services/workspaceService";

import {
    useWorkspaceResource,
} from "../components/workspace/WorkspaceUI";

import "../styles/orderLedger.css";
import LifecycleEvidencePanel from "./LifecycleEvidencePanel";


type Cell =
    string | number | boolean | null;

type Row =
    Record<string, Cell>;

type Column =
    [string, string];

type Page<T> = {
    items: T[];
    page: number;
    size: number;
    total: number;
};

type Order = {
    purchase_order_id: string;
    document_id: string;
    po_number: string | null;
    supplier_name: string | null;
    project_name: string | null;
    project_code: string | null;
    tax_id: string | null;
    currency: string | null;
    approval_status: string;
    version_no: number | null;
    version_status: string | null;
    po_version_id: string | null;
    ordered_gross: string | null;
    invoiced_gross: string | null;
    remaining_gross: string | null;
    invoicing_progress: string | null;
    invoicing_status?: string;
};

type OrderLine = {
    po_version_line_id: string;
    line_no: number;
    item_code: string | null;
    description: string;
    uom: string;
    unit_price: string;
    ordered_quantity: string;
    invoiced_quantity: string;
    remaining_quantity: string;
    fulfilled_quantity: string;
    ordered_gross: string;
    invoiced_gross: string;
    remaining_gross: string;
    discount_amount: string;
    tax_amount: string;
    deadline: string | null;
};

type Version = {
    id: string;
    version_no: number;
    status: string;
    is_effective: boolean;
    source_document_id: string | null;
    parent_version_id: string | null;
    currency: string;
    change_reason: string | null;
    created_at: string;
    effective_at: string | null;
};

type Detail = {
    order: Order;
    lines: OrderLine[];
    versions: Version[];
    invoices: Row[];
    events: Row[];
    events_truncated: boolean;
    sources: Row[];
    exceptions: Record<string, unknown>[];
    lifecycles: {
        execution: string;
        invoicing: string;
        payment: string;
        documents: string;
    };
    payment_scope: string;
    document_status_reason: string;
    source: string;
};

type InvoiceLine = {
    invoice_item_id: string;
    invoice_id: string;
    document_id: string;
    invoice_revision: number;
    invoice_number: string | null;
    supplier_name: string | null;
    currency: string | null;
    quantity: string | null;
    unit_price: string | null;
    line_total: string | null;
    tax_amount: string | null;
    discount_amount: string | null;
    line_no: number;
    description: string | null;
};

type Allocation = {
    invoice_item_id: string;
    po_version_line_id: string;
    invoice_revision: number;
    quantity: string;
    uom: string;
    note: string;
    verified_source_values: boolean;
    idempotency_key: string;
};

type Preview = {
    quantity: string;
    gross: string;
    currency: string;
    po_version_id: string;
    po_quantity_before: string;
    po_quantity_after: string;
    po_gross_before: string;
    po_gross_after: string;
    posted: boolean;
};

type Impact = {
    change_type: string;
    currency: string;
    before_ordered_gross: string;
    proposed_ordered_gross: string;
    existing_posted_gross: string;
    existing_ledger_events: number;
    projected_remaining_if_all_postings_remain: string;
    confirmation_available: boolean;
    requires_reconciliation_review: boolean;
    line_changes: Record<string, unknown>[];
    affected_invoices: Row[];
    warning: string;
};


function display(value: unknown): string {
    if (value == null || value === "") {
        return "—";
    }

    return typeof value === "object"
        ? JSON.stringify(value)
        : String(value);
}


function formatMoney(
    value: string | number | null | undefined,
    currency?: string | null,
) {
    if (value == null) return "—";

    const raw = String(value);

    if (!/^-?\d+(\.\d+)?$/.test(raw)) {
        return raw;
    }

    const [whole, fraction = ""] = raw.split(".");

    const formatted = whole.replace(
        /\B(?=(\d{3})+(?!\d))/g,
        ",",
    );

    return (
        `${formatted}.${fraction.padEnd(2, "0")}`
        + (currency ? ` ${currency}` : "")
    );
}


function Status({ value }: { value: string }) {
    const colors: Record<string, string> = {
        APPROVED: "success",
        EFFECTIVE: "success",
        COMPLETED: "success",
        PAID: "success",
        FULLY_INVOICED: "success",

        PARTIALLY_INVOICED: "warning",
        PARTIALLY_COMPLETED: "warning",
        PARTIALLY_PAID: "warning",
        PENDING: "warning",
        UNPAID: "warning",
        DRAFT: "warning",

        OVER_INVOICED: "danger",
        REVIEW_REQUIRED: "danger",
        CANCELLED: "danger",
        REJECTED: "danger",
        OVERDUE: "danger",
    };

    return (
        <span
            className={`df-ledger-status df-ledger-status--${
                colors[value] ?? "neutral"
            }`}
        >
            {value.replaceAll("_", " ")}
        </span>
    );
}


function Table({
    title,
    columns,
    rows,
}: {
    title: string;
    columns: Column[];
    rows: Record<string, unknown>[];
}) {
    return (
        <section className="df-ledger-card">
            <h3>{title}</h3>

            {!rows.length ? (
                <p className="df-ledger-empty">
                    No stored records.
                </p>
            ) : (
                <div className="df-ledger-table-scroll">
                    <table className="df-ledger-table">
                        <thead>
                            <tr>
                                {columns.map(([key, label]) => (
                                    <th key={key} scope="col">
                                        {label}
                                    </th>
                                ))}
                            </tr>
                        </thead>

                        <tbody>
                            {rows.map((row, index) => (
                                <tr key={String(
                                    row.id
                                    ?? row.po_version_line_id
                                    ?? index
                                )}>
                                    {columns.map(([key]) => (
                                        <td
                                            key={key}
                                            dir="auto"
                                            className={
                                                key.startsWith("remaining")
                                                && Number(row[key]) < 0
                                                    ? "df-ledger-negative"
                                                    : ""
                                            }
                                        >
                                            {key === "status"
                                                || key.endsWith("_status")
                                                ? (
                                                    <Status
                                                        value={display(row[key])}
                                                    />
                                                )
                                                : key.endsWith("document_id")
                                                    && row[key]
                                                    ? (
                                                        <Link
                                                            className="df-ledger-link"
                                                            to={`/documents/${
                                                                encodeURIComponent(
                                                                    String(row[key]),
                                                                )
                                                            }`}
                                                        >
                                                            View source
                                                        </Link>
                                                    )
                                                    : display(row[key])}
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


function Loading({
    loading,
    error,
    retry,
}: {
    loading: boolean;
    error: string;
    retry: () => void;
}) {
    return (
        <>
            {loading && (
                <p
                    role="status"
                    className="df-ledger-empty"
                >
                    Loading financial records…
                </p>
            )}

            {error && (
                <p
                    role="alert"
                    className="df-ledger-error"
                >
                    {error}

                    <button
                        type="button"
                        className="df-ledger-btn"
                        onClick={retry}
                    >
                        Retry
                    </button>
                </p>
            )}
        </>
    );
}


function AllocationForm({
    detail,
    refresh,
}: {
    detail: Detail;
    refresh: () => void;
}) {
    const [search, setSearch] = useState("");
    const [query, setQuery] = useState("");
    const [invoiceId, setInvoiceId] = useState("");
    const [poLineId, setPoLineId] = useState("");
    const [quantity, setQuantity] = useState("");
    const [note, setNote] = useState("");
    const [verified, setVerified] = useState(false);

    const [pending, setPending] = useState<{
        body: Allocation;
        result: Preview;
    } | null>(null);

    const [busy, setBusy] = useState(false);
    const [error, setError] = useState("");
    const [notice, setNotice] = useState("");

    const load = useCallback(
        (signal: AbortSignal) =>
            apiRequest<{
                items: InvoiceLine[];
                truncated: boolean;
            }>("/ledger/invoice-lines", {
                requiresAuth: true,
                signal,
                query: { q: query },
            }),
        [query],
    );

    const invoices = useWorkspaceResource(load);

    const invoice = invoices.data?.items.find(
        item => item.invoice_item_id === invoiceId,
    );

    const line = detail.lines.find(
        item => item.po_version_line_id === poLineId,
    );

    const available =
        detail.order.approval_status === "APPROVED"
        && !!detail.order.po_version_id;

    function invalidatePreview() {
        setPending(null);
        setError("");
        setNotice("");
    }

    async function preview(event: FormEvent) {
        event.preventDefault();

        if (
            busy ||
            !available ||
            !invoice ||
            !line ||
            !verified ||
            note.trim().length < 10
        ) return;

        setBusy(true);
        setError("");
        setNotice("");
        setPending(null);

        try {
            const body: Allocation = {
                invoice_item_id: invoice.invoice_item_id,
                po_version_line_id: line.po_version_line_id,
                invoice_revision: invoice.invoice_revision,
                quantity,
                uom: line.uom,
                note: note.trim(),
                verified_source_values: true,
                idempotency_key: crypto.randomUUID(),
            };

            const result = await apiRequest<Preview>(
                "/allocations/preview",
                {
                    method: "POST",
                    requiresAuth: true,
                    body,
                },
            );

            setPending({ body, result });

        } catch (e) {
            setError(errorMessage(e));

        } finally {
            setBusy(false);
        }
    }

    async function confirm() {
        if (!pending || busy) return;

        if (!window.confirm(
            "Confirm this financial allocation? A permanent ledger entry will be created.",
        )) return;

        setBusy(true);
        setError("");

        try {
            const result = await apiRequest<{
                allocation_id: string;
                posted: boolean;
                replayed: boolean;
            }>("/allocations", {
                method: "POST",
                requiresAuth: true,
                body: pending.body,
            });

            if (!result.posted) {
                throw new Error(
                    "The server did not confirm the posting.",
                );
            }

            setPending(null);

            setNotice(
                `Allocation recorded: ${result.allocation_id}`,
            );

            setVerified(false);
            setQuantity("");
            setNote("");

            refresh();

        } catch (e) {
            setError(
                errorMessage(e)
                + " Retry the same confirmation if the result is uncertain.",
            );

            // Preserve the idempotency key after an
            // uncertain network response.

        } finally {
            setBusy(false);
        }
    }

    if (!available) {
        return (
            <section className="df-ledger-card">
                <h3>Create financial allocation</h3>
                <p className="df-ledger-warning">
                    An approved purchase order with an effective
                    version is required.
                </p>
            </section>
        );
    }

    return (
        <section className="df-ledger-card">
            <h3>Create financial allocation</h3>

            <p className="df-ledger-muted">
                This is a human-confirmed financial posting,
                not an AI matching suggestion.
            </p>

            <div className="df-ledger-warning">
                Tax and discount allocation requires verified
                line-level financial data. Only zero-tax,
                zero-discount records are supported by
                this posting implementation.
            </div>

            <form
                className="df-ledger-filter"
                onSubmit={event => {
                    event.preventDefault();
                    setInvoiceId("");
                    setQuery(search.trim());
                    invalidatePreview();
                }}
            >
                <label>
                    Search approved invoices

                    <input
                        value={search}
                        maxLength={150}
                        disabled={busy || !!pending}
                        placeholder="Invoice number or supplier"
                        onChange={e =>
                            setSearch(e.target.value)
                        }
                    />
                </label>

                <button
                    type="submit"
                    className="df-ledger-btn"
                    disabled={busy || !!pending}
                >
                    Search
                </button>
            </form>

            <Loading
                loading={invoices.loading}
                error={invoices.error}
                retry={invoices.refresh}
            />

            {invoices.data?.truncated && (
                <p className="df-ledger-muted">
                    More invoice lines exist.
                    Narrow your search.
                </p>
            )}

            <form
                className="df-ledger-form"
                onSubmit={preview}
            >
                <fieldset disabled={busy || !!pending}>
                    <label>
                        Approved invoice line

                        <select
                            required
                            value={invoiceId}
                            onChange={e => {
                                setInvoiceId(e.target.value);
                                setVerified(false);
                                invalidatePreview();
                            }}
                        >
                            <option value="">
                                Select invoice line
                            </option>

                            {invoices.data?.items.map(item => (
                                <option
                                    key={item.invoice_item_id}
                                    value={item.invoice_item_id}
                                >
                                    {item.invoice_number ?? "Invoice"}
                                    {" · "}
                                    {item.supplier_name ?? "Unknown supplier"}
                                    {" · Line "}
                                    {item.line_no}
                                    {" · "}
                                    {item.description ?? ""}
                                </option>
                            ))}
                        </select>
                    </label>

                    {invoice && (
                        <div className="df-ledger-info">
                            <p dir="auto">
                                {invoice.description ?? "No description"}
                            </p>

                            <p>
                                Quantity: {display(invoice.quantity)}
                                {" · Unit price: "}
                                {formatMoney(
                                    invoice.unit_price,
                                    invoice.currency,
                                )}
                            </p>

                            <p>
                                Total: {formatMoney(
                                    invoice.line_total,
                                    invoice.currency,
                                )}
                            </p>

                            <Link
                                className="df-ledger-link"
                                to={`/documents/${invoice.document_id}`}
                                target="_blank"
                                rel="noopener noreferrer"
                            >
                                Review original invoice
                            </Link>
                        </div>
                    )}

                    <label>
                        Purchase order line

                        <select
                            required
                            value={poLineId}
                            onChange={e => {
                                setPoLineId(e.target.value);
                                setVerified(false);
                                invalidatePreview();
                            }}
                        >
                            <option value="">
                                Select PO line
                            </option>

                            {detail.lines.map(item => (
                                <option
                                    key={item.po_version_line_id}
                                    value={item.po_version_line_id}
                                >
                                    Line {item.line_no}
                                    {" · "}
                                    {item.description}
                                    {" · Remaining "}
                                    {item.remaining_quantity}
                                    {" "}
                                    {item.uom}
                                </option>
                            ))}
                        </select>
                    </label>

                    {line && (
                        <div className="df-ledger-info">
                            <p>
                                Available quantity:{" "}
                                {line.remaining_quantity} {line.uom}
                            </p>

                            <p>
                                Remaining gross:{" "}
                                {formatMoney(
                                    line.remaining_gross,
                                    detail.order.currency,
                                )}
                            </p>
                        </div>
                    )}

                    <label>
                        Quantity to allocate

                        <input
                            type="number"
                            required
                            min="0.001"
                            step="0.001"
                            value={quantity}
                            onChange={e => {
                                setQuantity(e.target.value);
                                setVerified(false);
                                invalidatePreview();
                            }}
                        />
                    </label>

                    <label>
                        Reviewer justification

                        <textarea
                            required
                            minLength={10}
                            maxLength={500}
                            rows={3}
                            dir="auto"
                            value={note}
                            onChange={e => {
                                setNote(e.target.value);
                                invalidatePreview();
                            }}
                        />
                    </label>

                    <label className="df-ledger-check">
                        <input
                            type="checkbox"
                            checked={verified}
                            onChange={e =>
                                setVerified(e.target.checked)
                            }
                        />

                        I reviewed the original invoice and PO.
                        The source quantities, units and amounts
                        are correct and refer to the same items.
                    </label>

                    <button
                        type="submit"
                        className="df-ledger-btn df-ledger-btn--primary"
                        disabled={
                            !invoice
                            || !line
                            || !quantity
                            || !verified
                            || note.trim().length < 10
                        }
                    >
                        Preview allocation
                    </button>
                </fieldset>
            </form>

            {error && (
                <p role="alert" className="df-ledger-error">
                    {error}
                </p>
            )}

            {notice && (
                <p role="status" className="df-ledger-info">
                    {notice}
                </p>
            )}

            {pending && (
                <div className="df-ledger-confirm">
                    <h4>Review financial impact</h4>

                    <div className="df-ledger-kpis">
                        <div>
                            <span>Posting amount</span>
                            <strong>
                                {formatMoney(
                                    pending.result.gross,
                                    pending.result.currency,
                                )}
                            </strong>
                        </div>

                        <div>
                            <span>Remaining before</span>
                            <strong>
                                {formatMoney(
                                    pending.result.po_gross_before,
                                    pending.result.currency,
                                )}
                            </strong>
                        </div>

                        <div>
                            <span>Remaining after</span>
                            <strong>
                                {formatMoney(
                                    pending.result.po_gross_after,
                                    pending.result.currency,
                                )}
                            </strong>
                        </div>
                    </div>

                    <p>
                        Quantity: {pending.result.po_quantity_before}
                        {" → "}
                        {pending.result.po_quantity_after}
                    </p>

                    <p>
                        Nothing is posted until you confirm.
                    </p>

                    <div className="df-ledger-actions">
                        <button
                            type="button"
                            disabled={busy}
                            className="df-ledger-btn df-ledger-btn--primary"
                            onClick={() => void confirm()}
                        >
                            {busy
                                ? "Recording…"
                                : "Confirm financial posting"}
                        </button>

                        <button
                            type="button"
                            disabled={busy}
                            className="df-ledger-btn"
                            onClick={() => setPending(null)}
                        >
                            Close preview
                        </button>
                    </div>
                </div>
            )}
        </section>
    );
}


function ImpactPanel({
    detail,
}: {
    detail: Detail;
}) {
    const [version, setVersion] = useState("");
    const [result, setResult] = useState<Impact | null>(null);
    const [busy, setBusy] = useState(false);
    const [error, setError] = useState("");

    const drafts = detail.versions.filter(
        item => item.status === "DRAFT",
    );

    async function preview(cancellation: boolean) {
        if (busy || (!cancellation && !version)) {
            return;
        }

        setBusy(true);
        setError("");
        setResult(null);

        try {
            const data = await apiRequest<Impact>(
                `/purchase-orders/${
                    encodeURIComponent(
                        detail.order.purchase_order_id,
                    )
                }/impact-preview`,
                {
                    requiresAuth: true,
                    query: cancellation
                        ? { cancellation: true }
                        : { proposed_version_id: version },
                },
            );

            setResult(data);

        } catch (e) {
            setError(errorMessage(e));

        } finally {
            setBusy(false);
        }
    }

    return (
        <section className="df-ledger-card">
            <h3>Version change impact</h3>

            <p className="df-ledger-muted">
                Preview amendments and cancellations
                before modifying financial records.
            </p>

            <div className="df-ledger-actions">
                <label>
                    Proposed version

                    <select
                        value={version}
                        disabled={busy}
                        onChange={e => {
                            setVersion(e.target.value);
                            setResult(null);
                        }}
                    >
                        <option value="">
                            Select draft version
                        </option>

                        {drafts.map(item => (
                            <option key={item.id} value={item.id}>
                                Version {item.version_no}
                            </option>
                        ))}
                    </select>
                </label>

                <button
                    type="button"
                    className="df-ledger-btn df-ledger-btn--primary"
                    disabled={!version || busy}
                    onClick={() => void preview(false)}
                >
                    Preview amendment
                </button>

                <button
                    type="button"
                    className="df-ledger-btn"
                    disabled={busy || !detail.order.po_version_id}
                    onClick={() => void preview(true)}
                >
                    Preview cancellation
                </button>
            </div>

            {error && (
                <p className="df-ledger-error" role="alert">
                    {error}
                </p>
            )}

            {result && (
                <div className="df-ledger-confirm">
                    <h4>
                        {result.change_type.replaceAll("_", " ")}
                    </h4>

                    <div className="df-ledger-kpis">
                        <div>
                            <span>Current value</span>
                            <strong>
                                {formatMoney(
                                    result.before_ordered_gross,
                                    result.currency,
                                )}
                            </strong>
                        </div>

                        <div>
                            <span>Proposed value</span>
                            <strong>
                                {formatMoney(
                                    result.proposed_ordered_gross,
                                    result.currency,
                                )}
                            </strong>
                        </div>

                        <div>
                            <span>Existing net invoiced</span>
                            <strong>
                                {formatMoney(
                                    result.existing_posted_gross,
                                    result.currency,
                                )}
                            </strong>
                        </div>
                    </div>

                    <p>
                        Hypothetical remaining value if
                        all existing postings remain:{" "}
                        <strong>
                            {formatMoney(
                                result.projected_remaining_if_all_postings_remain,
                                result.currency,
                            )}
                        </strong>
                    </p>

                    <p>
                        Existing ledger events:{" "}
                        {result.existing_ledger_events}
                    </p>

                    {result.requires_reconciliation_review && (
                        <p className="df-ledger-warning">
                            Financial reconciliation is required.
                        </p>
                    )}

                    <details>
                        <summary>
                            Compare version lines
                        </summary>

                        <pre className="df-ledger-json">
                            {JSON.stringify(
                                result.line_changes,
                                null,
                                2,
                            )}
                        </pre>
                    </details>

                    <Table
                        title="Potentially affected invoices"
                        columns={[
                            ["invoice_number", "Invoice"],
                            ["currency", "Currency"],
                            ["invoice_gross", "Gross"],
                            ["outstanding_gross", "Outstanding"],
                            ["document_id", "Source"],
                        ]}
                        rows={result.affected_invoices}
                    />

                    <p className="df-ledger-warning">
                        {result.warning}
                    </p>

                    {!result.confirmation_available && (
                        <p className="df-ledger-muted">
                            Confirmation is unavailable until
                            revision reconciliation is integrated.
                        </p>
                    )}
                </div>
            )}
        </section>
    );
}


function OrderDetail({
    id,
    close,
}: {
    id: string;
    close: () => void;
}) {
    const [tab, setTab] = useState<
        "lines" |
        "invoices" |
        "ledger" |
        "versions" |
        "sources" |
        "allocation"
    >("lines");

    const load = useCallback(
        (signal: AbortSignal) =>
            apiRequest<Detail>(
                `/orders/ledger/${encodeURIComponent(id)}`,
                {
                    requiresAuth: true,
                    signal,
                    cache: "no-store",
                },
            ),
        [id],
    );

    const resource = useWorkspaceResource(load);
    const detail = resource.data;

    if (!detail) {
        return (
            <>
                <button
                    className="df-ledger-btn"
                    type="button"
                    onClick={close}
                >
                    Back to orders
                </button>

                <Loading
                    loading={resource.loading}
                    error={resource.error}
                    retry={resource.refresh}
                />
            </>
        );
    }

    const order = detail.order;

    const progress =
        order.invoicing_progress == null
            ? null
            : Number(order.invoicing_progress) * 100;

    const validProgress =
        progress !== null && Number.isFinite(progress);

    return (
        <div className="df-ledger">
            <div className="df-ledger-actions">
                <button
                    type="button"
                    className="df-ledger-btn"
                    onClick={close}
                >
                    ← Back to orders
                </button>

                <button
                    type="button"
                    className="df-ledger-btn"
                    onClick={resource.refresh}
                >
                    Refresh
                </button>
            </div>

            <section className="df-ledger-card">
                <div className="df-ledger-header">
                    <div>
                        <span className="df-ledger-eyebrow">
                            PURCHASE ORDER
                        </span>

                        <h2 dir="auto">
                            {order.po_number ?? "Purchase order"}
                        </h2>

                        <p dir="auto">
                            {order.supplier_name ?? "Unknown supplier"}
                        </p>
                    </div>

                    <Status value={order.approval_status} />
                </div>

                <div className="df-ledger-properties">
                    <div>
                        <span>Project</span>
                        <strong dir="auto">
                            {order.project_name ?? "—"}
                        </strong>
                    </div>

                    <div>
                        <span>Currency</span>
                        <strong>{order.currency ?? "—"}</strong>
                    </div>

                    <div>
                        <span>Tax identity</span>
                        <strong>{order.tax_id ?? "Not verified"}</strong>
                    </div>

                    <div>
                        <span>Effective version</span>
                        <strong>{order.version_no ?? "None"}</strong>
                    </div>
                </div>

                <Link
                    className="df-ledger-link"
                    to={`/documents/${order.document_id}`}
                >
                    Open original purchase order
                </Link>
            </section>

            <div className="df-ledger-kpis">
                <div>
                    <span>Ordered gross</span>
                    <strong>
                        {formatMoney(
                            order.ordered_gross,
                            order.currency,
                        )}
                    </strong>
                </div>

                <div>
                    <span>Net invoiced</span>
                    <strong className="df-ledger-blue">
                        {formatMoney(
                            order.invoiced_gross,
                            order.currency,
                        )}
                    </strong>
                </div>

                <div>
                    <span>Remaining to invoice</span>
                    <strong
                        className={
                            order.remaining_gross != null
                            && Number(order.remaining_gross) < 0
                                ? "df-ledger-negative"
                                : ""
                        }
                    >
                        {formatMoney(
                            order.remaining_gross,
                            order.currency,
                        )}
                    </strong>
                </div>

                <div>
                    <span>Invoicing progress</span>
                    <strong>
                        {validProgress && progress !== null
                            ? `${progress.toFixed(1)}%`
                            : "—"}
                    </strong>
                </div>
            </div>

            <section className="df-ledger-card">
                <h3>Independent business lifecycles</h3>

                {validProgress && progress !== null && (
                    <div
                        className="df-ledger-progress"
                        role="meter"
                        aria-label="Invoicing progress"
                        aria-valuemin={0}
                        aria-valuemax={100}
                        aria-valuenow={
                            Math.max(
                                0,
                                Math.min(100, progress),
                            )
                        }
                        aria-valuetext={`${progress.toFixed(1)} percent`}
                    >
                        <span
                            style={{
                                width: `${
                                    Math.max(
                                        0,
                                        Math.min(100, progress),
                                    )
                                }%`,
                            }}
                        />
                    </div>
                )}

                <div className="df-ledger-lifecycles">
                    {Object.entries(detail.lifecycles).map(
                        ([name, value]) => (
                            <div key={name}>
                                <span>
                                    {name[0].toUpperCase()
                                        + name.slice(1)}
                                </span>

                                <Status value={value} />
                            </div>
                        ),
                    )}
                </div>

                <p className="df-ledger-muted">
                    {detail.payment_scope}
                    {" "}
                    {detail.document_status_reason}
                </p>

                <p className="df-ledger-muted">
                    Invoice issuance does not establish payment
                    or delivery.
                </p>
            </section>

            <nav
                className="df-ledger-tabs"
                aria-label="Order detail sections"
            >
                {([
                    ["lines", "PO lines"],
                    ["invoices", "Linked invoices"],
                    ["ledger", "Ledger"],
                    ["versions", "Versions"],
                    ["sources", "Sources & exceptions"],
                    ["allocation", "New allocation"],
                ] as const).map(([key, label]) => (
                    <button
                        key={key}
                        type="button"
                        aria-pressed={tab === key}
                        onClick={() => setTab(key)}
                    >
                        {label}
                    </button>
                ))}
            </nav>

            {tab === "lines" && (
                <Table
                    title="Effective version line balances"
                    columns={[
                        ["line_no", "Line"],
                        ["item_code", "Code"],
                        ["description", "Description"],
                        ["uom", "Unit"],
                        ["unit_price", "Unit price"],
                        ["ordered_quantity", "Ordered qty"],
                        ["invoiced_quantity", "Invoiced qty"],
                        ["remaining_quantity", "Remaining qty"],
                        ["fulfilled_quantity", "Fulfilled qty"],
                        ["discount_amount", "Discount"],
                        ["tax_amount", "Tax"],
                        ["ordered_gross", "Ordered gross"],
                        ["invoiced_gross", "Invoiced gross"],
                        ["remaining_gross", "Remaining gross"],
                        ["deadline", "Deadline"],
                    ]}
                    rows={detail.lines}
                />
            )}

            {tab === "invoices" && (
                <>
                <Table
                    title="Linked invoice obligations"
                    columns={[
                        ["invoice_number", "Invoice"],
                        ["supplier_name", "Supplier"],
                        ["approval_status", "Approval"],
                        ["currency", "Currency"],
                        ["invoice_gross", "Gross"],
                        ["allocated_gross", "Allocated"],
                        ["credited_gross", "Credits"],
                        ["paid_gross", "Paid"],
                        ["outstanding_gross", "Outstanding"],
                        ["due_date", "Verified due date"],
                        ["overdue", "Overdue"],
                        ["document_id", "Source"],
                    ]}
                    rows={detail.invoices}

                />

                <LifecycleEvidencePanel
                    mode="date"
                    orderId={id}
                    invoices={detail.invoices}
                    refresh={resource.refresh}
                />

                </>

            )}

            {tab === "ledger" && (
                <>
                    <Table
                        title="Immutable reconciliation ledger"
                        columns={[
                            ["posted_at", "Posted at"],
                            ["event_kind", "Event"],
                            ["version_no", "PO version"],
                            ["signed_quantity", "Quantity"],
                            ["signed_net", "Net"],
                            ["signed_discount", "Discount"],
                            ["signed_tax", "Tax"],
                            ["signed_gross", "Gross"],
                            ["currency", "Currency"],
                            ["reviewer_note", "Reviewer note"],
                            ["source_document_id", "Source"],
                            ["audit_log_id", "Audit ID"],
                        ]}
                        rows={detail.events}
                    />

                    {detail.events_truncated && (
                        <p className="df-ledger-warning">
                            Showing the latest 200 ledger events.
                            Older entries remain in the database.
                        </p>
                    )}
                </>
            )}

            {tab === "versions" && (
                <>
                    <Table
                        title="Purchase order version history"
                        columns={[
                            ["version_no", "Version"],
                            ["status", "Status"],
                            ["currency", "Currency"],
                            ["change_reason", "Change reason"],
                            ["created_at", "Created at"],
                            ["effective_at", "Effective at"],
                            ["source_document_id", "Source"],
                        ]}
                        rows={detail.versions}
                    />

                    <ImpactPanel detail={detail} />
                </>
            )}

            {tab === "sources" && (

                <>

                    <LifecycleEvidencePanel
                        mode="link"
                        orderId={id}
                        invoices={detail.invoices}
                        refresh={resource.refresh}
                    />
                    <Table
                        title="Canonical document provenance"
                        columns={[
                            ["source_kind", "Source type"],
                            ["source_version", "Version"],
                            ["linked_at", "Linked at"],
                            ["document_id", "Document"],
                        ]}
                        rows={detail.sources}
                    />

                    <Table
                        title="Business exceptions"
                        columns={[
                            ["code", "Code"],
                            ["severity", "Severity"],
                            ["status", "Status"],
                            ["created_at", "Created at"],
                        ]}
                        rows={detail.exceptions}
                    />
                </>
            )}

            {tab === "allocation" && (
                <AllocationForm
                    detail={detail}
                    refresh={resource.refresh}
                />
            )}
        </div>
    );
}


function OrdersList() {
    const [params, setParams] = useSearchParams();

    const selected = params.get("order");

    const query = params.get("q") ?? "";
    const currency = params.get("currency") ?? "";

    const requestedPage = Number(
        params.get("page") ?? 1,
    );

    const page = Number.isSafeInteger(requestedPage)
        && requestedPage > 0
            ? requestedPage
            : 1;

    const [search, setSearch] = useState(query);
    const [draftCurrency, setDraftCurrency] =
        useState(currency);

    const load = useCallback(
        (signal: AbortSignal) =>
            apiRequest<Page<Order>>(
                "/orders/ledger",
                {
                    requiresAuth: true,
                    signal,
                    query: {
                        q: query,
                        currency: currency || undefined,
                        page,
                        size: 20,
                    },
                },
            ),
        [query, currency, page],
    );

    const resource = useWorkspaceResource(load);

    function update(
        changes: Record<string, string | null>,
    ) {
        setParams(previous => {
            const next = new URLSearchParams(previous);

            next.set("tab", "orders");

            for (const [key, value] of Object.entries(changes)) {
                if (value === null || value === "") {
                    next.delete(key);
                } else {
                    next.set(key, value);
                }
            }

            return next;
        });
    }

    if (selected) {
        return (
            <OrderDetail
                key={selected}
                id={selected}
                close={() => update({ order: null })}
            />
        );
    }

    return (
        <div className="df-ledger">
            <section className="df-ledger-card">
                <div className="df-ledger-header">
                    <div>
                        <span className="df-ledger-eyebrow">
                            ORDER MANAGEMENT
                        </span>

                        <h2>Purchase Orders</h2>

                        <p>
                            Track effective versions,
                            invoice balances and financial history.
                        </p>
                    </div>

                    <button
                        type="button"
                        className="df-ledger-btn"
                        onClick={resource.refresh}
                    >
                        Refresh
                    </button>
                </div>

                <form
                    className="df-ledger-filter"
                    onSubmit={event => {
                        event.preventDefault();

                        update({
                            q: search.trim(),
                            currency: draftCurrency.trim(),
                            page: "1",
                        });
                    }}
                >
                    <label className="df-ledger-search">
                        Search orders

                        <input
                            value={search}
                            maxLength={150}
                            placeholder="PO number, supplier, project or item"
                            onChange={e => setSearch(e.target.value)}
                        />
                    </label>

                    <label>
                        Currency

                        <input
                            value={draftCurrency}
                            maxLength={3}
                            pattern="[A-Z]{3}"
                            placeholder="All"
                            onChange={e =>
                                setDraftCurrency(
                                    e.target.value.toUpperCase(),
                                )
                            }
                        />
                    </label>

                    <button
                        type="submit"
                        className="df-ledger-btn df-ledger-btn--primary"
                    >
                        Apply filters
                    </button>
                </form>

                <Loading
                    loading={resource.loading}
                    error={resource.error}
                    retry={resource.refresh}
                />

                {resource.data && (
                    <>
                        {!resource.data.items.length ? (
                            <p className="df-ledger-empty">
                                No purchase orders match your search.
                            </p>
                        ) : (
                            <div className="df-ledger-table-scroll">
                                <table className="df-ledger-table">
                                    <thead>
                                        <tr>
                                            <th scope="col">PO number</th>
                                            <th scope="col">Supplier</th>
                                            <th scope="col">Project</th>
                                            <th scope="col">Ordered</th>
                                            <th scope="col">Invoiced</th>
                                            <th scope="col">Remaining</th>
                                            <th scope="col">Invoicing</th>
                                            <th scope="col">Details</th>
                                        </tr>
                                    </thead>

                                    <tbody>
                                        {resource.data.items.map(order => (
                                            <tr key={order.purchase_order_id}>
                                                <td dir="auto">
                                                    <strong>
                                                        {order.po_number ?? "—"}
                                                    </strong>

                                                    <small>
                                                        Version {order.version_no ?? "—"}
                                                    </small>
                                                </td>

                                                <td dir="auto">
                                                    {order.supplier_name ?? "—"}
                                                </td>

                                                <td dir="auto">
                                                    {order.project_name ?? "—"}
                                                </td>

                                                <td>
                                                    {formatMoney(
                                                        order.ordered_gross,
                                                        order.currency,
                                                    )}
                                                </td>

                                                <td>
                                                    {formatMoney(
                                                        order.invoiced_gross,
                                                        order.currency,
                                                    )}
                                                </td>

                                                <td>
                                                    <span
                                                        className={
                                                            order.remaining_gross != null
                                                            && Number(order.remaining_gross) < 0
                                                                ? "df-ledger-negative"
                                                                : ""
                                                        }
                                                    >
                                                        {formatMoney(
                                                            order.remaining_gross,
                                                            order.currency,
                                                        )}
                                                    </span>
                                                </td>

                                                <td>
                                                    <Status
                                                        value={
                                                            order.invoicing_status
                                                            ?? "NOT_EVALUATED"
                                                        }
                                                    />
                                                </td>

                                                <td>
                                                    <button
                                                        type="button"
                                                        className="df-ledger-btn"
                                                        onClick={() =>
                                                            update({
                                                                order: order.purchase_order_id,
                                                            })
                                                        }
                                                    >
                                                        Open
                                                    </button>
                                                </td>
                                            </tr>
                                        ))}
                                    </tbody>
                                </table>
                            </div>
                        )}

                        <div className="df-ledger-pagination">
                            <button
                                type="button"
                                className="df-ledger-btn"
                                disabled={page <= 1}
                                onClick={() =>
                                    update({ page: String(page - 1) })
                                }
                            >
                                Previous
                            </button>

                            <span>
                                Page {page}
                                {" · "}
                                {resource.data.total} records
                            </span>

                            <button
                                type="button"
                                className="df-ledger-btn"
                                disabled={
                                    page * 20 >= resource.data.total
                                }
                                onClick={() =>
                                    update({ page: String(page + 1) })
                                }
                            >
                                Next
                            </button>
                        </div>
                    </>
                )}
            </section>
        </div>
    );
}


export default function OrderLedgerPanel() {
    return <OrdersList />;
}