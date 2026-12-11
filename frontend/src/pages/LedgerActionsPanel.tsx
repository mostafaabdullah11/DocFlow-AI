import {
    useCallback,
    useState,
} from "react";

import type { FormEvent } from "react";

import { Link } from "react-router-dom";

import { useAuth } from "../context/AuthContext";
import { apiRequest, isApiClientError } from "../services/api";

import {
    errorMessage,
} from "../services/workspaceService";

import {
    useWorkspaceResource,
} from "../components/workspace/WorkspaceUI";

import "../styles/orderLedger.css";
import "../styles/ledgerActions.css";


type Kind =
    | "PAYMENT"
    | "FULFILMENT"
    | "REVERSAL"
    | "CREDIT"
    | "AMENDMENT"
    | "CANCELLATION";

type DataRow = Record<string, unknown>;

type Order = {
    purchase_order_id: string;
    po_number: string | null;
    supplier_name: string | null;
    currency: string | null;
};

type Invoice = {
    invoice_id: string;
    document_id: string;
    invoice_number: string | null;
    invoice_gross: string;
    outstanding_gross: string;
    currency: string;
};

type Line = {
    po_version_line_id: string;
    line_no: number;
    description: string;
    uom: string;
    ordered_quantity: string;
    fulfilled_quantity: string;
};

type Event = {
    id: string;
    allocation_id: string;
    event_kind: string;
    signed_gross: string;
    currency: string;
    posted_at: string;
};

type Version = {
    id: string;
    version_no: number;
    status: string;
    source_document_id: string | null;
};

type Detail = {
    order: Order;
    invoices: Invoice[];
    lines: Line[];
    events: Event[];
    versions: Version[];
};

type Evidence = {
    id: string;
    original_filename: string;
    doc_type: string;
};

type CreditLine = {
    id: string;
    document_id: string;
    credit_number: string | null;
    description: string | null;
    line_no: number;
    quantity: string;
    net_amount: string;
    tax_amount: string;
    currency: string;
};

type ActionBody = {
    kind: Kind;
    target_id: string;
    evidence_document_id?: string;
    proposed_version_id?: string;
    credit_note_line_id?: string;
    amount?: string;
    quantity?: string;
    occurred_at?: string;
    note: string;
    verified: boolean;
    idempotency_key: string;
};

type Preview = {
    kind: Kind;
    impact: Record<string, unknown>;
    preview_digest: string;
    posted: boolean;
};

type ActionResult = {
    kind: Kind;
    event_id: string;
    posted: boolean;
    replayed: boolean;
};

type Alerts = {
    over_invoiced: DataRow[];
    invoice_review: DataRow[];
    open_exceptions: DataRow[];
    maximum_per_category: number;
};


const actionNames: Record<Kind, string> = {
    PAYMENT: "Payment",
    FULFILMENT: "Delivery",
    REVERSAL: "Reversal",
    CREDIT: "Credit note",
    AMENDMENT: "Amendment",
    CANCELLATION: "Cancellation",
};


const descriptions: Record<Kind, string> = {
    PAYMENT:
        "Record an independently verified payment. " +
        "This does not transfer money.",

    FULFILMENT:
        "Record actual delivered or completed quantity " +
        "against an approved purchase order line.",

    REVERSAL:
        "Create a compensating ledger entry. " +
        "The original posting remains in history.",

    CREDIT:
        "Post an approved full credit against an original allocation.",

    AMENDMENT:
        "Activate an approved draft purchase order version. " +
        "Orders with existing financial history require reconciliation.",

    CANCELLATION:
        "Cancel an effective order using approved cancellation evidence. " +
        "Historical documents and versions are retained.",
};


function value(input: unknown): string {
    if (input == null || input === "") {
        return "—";
    }

    return typeof input === "object"
        ? JSON.stringify(input)
        : String(input);
}


function label(input: string) {
    return input
        .replaceAll("_", " ")
        .replace(/^\w/, c => c.toUpperCase());
}


function validMoney(input: string) {
    return /^\d{1,12}(\.\d{1,2})?$/.test(input)
        && Number(input) > 0;
}


function validQuantity(input: string) {
    return /^\d{1,15}(\.\d{1,3})?$/.test(input)
        && Number(input) > 0;
}


