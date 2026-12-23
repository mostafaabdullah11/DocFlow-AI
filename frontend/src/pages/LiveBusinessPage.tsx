import { useUiText } from "../context/LanguageContext";
import {
    useCallback,
    useState,
} from "react";

import {
    Link,
    useSearchParams,
} from "react-router-dom";

import AriesWorkspace from "../components/layout/AriesWorkspace";

import {
    ResourceMessage,
    useWorkspaceResource,
} from "../components/workspace/WorkspaceUI";

import { useAuth } from "../context/AuthContext";
import { hasPermission } from "../types/auth";
import { apiRequest } from "../services/api";

import {
    errorMessage,
} from "../services/workspaceService";

import {
    AccountPanel,
    AuditPanel,
} from "./LiveAccountPanel";

import LiveReportsPanel from "./LiveReportsPanel";
import OrderLedgerPanel from "./OrderLedgerPanel";

import LedgerActionsPanel, {
    BusinessAlertsPanel,
} from "./LedgerActionsPanel";


type Cell =
    string | number | boolean | null;

type Row =
    Record<string, Cell>;

type Column =
    [string, string];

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


const panel =
    "rounded-2xl border border-[#EAECF0] bg-white p-5 mb-5";

const button =
    "df-btn df-btn--secondary";


const ownCounters: Column[] = [
    ["processing", "Processing"],
    ["awaiting_review", "Awaiting review"],
    ["approved", "Approved"],
    ["rejected", "Rejected"],
];

// Plain-language help and a destination for every overview card.
const COUNTER_INFO: Record<
    string,
    { hint: string; to?: string; tone: string }
> = {
    processing: { hint: "The AI is still reading these files.", to: "/documents?status=PROCESSING", tone: "blue" },
    uploaded: { hint: "Files received by the system.", to: "/documents", tone: "blue" },
    processed: { hint: "Files the AI has finished reading.", to: "/documents?bucket=processed", tone: "blue" },
    awaiting_review: { hint: "Check the extracted fields, then approve.", to: "/documents?bucket=review", tone: "amber" },
    approved: { hint: "Checked and approved documents.", to: "/documents?status=APPROVED", tone: "green" },
    rejected: { hint: "Sent back with a reason.", to: "/documents", tone: "red" },
    potential_duplicates: { hint: "Same supplier and document number seen before.", to: "/documents?bucket=duplicates", tone: "red" },
    unacknowledged_validation_errors: { hint: "Values that failed a check and need a decision.", to: "/documents?bucket=warnings", tone: "red" },
    low_confidence_warnings: { hint: "Fields the AI was unsure about.", to: "/documents?bucket=warnings", tone: "amber" },
    pending_approvals: { hint: "Documents waiting for an approver.", to: "/documents?bucket=review", tone: "amber" },
    documents_with_open_anomalies: { hint: "Unusual amounts or details to look at.", to: "/documents", tone: "red" },
};

const TAB_HELP: Record<string, string> = {
    overview: "A summary of your company's documents. Select a card to open the matching documents.",
    orders: "Purchase orders and how much of each has been invoiced.",
    actions: "Record payments, credits and other financial actions.",
    reports: "Spending and payment reports, separated by currency.",
    alerts: "Business problems that need attention, such as overdue or mismatched documents.",
    notifications: "Messages about your documents, such as approvals and rejections.",
    settings: "Your profile, password, two-step verification and company settings.",
    audit: "Who did what and when, for every change in your company.",
};

