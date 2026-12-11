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

    return (

        <section className={panel}>

            <h2 className="font-semibold text-lg mb-4">
                {title}
            </h2>

            {!rows.length ? (

                <p className="local-empty">
                    No stored records.
                </p>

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

    return (

        <div className="local-pagination">

            <button
                type="button"
                className={button}
                disabled={page <= 1}
                onClick={() => setPage(page - 1)}
            >
                Previous
            </button>

            <span>Page {page}</span>

            <button
                type="button"
                className={button}
                disabled={!hasNext}
                onClick={() => setPage(page + 1)}
            >
                Next
            </button>

        </div>

    );

}


function OverviewPanel({
    financial,
}: {
    financial: boolean;
}) {

    const load = useCallback(

        async (signal: AbortSignal) => {

            const dashboard =
                await apiRequest<Record<string, number>>(
                    "/operations/live/dashboard",
                    {
                        requiresAuth: true,
                        signal,
                    },
                );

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

            <button
                type="button"
                className={button}
                onClick={resource.refresh}
            >
                Refresh overview
            </button>

            <ResourceMessage
                loading={resource.loading}
                error={resource.error}
            >

                {resource.data && (

                    <>

                        <div className="local-kpi-grid mt-4">

                            {counters.map(([key, name]) => (

                                <div
                                    className="local-kpi-card"
                                    key={key}
                                >

                                    <span>{name}</span>

                                    <strong>

                                        {resource.data?.dashboard[key] ?? "—"}

                                    </strong>

                                </div>

                            ))}

                        </div>

                        {resource.data.analytics && (

                            <>

                                <p className="local-muted mb-4">

                                    Orders without canonical versions:{" "}

                                    {
                                        resource.data.analytics
                                            .orders_without_versions
                                    }.

                                    These records are not included
                                    in effective order balances.

                                </p>

                                <Table
                                    title="Effective purchase orders by currency"
                                    columns={[
                                        ["currency", "Currency"],
                                        ["ordered", "Ordered"],
                                        ["invoiced", "Invoiced"],
                                        ["remaining", "Remaining"],
                                    ]}
                                    rows={resource.data.analytics.orders}
                                />

                                <Table
                                    title="Approved invoice payables by currency"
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
                                    title="Open business exceptions"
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
                                    >
                                        Financial actions
                                    </Link>

                                    <Link
                                        className={button}
                                        to="/operations/business?tab=alerts"
                                    >
                                        Business alerts
                                    </Link>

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
                        title="Monthly approved spend (past 12 months)"
                        columns={[
                            ["spend_month", "Month"],
                            ["currency", "Currency"],
                            ["approved_total", "Approved spend"],
                            ["document_count", "Documents"],
                        ]}
                        rows={resource.data.monthly.items}
                    />

                    <p className="local-muted mb-4">

                        Approved document spend is distinct
                        from posted ledger spend and actual payments.

                    </p>

                    <Table
                        title="Supplier summary"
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


function NotificationsPanel() {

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

        <section className={panel}>

            <div className="local-actions mb-4">

                <label>

                    <input
                        type="checkbox"
                        checked={unreadOnly}
                        onChange={e => {

                            setUnreadOnly(e.target.checked);

                            setPage(1);

                        }}
                    />

                    {" "}Unread only

                </label>

                <button
                    type="button"
                    className={button}
                    disabled={
                        busy || !resource.data?.unread
                    }
                    onClick={() => void mark()}
                >
                    Mark all read
                </button>

                <button
                    type="button"
                    className={button}
                    onClick={resource.refresh}
                >
                    Refresh
                </button>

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
                            className="font-semibold"
                            aria-live="polite"
                        >

                            Unread: {resource.data.unread}

                        </p>

                        {!resource.data.items.length && (

                            <p className="local-empty">
                                No notifications.
                            </p>

                        )}

                        {resource.data.items.map(note => (

                            <article
                                key={note.id}
                                className="border-b border-[#EAECF0] py-4"
                            >

                                <h3 className="font-semibold">

                                    {note.title}

                                    {!note.read && " • Unread"}

                                </h3>

                                <p dir="auto">{note.body}</p>

                                <small>{note.at}</small>

                                <div className="local-actions mt-2">

                                    {note.document_id && (

                                        <Link
                                            className={button}
                                            to={`/documents/${encodeURIComponent(
                                                note.document_id,
                                            )}`}
                                        >

                                            Open document

                                        </Link>

                                    )}

                                    {!note.read && (

                                        <button
                                            type="button"
                                            className={button}
                                            disabled={busy}
                                            onClick={() =>
                                                void mark(note.id)
                                            }
                                        >

                                            Mark read

                                        </button>

                                    )}

                                </div>

                            </article>

                        ))}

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
                title="Access denied"
            >

                <p role="alert">

                    403 — You do not have permission
                    to access this business view.

                </p>

                <Link to="/operations/business">

                    Back to overview

                </Link>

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
            title="Business Workspace"
            description="PostgreSQL-backed business records"
        >

            <p className="local-muted mb-4">

                Live PostgreSQL records · no synthetic data ·
                financial values separated by currency.

            </p>

            <nav
                className="local-actions mb-5"
                aria-label="Business views"
            >

                {tabs.map(name => (

                    <button
                        type="button"
                        key={name}
                        aria-pressed={tab === name}
                        className={`df-btn ${
                            tab === name

                                ? "df-btn--primary"

                                : "df-btn--secondary"
                        }`}
                        onClick={() =>
                            setParams({ tab: name })
                        }
                    >

                        {labels[name] ?? name}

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