function nowLocal() {
    const date = new Date();

    return new Date(
        date.getTime()
        - date.getTimezoneOffset() * 60000,
    ).toISOString().slice(0, 16);
}


function ResourceState({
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
                <p role="status" className="df-ledger-empty">
                    Loading financial records…
                </p>
            )}

            {error && (
                <div role="alert" className="df-ledger-error">
                    {error}

                    <button
                        type="button"
                        className="df-ledger-btn"
                        onClick={retry}
                    >
                        Retry
                    </button>
                </div>
            )}
        </>
    );
}


function SourceLink({
    id,
    children,
}: {
    id: string;
    children: string;
}) {
    return (
        <Link
            className="df-ledger-link"
            to={`/documents/${encodeURIComponent(id)}`}
            target="_blank"
            rel="noopener noreferrer"
        >
            {children}
        </Link>
    );
}


function AlertTable({
    title,
    columns,
    rows,
}: {
    title: string;
    columns: [string, string][];
    rows: DataRow[];
}) {
    return (
        <section className="df-ledger-card">

            <h3>{title}</h3>

            {!rows.length ? (

                <p className="df-ledger-empty">
                    No matching stored records.
                </p>

            ) : (

                <div className="df-ledger-table-scroll">

                    <table className="df-ledger-table">

                        <thead>
                            <tr>
                                {columns.map(([key, name]) => (
                                    <th scope="col" key={key}>
                                        {name}
                                    </th>
                                ))}
                            </tr>
                        </thead>

                        <tbody>

                            {rows.map((row, index) => (

                                <tr key={String(row.id ?? index)}>

                                    {columns.map(([key]) => (

                                        <td key={key} dir="auto">

                                            {key === "document_id" && row[key] ? (

                                                <SourceLink
                                                    id={String(row[key])}
                                                >
                                                    View document
                                                </SourceLink>

                                            ) : key === "purchase_order_id" && row[key] ? (

                                                <Link
                                                    className="df-ledger-link"
                                                    to={
                                                        "/operations/business?tab=orders&order="
                                                        + encodeURIComponent(
                                                            String(row[key]),
                                                        )
                                                    }
                                                >
                                                    View order
                                                </Link>

                                            ) : (

                                                value(row[key])

                                            )}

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


export function BusinessAlertsPanel() {

    const load = useCallback(

        (signal: AbortSignal) =>

            apiRequest<Alerts>(
                "/ledger/actions/alerts",
                {
                    requiresAuth: true,
                    signal,
                    cache: "no-store",
                },
            ),

        [],

    );

    const resource = useWorkspaceResource(load);

    const data = resource.data;

    return (
        <div className="df-ledger">

            <section className="df-ledger-card">

                <div className="df-ledger-header">

                    <div>
                        <span className="df-ledger-eyebrow">
                            OPERATIONS MONITORING
                        </span>

                        <h2>Business Alerts</h2>

                        <p>
                            Current ledger balances and open review cases.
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

                <ResourceState
                    loading={resource.loading}
                    error={resource.error}
                    retry={resource.refresh}
                />

                {data && (

                    <>

                        <div className="df-ledger-kpis">

                            <div>
                                <span>Over-invoiced orders shown</span>
                                <strong className="df-ledger-negative">
                                    {data.over_invoiced.length}
                                </strong>
                            </div>

                            <div>
                                <span>Invoice review records shown</span>
                                <strong>
                                    {data.invoice_review.length}
                                </strong>
                            </div>

                            <div>
                                <span>Open exceptions shown</span>
                                <strong>
                                    {data.open_exceptions.length}
                                </strong>
                            </div>

                        </div>

                        <p className="df-ledger-muted">
                            At most {data.maximum_per_category}
                            {" "}records per category.
                            These counts are not company-wide totals
                            when additional records exist.
                        </p>

                    </>

                )}

            </section>

            {data && (

                <>

                    <AlertTable
                        title="Over-invoiced orders"
                        columns={[
                            ["po_number", "Purchase order"],
                            ["currency", "Currency"],
                            ["ordered_gross", "Ordered"],
                            ["invoiced_gross", "Invoiced"],
                            ["remaining_gross", "Remaining"],
                            ["purchase_order_id", "Details"],
                        ]}
                        rows={data.over_invoiced}
                    />

                    <AlertTable
                        title="Invoice reconciliation review"
                        columns={[
                            ["invoice_number", "Invoice"],
                            ["currency", "Currency"],
                            ["invoice_gross", "Invoice gross"],
                            ["allocated_gross", "Allocated"],
                            ["credited_gross", "Credited"],
                            ["paid_gross", "Paid"],
                            ["outstanding_gross", "Outstanding"],
                            ["document_id", "Source"],
                        ]}
                        rows={data.invoice_review}
                    />

                    <AlertTable
                        title="Open exception cases"
                        columns={[
                            ["code", "Code"],
                            ["severity", "Severity"],
                            ["created_at", "Created"],
                            ["document_id", "Document"],
                            ["purchase_order_id", "Order"],
                        ]}
                        rows={data.open_exceptions}
                    />

                </>

            )}

        </div>
    );
}


function ImpactSummary({
    preview,
}: {
    preview: Preview;
}) {
    const summaryFields = [
        "currency",
        "amount",
        "quantity",
        "uom",
        "fulfilled_before",
        "fulfilled_after",
        "remaining_after",
        "gross_adjustment",
        "quantity_adjustment",
        "allocated_after",
        "credited_after",
        "outstanding_after",
        "old_status",
        "new_status",
        "proposed_gross",
    ];

    const entries = summaryFields.filter(
        key => preview.impact[key] != null,
    );

    return (
        <section className="df-ledger-confirm">

            <h3>Review operation impact</h3>

            <p className="df-ledger-muted">
                Preview only. No ledger record has been
                created at this stage.
            </p>

            {entries.length > 0 && (

                <div className="df-ledger-kpis">

                    {entries.map(key => (

                        <div key={key}>

                            <span>{label(key)}</span>

                            <strong>
                                {value(preview.impact[key])}
                            </strong>

                        </div>

                    ))}

                </div>

            )}

            <details>

                <summary>Full source and impact details</summary>

                <pre className="df-ledger-json">
                    {JSON.stringify(preview.impact, null, 2)}
                </pre>

            </details>

        </section>
    );
}


function ActionForm({
    detail,
    kind,
    refresh,
}: {
    detail: Detail;
    kind: Kind;
    refresh: () => void;
}) {

    const [target, setTarget] = useState("");
    const [evidenceId, setEvidenceId] = useState("");
    const [proposedId, setProposedId] = useState("");
    const [creditId, setCreditId] = useState("");

    const [amount, setAmount] = useState("");
    const [quantity, setQuantity] = useState("");
    const [occurredAt, setOccurredAt] = useState(nowLocal);

    const [note, setNote] = useState("");
    const [verified, setVerified] = useState(false);

    const [evidenceSearch, setEvidenceSearch] = useState("");
    const [evidenceQuery, setEvidenceQuery] = useState("");

    const [creditSearch, setCreditSearch] = useState("");
    const [creditQuery, setCreditQuery] = useState("");

    const [busy, setBusy] = useState(false);
    const [attempted, setAttempted] = useState(false);

    const [error, setError] = useState("");
    const [notice, setNotice] = useState("");

    const [pending, setPending] = useState<{
        body: ActionBody;
        preview: Preview;
    } | null>(null);

    const isPayment = kind === "PAYMENT";
    const isDelivery = kind === "FULFILMENT";
    const isReversal = kind === "REVERSAL";
    const isCredit = kind === "CREDIT";
    const isAmendment = kind === "AMENDMENT";
    const isCancellation = kind === "CANCELLATION";

    const evidenceRequired =
        isPayment || isDelivery || isCancellation;

    const requiresDate =
        isPayment || isDelivery;

    const evidenceResource = useWorkspaceResource(

        useCallback(

            (signal: AbortSignal) => {

                if (!evidenceRequired) {

                    return Promise.resolve({
                        items: [] as Evidence[],
                        truncated: false,
                    });

                }

                return apiRequest<{
                    items: Evidence[];
                    truncated: boolean;
                }>(
                    "/ledger/actions/evidence",
                    {
                        requiresAuth: true,
                        signal,
                        query: { q: evidenceQuery },
                    },
                );

            },

            [evidenceRequired, evidenceQuery],

        ),

    );

    const creditsResource = useWorkspaceResource(

        useCallback(

            (signal: AbortSignal) => {

                if (!isCredit) {

                    return Promise.resolve({
                        items: [] as CreditLine[],
                        truncated: false,
                    });

                }

                return apiRequest<{
                    items: CreditLine[];
                    truncated: boolean;
                }>(
                    "/ledger/actions/credit-lines",
                    {
                        requiresAuth: true,
                        signal,
                        query: { q: creditQuery },
                    },
                );

            },

            [isCredit, creditQuery],

        ),

    );

    const evidenceTypes = isPayment
        ? ["PAYMENT_CONFIRMATION", "OTHER"]
        : isDelivery
            ? ["DELIVERY_NOTE"]
            : ["PO_CANCELLATION"];

    const evidence = (
        evidenceResource.data?.items ?? []
    ).filter(
        item => evidenceTypes.includes(item.doc_type),
    );

    const selectedEvidence = evidence.find(
        item => item.id === evidenceId,
    );

    const selectedInvoice = detail.invoices.find(
        item => item.invoice_id === target,
    );

    const selectedLine = detail.lines.find(
        item => item.po_version_line_id === target,
    );

    const selectedCredit = creditsResource.data?.items.find(
        item => item.id === creditId,
    );

    const selectedVersion = detail.versions.find(
        item => item.id === proposedId,
    );

    const reversed = new Set(
        detail.events
            .filter(event => event.event_kind === "REVERSAL")
            .map(event => event.allocation_id),
    );

    const allocationOptions = detail.events.filter(

        event =>

            !reversed.has(event.allocation_id)

            && (

                event.event_kind === "INVOICE"

                || (
                    isReversal
                    && event.event_kind === "CREDIT"
                )

            ),

    );

    const drafts = detail.versions.filter(
        version => version.status === "DRAFT",
    );

    const fixedTarget =
        isAmendment || isCancellation;

    const locked = busy || pending !== null;

    const invalid =
        (!fixedTarget && !target)

        || (isPayment && !validMoney(amount))

        || (isDelivery && !validQuantity(quantity))

        || (requiresDate && !occurredAt)

        || (evidenceRequired && !selectedEvidence)

        || (isCredit && !selectedCredit)

        || (isAmendment && !selectedVersion)

        || note.trim().length < 10

        || !verified;


    function clearVerification() {

        setVerified(false);

        setError("");
        setNotice("");

    }


    async function runPreview(event: FormEvent) {

        event.preventDefault();

        if (locked || invalid) return;

        setBusy(true);
        setError("");
        setNotice("");
        setAttempted(false);

        try {

            const body: ActionBody = {

                kind,

                target_id: fixedTarget
                    ? detail.order.purchase_order_id
                    : target,

                note: note.trim(),

                verified: true,

                idempotency_key: crypto.randomUUID(),

                ...(isPayment ? { amount } : {}),

                ...(isDelivery ? { quantity } : {}),

                ...(requiresDate ? {
                    occurred_at: new Date(
                        occurredAt,
                    ).toISOString(),
                } : {}),

                ...(evidenceRequired ? {
                    evidence_document_id: evidenceId,
                } : {}),

                ...(isAmendment ? {
                    proposed_version_id: proposedId,
                } : {}),

                ...(isCredit ? {
                    credit_note_line_id: creditId,
                } : {}),

            };

            const preview = await apiRequest<Preview>(
                "/ledger/actions/preview",
                {
                    method: "POST",
                    requiresAuth: true,
                    body,
                    timeoutMs: 60000,
                },
            );

            if (preview.posted) {

                throw new Error(
                    "Unexpected preview response.",
                );

            }

            setPending({
                body,
                preview,
            });

        } catch (e) {

            setError(errorMessage(e));

        } finally {

            setBusy(false);

        }

    }


    async function confirm() {

        if (!pending || busy) return;

        setBusy(true);
        setAttempted(true);
        setError("");

        try {

            const result = await apiRequest<ActionResult>(
                "/ledger/actions/confirm",
                {
                    method: "POST",
                    requiresAuth: true,
                    timeoutMs: 60000,
                    body: {
                        ...pending.body,
                        preview_digest:
                            pending.preview.preview_digest,
                    },
                },
            );

            if (!result.posted) {

                throw new Error(
                    "Server did not confirm the operation.",
                );

            }

            setPending(null);
            setAttempted(false);
            setVerified(false);

            setNotice(
                `Operation recorded successfully. Reference: ${result.event_id}`
            );

        } catch (e) {

            if (
                isApiClientError(e)
                && e.status === 409
            ) {

                setError(
                    errorMessage(e)
                    + " Review the current records before preparing another action."
                );

            } else {

                setError(
                    errorMessage(e)
                    + " If the result is uncertain, retry this same confirmation. "
                    + "Do not create another posting."
                );

            }

        } finally {

            setBusy(false);

        }

    }


    return (

        <section className="df-ledger-card df-action-form-card">

            <h3>Record {actionNames[kind]}</h3>

            <p className="df-ledger-muted">
                {descriptions[kind]}
            </p>

            {(isCredit || isAmendment || isCancellation) && (

                <p className="df-ledger-warning">
                    Complex partial credits and order changes
                    with existing allocation history require
                    separate reconciliation review.
                </p>

            )}

            <form
                className="df-ledger-form"
                onSubmit={runPreview}
            >

                <fieldset disabled={locked}>

                    {isPayment && (

                        <>

                            <label>
                                Linked approved invoice

                                <select
                                    required
                                    value={target}
                                    onChange={e => {
                                        setTarget(e.target.value);
                                        clearVerification();
                                    }}
                                >
                                    <option value="">
                                        Select invoice
                                    </option>

                                    {detail.invoices.map(invoice => (

                                        <option
                                            key={invoice.invoice_id}
                                            value={invoice.invoice_id}
                                        >
                                            {invoice.invoice_number ?? "Invoice"}
                                            {" · "}
                                            {invoice.outstanding_gross}
                                            {" "}
                                            {invoice.currency}
                                            {" outstanding"}
                                        </option>

                                    ))}

                                </select>

                            </label>

                            {selectedInvoice && (

                                <div className="df-ledger-info">

                                    <p>
                                        Current invoice outstanding:{" "}
                                        {selectedInvoice.outstanding_gross}
                                        {" "}
                                        {selectedInvoice.currency}
                                    </p>

                                    <SourceLink
                                        id={selectedInvoice.document_id}
                                    >
                                        Open original invoice
                                    </SourceLink>

                                </div>

                            )}

                            <label>

                                Actual payment amount

                                <input
                                    required
                                    inputMode="decimal"
                                    value={amount}
                                    placeholder="0.00"
                                    onChange={e => {
                                        setAmount(e.target.value);
                                        clearVerification();
                                    }}
                                />

                            </label>

                        </>

                    )}

                    {isDelivery && (

                        <>

                            <label>

                                Effective purchase order line

                                <select
                                    value={target}
                                    required
                                    onChange={e => {
                                        setTarget(e.target.value);
                                        clearVerification();
                                    }}
                                >

                                    <option value="">
                                        Select line
                                    </option>

                                    {detail.lines.map(line => (

                                        <option
                                            key={line.po_version_line_id}
                                            value={line.po_version_line_id}
                                        >
                                            Line {line.line_no}
                                            {" · "}
                                            {line.description}
                                            {" · "}
                                            {line.ordered_quantity} {line.uom}
                                        </option>

                                    ))}

                                </select>

                            </label>

                            {selectedLine && (

                                <p className="df-ledger-info">

                                    Ordered: {selectedLine.ordered_quantity}
                                    {" · "}
                                    Fulfilled: {selectedLine.fulfilled_quantity}
                                    {" "}
                                    {selectedLine.uom}

                                </p>

                            )}

                            <label>

                                Verified delivered quantity

                                <input
                                    inputMode="decimal"
                                    required
                                    value={quantity}
                                    placeholder="0.000"
                                    onChange={e => {
                                        setQuantity(e.target.value);
                                        clearVerification();
                                    }}
                                />

                            </label>

                        </>

                    )}

                    {(isReversal || isCredit) && (

                        <label>

                            Original posted allocation

                            <select
                                value={target}
                                required
                                onChange={e => {
                                    setTarget(e.target.value);
                                    clearVerification();
                                }}
                            >

                                <option value="">
                                    Select allocation
                                </option>

                                {allocationOptions.map(event => (

                                    <option
                                        key={event.id}
                                        value={event.allocation_id}
                                    >

                                        {event.event_kind}
                                        {" · "}
                                        {event.signed_gross}
                                        {" "}
                                        {event.currency}
                                        {" · "}
                                        {event.posted_at.slice(0, 10)}

                                    </option>

                                ))}

                            </select>

                        </label>

                    )}

                    {requiresDate && (

                        <label>

                            Actual event date and time

                            <input
                                type="datetime-local"
                                required
                                value={occurredAt}
                                max={nowLocal()}
                                onChange={e => {
                                    setOccurredAt(e.target.value);
                                    clearVerification();
                                }}
                            />

                        </label>

                    )}

                    {evidenceRequired && (

                        <>

                            <div className="df-action-search">

                                <label>

                                    Find approved evidence

                                    <input
                                        value={evidenceSearch}
                                        placeholder="Document filename"
                                        maxLength={150}
                                        onChange={e =>
                                            setEvidenceSearch(e.target.value)
                                        }
                                    />

                                </label>

                                <button
                                    type="button"
                                    className="df-ledger-btn"
                                    onClick={() => {
                                        setEvidenceId("");
                                        clearVerification();
                                        setEvidenceQuery(
                                            evidenceSearch.trim(),
                                        );
                                    }}
                                >
                                    Search
                                </button>

                            </div>

                            <ResourceState
                                loading={evidenceResource.loading}
                                error={evidenceResource.error}
                                retry={evidenceResource.refresh}
                            />

                            {evidenceResource.data?.truncated && (

                                <p className="df-ledger-muted">
                                    More documents exist.
                                    Narrow the search.
                                </p>

                            )}

                            <label>

                                Supporting document

                                <select
                                    required
                                    value={evidenceId}
                                    onChange={e => {
                                        setEvidenceId(e.target.value);
                                        clearVerification();
                                    }}
                                >

                                    <option value="">
                                        Select evidence
                                    </option>

                                    {evidence.map(item => (

                                        <option key={item.id} value={item.id}>

                                            {item.original_filename}
                                            {" · "}
                                            {item.doc_type}

                                        </option>

                                    ))}

                                </select>

                            </label>

                            {selectedEvidence && (

                                <SourceLink id={selectedEvidence.id}>
                                    Review supporting document
                                </SourceLink>

                            )}

                        </>

                    )}

                    {isCredit && (

                        <>

                            <div className="df-action-search">

                                <label>

                                    Search credit note

                                    <input
                                        value={creditSearch}
                                        maxLength={150}
                                        onChange={e =>
                                            setCreditSearch(e.target.value)
                                        }
                                    />

                                </label>

                                <button
                                    type="button"
                                    className="df-ledger-btn"
                                    onClick={() => {
                                        setCreditId("");
                                        clearVerification();
                                        setCreditQuery(
                                            creditSearch.trim(),
                                        );
                                    }}
                                >
                                    Search
                                </button>

                            </div>

                            <ResourceState
                                loading={creditsResource.loading}
                                error={creditsResource.error}
                                retry={creditsResource.refresh}
                            />

                            <label>

                                Approved credit note line

                                <select
                                    required
                                    value={creditId}
                                    onChange={e => {
                                        setCreditId(e.target.value);
                                        clearVerification();
                                    }}
                                >

                                    <option value="">
                                        Select credit line
                                    </option>

                                    {creditsResource.data?.items.map(item => (

                                        <option key={item.id} value={item.id}>

                                            {item.credit_number ?? "Credit note"}
                                            {" · Line "}
                                            {item.line_no}
                                            {" · "}
                                            {item.description ?? ""}
                                            {" · Net "}
                                            {item.net_amount}
                                            {" "}
                                            {item.currency}

                                        </option>

                                    ))}

                                </select>

                            </label>

                            {selectedCredit && (

                                <div className="df-ledger-info">

                                    <p>
                                        Quantity: {selectedCredit.quantity}
                                        {" · Net: "}
                                        {selectedCredit.net_amount}
                                        {" · Tax: "}
                                        {selectedCredit.tax_amount}
                                        {" "}
                                        {selectedCredit.currency}
                                    </p>

                                    <SourceLink id={selectedCredit.document_id}>
                                        Review original credit note
                                    </SourceLink>

                                </div>

                            )}

                        </>

                    )}

                    {isAmendment && (

                        <>

                            <label>

                                Approved draft version

                                <select
                                    required
                                    value={proposedId}
                                    onChange={e => {
                                        setProposedId(e.target.value);
                                        clearVerification();
                                    }}
                                >

                                    <option value="">
                                        Select proposed version
                                    </option>

                                    {drafts.map(version => (

                                        <option key={version.id} value={version.id}>
                                            Version {version.version_no}
                                        </option>

                                    ))}

                                </select>

                            </label>

                            {selectedVersion?.source_document_id && (

                                <SourceLink
                                    id={selectedVersion.source_document_id}
                                >
                                    Review amendment source
                                </SourceLink>

                            )}

                        </>

                    )}

                    <label>

                        Reviewer justification

                        <textarea
                            dir="auto"
                            required
                            minLength={10}
                            maxLength={500}
                            rows={4}
                            value={note}
                            onChange={e => {
                                setNote(e.target.value);
                                clearVerification();
                            }}
                            placeholder="Explain the source verification and reason..."
                        />

                    </label>

                    <label className="df-ledger-check">

                        <input
                            type="checkbox"
                            required
                            checked={verified}
                            onChange={e =>
                                setVerified(e.target.checked)
                            }
                        />

                        I have independently checked the source,
                        identity, quantity, financial values and
                        purpose of this operation.

                    </label>

                    <button
                        type="submit"
                        className="df-ledger-btn df-ledger-btn--primary"
                        disabled={locked || invalid}
                    >
                        {busy ? "Checking…" : "Preview financial impact"}
                    </button>

                </fieldset>

            </form>

            {error && (

                <p role="alert" className="df-ledger-error">
                    {error}
                </p>

            )}

            {notice && (

                <div role="status" className="df-ledger-info">

                    {notice}

                    <button
                        type="button"
                        className="df-ledger-btn"
                        onClick={refresh}
                    >
                        Refresh order balances
                    </button>

                </div>

            )}

            {pending && (

                <>

                    <ImpactSummary preview={pending.preview} />

                    <div className="df-ledger-actions df-action-confirm-actions">

                        <button
                            type="button"
                            disabled={busy}
                            className="df-ledger-btn df-ledger-btn--primary"
                            onClick={() => void confirm()}
                        >
                            {busy
                                ? "Recording…"
                                : attempted
                                    ? "Retry same confirmation"
                                    : "Confirm operation"}
                        </button>

                        <button
                            type="button"
                            disabled={busy || attempted}
                            className="df-ledger-btn"
                            onClick={() => setPending(null)}
                        >
                            Cancel preview
                        </button>

                        {attempted && (

                            <button
                                type="button"
                                disabled={busy}
                                className="df-ledger-btn"
                                onClick={() => {

                                    if (window.confirm(
                                        "Have you checked the audit log and "
                                        + "confirmed the operation result? "
                                        + "Discarding this preview loses its retry key."
                                    )) {

                                        setPending(null);
                                        setAttempted(false);
                                        setVerified(false);
                                        refresh();

                                    }

                                }}
                            >
                                Discard after verification
                            </button>

                        )}

                    </div>

                </>

            )}

        </section>

    );

}


function SelectedOrder({
    id,
    kind,
}: {
    id: string;
    kind: Kind;
}) {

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

    return (

        <>

            <ResourceState
                loading={resource.loading}
                error={resource.error}
                retry={resource.refresh}
            />

            {resource.data && (

                <>

                    <div className="df-ledger-card df-action-order-summary">

                        <div>
                            <span className="df-ledger-eyebrow">
                                SELECTED PURCHASE ORDER
                            </span>

                            <h3 dir="auto">
                                {resource.data.order.po_number ?? "Purchase order"}
                            </h3>

                            <p dir="auto">
                                {resource.data.order.supplier_name ?? "Unknown supplier"}
                            </p>
                        </div>

                        <Link
                            className="df-ledger-btn"
                            to={
                                "/operations/business?tab=orders&order="
                                + encodeURIComponent(id)
                            }
                        >
                            Open order detail
                        </Link>

                    </div>

                    <ActionForm
                        key={`${id}:${kind}`}
                        detail={resource.data}
                        kind={kind}
                        refresh={resource.refresh}
                    />

                </>

            )}

        </>

    );

}


export default function LedgerActionsPanel() {

    const { user } = useAuth();

    const administrator =
        user?.role === "OWNER"
        || user?.role === "ADMIN";

    const financial =
        administrator
        || user?.role === "MANAGER";

    const [kind, setKind] = useState<Kind>("PAYMENT");

    const [query, setQuery] = useState("");
    const [search, setSearch] = useState("");
    const [orderId, setOrderId] = useState("");

    const load = useCallback(

        (signal: AbortSignal) =>

            financial

                ? apiRequest<{
                    items: Order[];
                    total: number;
                }>(
                    "/orders/ledger",
                    {
                        requiresAuth: true,
                        signal,
                        query: {
                            q: query,
                            page: 1,
                            size: 100,
                        },
                    },
                )

                : Promise.resolve({
                    items: [] as Order[],
                    total: 0,
                }),

        [query, financial],

    );

    const resource = useWorkspaceResource(load);

    const availableActions: Kind[] = administrator

        ? [
            "PAYMENT",
            "FULFILMENT",
            "REVERSAL",
            "CREDIT",
            "AMENDMENT",
            "CANCELLATION",
        ]

        : [
            "PAYMENT",
            "FULFILMENT",
            "REVERSAL",
            "CREDIT",
        ];

    if (!financial) {

        return (
            <p role="alert">
                Financial operations require an authorized role.
            </p>
        );

    }

    return (

        <div className="df-ledger df-actions-workspace">

            <section className="df-ledger-card">

                <div className="df-ledger-header">

                    <div>

                        <span className="df-ledger-eyebrow">
                            VERIFIED OPERATIONS
                        </span>

                        <h2>Financial Actions</h2>

                        <p>
                            Record reviewed business events
                            without altering historical ledger entries.
                        </p>

                    </div>

                </div>

                <nav
                    className="df-ledger-tabs"
                    aria-label="Financial action types"
                >

                    {availableActions.map(action => (

                        <button
                            type="button"
                            key={action}
                            aria-pressed={kind === action}
                            onClick={() => setKind(action)}
                        >
                            {actionNames[action]}
                        </button>

                    ))}

                </nav>

                <form
                    className="df-ledger-filter"
                    onSubmit={event => {

                        event.preventDefault();

                        setOrderId("");
                        setQuery(search.trim());

                    }}
                >

                    <label className="df-ledger-search">

                        Find purchase order

                        <input
                            value={search}
                            maxLength={150}
                            placeholder="Order number or supplier"
                            onChange={e => setSearch(e.target.value)}
                        />

                    </label>

                    <button
                        type="submit"
                        className="df-ledger-btn"
                    >
                        Search
                    </button>

                </form>

                <ResourceState
                    loading={resource.loading}
                    error={resource.error}
                    retry={resource.refresh}
                />

                {resource.data && (

                    <>

                        {resource.data.total > 100 && (

                            <p className="df-ledger-muted">

                                More than 100 matching orders.
                                Narrow your search.

                            </p>

                        )}

                        <label className="df-action-order-select">

                            Purchase order

                            <select
                                value={orderId}
                                onChange={e =>
                                    setOrderId(e.target.value)
                                }
                            >

                                <option value="">
                                    Select purchase order
                                </option>

                                {resource.data.items.map(order => (

                                    <option
                                        key={order.purchase_order_id}
                                        value={order.purchase_order_id}
                                    >

                                        {order.po_number ?? "Purchase order"}
                                        {" · "}
                                        {order.supplier_name ?? "Unknown supplier"}
                                        {" · "}
                                        {order.currency ?? "—"}

                                    </option>

                                ))}

                            </select>

                        </label>

                    </>

                )}

            </section>

            {orderId && availableActions.includes(kind) && (

                <SelectedOrder
                    key={orderId}
                    id={orderId}
                    kind={kind}
                />

            )}

        </div>

    );

}