const counters: Column[] = [
    ["uploaded", "Uploaded"],
    ["processed", "Processed"],
    ["awaiting_review", "Awaiting review"],
    ["approved", "Approved"],
    ["potential_duplicates", "Potential duplicates"],
    [
        "unacknowledged_validation_errors",
        "Unacknowledged validation errors",
    ],
    [
        "low_confidence_warnings",
        "Low-confidence warnings",
    ],
    ["pending_approvals", "Pending approvals"],
    [
        "documents_with_open_anomalies",
        "Documents with open anomalies",
    ],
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

        <section className={panel}>

            <h2 className="font-semibold text-lg mb-4">
                {title}
            </h2>

            {!rows.length ? (

                <p className="local-empty">{uiText("No stored records.")}</p>

            ) : (

                <div className="local-table-scroll">

                    <table className="local-table">

                        <thead>

                            <tr>

                                {columns.map(([key, name]) => (

                                    <th key={key} scope="col">
                                        {name}
                                    </th>

                                ))}

                            </tr>

                        </thead>

                        <tbody>

                            {rows.map((row, index) => (

                                <tr
                                    key={String(
                                        row.id
                                        ?? row.purchase_order_id
                                        ?? index,
                                    )}
                                >

                                    {columns.map(([key]) => (

                                        <td key={key} dir="auto">

                                            {row[key] == null
                                                ? "—"
                                                : String(row[key])}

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
                className={button}
                disabled={page <= 1}
                onClick={() => setPage(page - 1)}
            >{uiText("Previous")}</button>

            <span>{uiText("Page ")}{page}</span>

            <button
                type="button"
                className={button}
                disabled={!hasNext}
                onClick={() => setPage(page + 1)}
            >{uiText("Next")}</button>

        </div>

    );

}


function OverviewPanel({
    financial,
}: {
    financial: boolean;
}) {
  const uiText = useUiText();


    const load = useCallback(

        async (signal: AbortSignal) => {

            const dashboard = financial
                ? await apiRequest<Record<string, number>>(
                    "/operations/live/dashboard",
                    { requiresAuth: true, signal },
                )
                : (await apiRequest<{ my_work: Record<string, number> }>(
                    "/dashboard/v2",
                    { requiresAuth: true, signal },
                )).my_work;

            const analytics = financial

                ? await apiRequest<Overview>(
                    "/analytics/overview",
                    {
                        requiresAuth: true,
                        signal,
                    },
                )

                : null;

            return {
                dashboard,
                analytics,
            };

        },

        [financial],

    );

    const resource = useWorkspaceResource(load);

    return (

        <>

            <div className="bw-steps" aria-label={uiText("How it works")}>

                <Link className="bw-step" to="/upload">
                    <b>1</b>
                    <span>
                        <strong>{uiText("Upload")}</strong>
                        <small>{uiText("Add an invoice, purchase order or receipt.")}</small>
                    </span>
                </Link>

                <Link className="bw-step" to="/documents?bucket=review">
                    <b>2</b>
                    <span>
                        <strong>{uiText("Review")}</strong>
                        <small>{uiText("Check the fields the AI extracted and fix any mistakes.")}</small>
                    </span>
                </Link>

                <Link className="bw-step" to="/documents?bucket=review">
                    <b>3</b>
                    <span>
                        <strong>{uiText("Approve")}</strong>
                        <small>{uiText("Approve or reject the document. Everyone involved is notified.")}</small>
                    </span>
                </Link>

            </div>

            <div className="bw-toolbar">

                <button
                    type="button"
                    className={button}
                    onClick={resource.refresh}
                >{uiText("Refresh overview")}</button>

            </div>

            <ResourceMessage
                loading={resource.loading}
                error={resource.error}
            >

                {resource.data && (

                    <>

                        <div className="bw-kpi-grid">

                            {(financial ? counters : ownCounters).map(([key, name]) => {

                                const info = COUNTER_INFO[key];

                                const content = (
                                    <>
                                        <span className="bw-kpi-label">{uiText(name)}</span>

                                        <strong>

                                            {resource.data?.dashboard[key] ?? "—"}

                                        </strong>

                                        {info && <small>{uiText(info.hint)}</small>}
                                    </>
                                );

                                const className =
                                    `bw-kpi bw-kpi--${info?.tone ?? "blue"}`;

                                return info?.to ? (

                                    <Link
                                        className={className}
                                        key={key}
                                        to={info.to}
                                    >
                                        {content}
                                    </Link>

                                ) : (

                                    <div className={className} key={key}>
                                        {content}
                                    </div>

                                );

                            })}

                        </div>

                        {resource.data.analytics && (

                            <>

                                <p className="local-muted mb-4">{uiText("Orders without canonical versions:")}{" "}

                                    {
                                        resource.data.analytics
                                            .orders_without_versions
                                    }.

                                    These records are not included
                                    in effective order balances.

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

                                <p className="local-muted mb-4">

                                    Outstanding balances require the reviewed
                                    reversal-aware database migration.

                                    These figures must not be treated as
                                    release-verified accounting reports
                                    before reconciliation testing.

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

                                <div className="local-actions mb-4">

                                    <Link
                                        className="df-btn df-btn--primary"
                                        to="/operations/business?tab=orders"
                                    >
                                        Purchase orders
                                    </Link>

                                    <Link
                                        className={button}
                                        to="/operations/business?tab=actions"
                                    >{uiText("Financial actions")}</Link>

                                    <Link
                                        className={button}
                                        to="/operations/business?tab=alerts"
                                    >{uiText("Business alerts")}</Link>

                                </div>

                            </>

                        )}

                    </>

                )}

            </ResourceMessage>

        </>

    );

}


function ReportsPanel() {
  const uiText = useUiText();


    const [page, setPage] = useState(1);

    const load = useCallback(

        async (signal: AbortSignal) => {

            const [monthly, suppliers] = await Promise.all([

                apiRequest<{ items: Row[] }>(
                    "/analytics/spend/monthly",
                    {
                        requiresAuth: true,
                        signal,
                    },
                ),

                apiRequest<{ items: Row[] }>(
                    "/analytics/suppliers",
                    {
                        requiresAuth: true,
                        signal,
                        query: {
                            page,
                            size: 20,
                        },
                    },
                ),

            ]);

            return {
                monthly,
                suppliers,
            };

        },

        [page],

    );

    const resource = useWorkspaceResource(load);

    return (

        <ResourceMessage
            loading={resource.loading}
            error={resource.error}
        >

            {resource.data && (

                <>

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

                    <p className="local-muted mb-4">{uiText("Approved document spend is distinct from posted ledger spend and actual payments.")}</p>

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
                        hasNext={
                            resource.data.suppliers.items.length === 20
                        }
                        setPage={setPage}
                    />

                </>

            )}

        </ResourceMessage>

    );

}


function noteTime(value: string) {

    const date = new Date(value);

    return Number.isNaN(date.getTime())
        ? value
        : date.toLocaleString();

}


function NotificationsPanel() {
  const uiText = useUiText();


    const [page, setPage] = useState(1);

    const [unreadOnly, setUnreadOnly] =
        useState(false);

    const [busy, setBusy] =
        useState(false);

    const [failure, setFailure] =
        useState("");

    const load = useCallback(

        (signal: AbortSignal) =>

            apiRequest<Page<Note> & { unread: number }>(
                "/notifications",
                {
                    requiresAuth: true,
                    signal,
                    query: {
                        page,
                        size: 20,
                        unread_only: unreadOnly,
                    },
                },
            ),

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

        <section className={`${panel} nt-panel`}>

            <div className="nt-toolbar">

                <label className="nt-filter">

                    <input
                        type="checkbox"
                        checked={unreadOnly}
                        onChange={e => {

                            setUnreadOnly(e.target.checked);

                            setPage(1);

                        }}
                    />

                    {" "}{uiText("Unread only")}</label>

                <div className="nt-toolbar-actions">

                    <button
                        type="button"
                        className={button}
                        disabled={
                            busy || !resource.data?.unread
                        }
                        onClick={() => void mark()}
                    >{uiText("Mark all read")}</button>

                    <button
                        type="button"
                        className={button}
                        onClick={resource.refresh}
                    >{uiText("Refresh")}</button>

                </div>

            </div>

            {failure && (

                <p
                    role="alert"
                    className="local-message local-message--error"
                >

                    {failure}

                </p>

            )}

            <ResourceMessage
                loading={resource.loading}
                error={resource.error}
            >

                {resource.data && (

                    <>

                        <p
                            className={`nt-count${resource.data.unread ? " nt-count--active" : ""}`}
                            aria-live="polite"
                        >{uiText("Unread: ")}{resource.data.unread}

                        </p>

                        {!resource.data.items.length && (

                            <div className="nt-empty">

                                <strong>{uiText("No notifications.")}</strong>

                                <span>{uiText("You're all caught up. Messages about your documents appear here.")}</span>

                            </div>

                        )}

                        <div className="nt-list">

                        {resource.data.items.map(note => (

                            <article
                                key={note.id}
                                className={`nt-item${note.read ? "" : " nt-item--unread"}`}
                            >

                                <h3>

                                    {!note.read && (
                                        <span className="nt-dot" aria-hidden="true" />
                                    )}

                                    <span dir="auto">{note.title}</span>

                                    {!note.read && (
                                        <span className="nt-badge">{uiText("New")}</span>
                                    )}

                                </h3>

                                <p dir="auto">{note.body}</p>

                                <time dateTime={note.at}>{noteTime(note.at)}</time>

                                <div className="nt-actions">

                                    {note.document_id && (

                                        <Link
                                            className={button}
                                            to={`/documents/${encodeURIComponent(
                                                note.document_id,
                                            )}`}
                                        >{uiText("Open document")}</Link>

                                    )}

                                    {!note.read && (

                                        <button
                                            type="button"
                                            className={button}
                                            disabled={busy}
                                            onClick={() =>
                                                void mark(note.id)
                                            }
                                        >{uiText("Mark read")}</button>

                                    )}

                                </div>

                            </article>

                        ))}

                        </div>

                        <Pager
                            page={page}
                            hasNext={
                                page * 20 < resource.data.total
                            }
                            setPage={setPage}
                        />

                    </>

                )}

            </ResourceMessage>

        </section>

    );

}


export default function LiveBusinessPage() {
  const uiText = useUiText();


    const { user } = useAuth();

    const [params, setParams] =
        useSearchParams();

    const administrator =
        hasPermission(user, "audit:view");

    const financial =
        hasPermission(user, "analytics:view");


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

        : [

            "overview",
            "notifications",
            "settings",

        ];


    if (administrator) {

        tabs.push("audit");

    }


    const requested =
        params.get("tab") ?? "overview";

    if (!tabs.includes(requested)) {

        return (

            <AriesWorkspace
                active="business"
                title={uiText("Access denied")}
            >

                <p role="alert">{uiText("403 — You do not have permission to access this business view.")}</p>

                <Link to="/operations/business">{uiText("Back to overview")}</Link>

            </AriesWorkspace>

        );

    }


    const tab = tabs.includes(requested)

        ? requested

        : "overview";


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
            description={uiText("Your company's documents, orders, alerts and settings in one place.")}
        >

            <nav
                className="bw-tabs"
                aria-label={uiText("Business views")}
            >

                {tabs.map(name => (

                    <button
                        type="button"
                        key={name}
                        aria-pressed={tab === name}
                        className="bw-tab"
                        onClick={() =>
                            setParams({ tab: name })
                        }
                    >

                        {uiText(labels[name] ?? name)}

                    </button>

                ))}

            </nav>

            {TAB_HELP[tab] && (

                <p className="bw-tab-help">{uiText(TAB_HELP[tab])}</p>

            )}


            {tab === "overview" && (

                <OverviewPanel
                    key={`${user?.id}:${financial}`}
                    financial={financial}
                />

            )}


            {tab === "orders" && financial && (

                <OrderLedgerPanel

                    key={`${user?.company_id}:${user?.id}`}

                />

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

                <BusinessAlertsPanel

                    key={`${user?.company_id}:${user?.id}`}

                />

            )}


            {tab === "notifications" && (

                <NotificationsPanel

                    key={user?.id}

                />

            )}


            {tab === "settings" && (

                <AccountPanel

                    key={user?.id}

                />

            )}


            {tab === "audit" && administrator && (

                <AuditPanel

                    key={user?.id}

                />

            )}

        </AriesWorkspace>

    );

}