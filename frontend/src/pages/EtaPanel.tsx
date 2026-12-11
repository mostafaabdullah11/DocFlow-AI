import { useCallback, useState } from "react";
import { Link } from "react-router-dom";

import {
    useWorkspaceResource,
} from "../components/workspace/WorkspaceUI";

import { apiRequest } from "../services/api";
import { errorMessage } from "../services/workspaceService";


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

const states = [
    "VALID",
    "INVALID",
    "SUBMITTED",
    "REJECTED",
    "CANCELLED",
];

const day = (offset: number) =>
    new Date(
        Date.now() + offset * 86400000
    ).toISOString().slice(0, 10);


function Timeline({
    record,
}: {
    record: EtaRecord;
}) {

    const [page, setPage] = useState(1);

    const load = useCallback(
        (signal: AbortSignal) =>
            apiRequest<Page<Event>>(
                `/eta/documents/${encodeURIComponent(record.id)}/timeline`,
                {
                    requiresAuth: true,
                    signal,
                    query: {
                        page,
                        size: 50,
                    },
                },
            ),
        [record.id, page],
    );

    const resource = useWorkspaceResource(load);

    return (
        <section className="email-card">

            <h2>
                Status history: {record.official_uuid}
            </h2>

            {resource.loading && (
                <p role="status">Loading history…</p>
            )}

            {resource.error && (
                <p role="alert">
                    {resource.error}
                    <button onClick={resource.refresh}>
                        Retry history
                    </button>
                </p>
            )}

            {resource.data && (
                <>
                    {!resource.data.items.length && (
                        <p>No recorded status changes.</p>
                    )}

                    {resource.data.items.map(event => (
                        <p key={event.id}>
                            {event.observed_at}:{" "}
                            {event.old_status ?? "First observation"}
                            {" → "}
                            {event.new_status}
                        </p>
                    ))}

                    <div className="email-toolbar">

                        <button
                            disabled={page === 1}
                            onClick={() => setPage(p => p - 1)}
                        >
                            Previous history
                        </button>

                        <span>Page {page}</span>

                        <button
                            disabled={resource.data.items.length < 50}
                            onClick={() => setPage(p => p + 1)}
                        >
                            Next history
                        </button>

                    </div>
                </>
            )}

        </section>
    );
}


export default function EtaPanel() {

    const loadStatus = useCallback(
        (signal: AbortSignal) =>
            apiRequest<Status>(
                "/eta/sync-status",
                {
                    requiresAuth: true,
                    signal,
                },
            ),
        [],
    );

    const status = useWorkspaceResource(loadStatus);

    const [draft, setDraft] =
        useState<Filters>(empty);

    const [filters, setFilters] =
        useState<Filters>(empty);

    const [page, setPage] = useState(1);

    const [selected, setSelected] =
        useState<string | null>(null);

    const [account, setAccount] = useState("");

    const [direction, setDirection] =
        useState<"Sent" | "Received">("Received");

    const [start, setStart] =
        useState(() => day(-7));

    const [end, setEnd] =
        useState(() => day(0));

    const [busy, setBusy] = useState(false);

    const [notice, setNotice] = useState("");

    const loadRecords = useCallback(
        (signal: AbortSignal) =>
            apiRequest<Page<EtaRecord>>(
                "/eta/documents",
                {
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
                },
            ),
        [page, filters],
    );

    const records = useWorkspaceResource(loadRecords);

    const connections = (
        status.data?.connections ?? []
    ).filter(c => !c.disconnected_at);

    const connection =
        connections.find(c => c.id === account)
        ?? connections[0];

    const current = records.data?.items.find(
        r => r.id === selected
    );


    async function sync() {

        if (!connection || busy) return;

        setNotice("");

        const from = new Date(`${start}T00:00:00Z`);

        const to = new Date(`${end}T23:59:59Z`);

        if (
            !Number.isFinite(+from)
            || !Number.isFinite(+to)
            || to <= from
            || +to - +from > 30 * 86400000
        ) {

            setNotice(
                "Choose a UTC date range of at most 30 days."
            );

            return;
        }

        setBusy(true);

        try {

            const result = await apiRequest<{
                observed_records: number;
                status_events: number;
            }>(
                `/eta/connections/${encodeURIComponent(connection.id)}/sync`,
                {
                    method: "POST",
                    requiresAuth: true,
                    timeoutMs: 120000,
                    body: {
                        start: from.toISOString(),
                        end: to.toISOString(),
                        direction,
                    },
                },
            );

            setNotice(
                `Read-only sync completed: ${result.observed_records} observed records, ${result.status_events} status changes.`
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
        <section
            className="email-inbox"
            aria-label="ETA eInvoicing"
        >

            <div className="email-card">

                <h2>ETA eInvoicing — read only</h2>

                <p>
                    External tax status is not local approval
                    or proof of payment. No issuing,
                    cancellation, rejection or payment
                    operations are available.
                </p>

                {status.loading && (
                    <p role="status">
                        Loading ETA connections…
                    </p>
                )}

                {status.error && (
                    <p role="alert">
                        {status.error}
                        <button onClick={status.refresh}>
                            Retry ETA connections
                        </button>
                    </p>
                )}

                {status.data && (
                    <>
                        <p>
                            Latest observed record:{" "}
                            {status.data.last_record_checked_at ?? "None"}
                        </p>

                        {!connection ? (

                            <p>
                                EXTERNAL_ACCESS_PENDING — contact
                                the authorized integration administrator
                                to provision tenant credentials.
                            </p>

                        ) : (

                            <form
                                onSubmit={e => {
                                    e.preventDefault();
                                    void sync();
                                }}
                            >

                                <label>
                                    ETA account
                                    <select
                                        value={connection.id}
                                        onChange={e => setAccount(e.target.value)}
                                    >
                                        {connections.map(c => (
                                            <option
                                                key={c.id}
                                                value={c.id}
                                            >
                                                {c.account_label}
                                            </option>
                                        ))}
                                    </select>
                                </label>

                                <p>
                                    Readiness:{" "}
                                    <strong>{connection.readiness}</strong>
                                    {connection.last_error_category &&
                                        ` · ${connection.last_error_category}`}
                                </p>

                                <label>
                                    Sync direction
                                    <select
                                        value={direction}
                                        onChange={e =>
                                            setDirection(
                                                e.target.value as "Sent" | "Received"
                                            )
                                        }
                                    >
                                        <option value="Sent">Issued</option>
                                        <option value="Received">Received</option>
                                    </select>
                                </label>

                                <label>
                                    From UTC
                                    <input
                                        type="date"
                                        required
                                        value={start}
                                        onChange={e => setStart(e.target.value)}
                                    />
                                </label>

                                <label>
                                    To UTC
                                    <input
                                        type="date"
                                        required
                                        value={end}
                                        onChange={e => setEnd(e.target.value)}
                                    />
                                </label>

                                <button
                                    disabled={busy}
                                    type="submit"
                                >
                                    {busy
                                        ? "Synchronizing…"
                                        : "Sync ETA records"}
                                </button>

                                <small>
                                    Requires deployment-provisioned
                                    read-only authorization.
                                    Never enter a normal account password here.
                                </small>

                            </form>

                        )}
                    </>
                )}

                {notice && <p role="status">{notice}</p>}

            </div>

            <div className="email-card">

                <h2>Stored ETA documents</h2>

                <form
                    onSubmit={e => {
                        e.preventDefault();
                        if (draft.direction && !draft.tax_id.trim()) return;
                        setSelected(null);
                        setPage(1);
                        setFilters({ ...draft });
                    }}
                >

                    <label>
                        UUID or internal ID
                        <input
                            value={draft.q}
                            maxLength={128}
                            onChange={e =>
                                setDraft(p => ({
                                    ...p,
                                    q: e.target.value,
                                }))
                            }
                        />
                    </label>

                    <label>
                        External status
                        <select
                            value={draft.status}
                            onChange={e =>
                                setDraft(p => ({
                                    ...p,
                                    status: e.target.value,
                                }))
                            }
                        >
                            <option value="">All statuses</option>
                            {states.map(s => (
                                <option key={s}>{s}</option>
                            ))}
                        </select>
                    </label>

                    <label>
                        Document direction
                        <select
                            value={draft.direction}
                            onChange={e =>
                                setDraft(p => ({
                                    ...p,
                                    direction: e.target.value,
                                }))
                            }
                        >
                            <option value="">All documents</option>
                            <option value="Sent">Issued</option>
                            <option value="Received">Received</option>
                        </select>
                    </label>

                    <label>
                        Tax ID for direction filter
                        <input
                            value={draft.tax_id}
                            required={!!draft.direction}
                            maxLength={256}
                            onChange={e =>
                                setDraft(p => ({
                                    ...p,
                                    tax_id: e.target.value,
                                }))
                            }
                        />
                    </label>

                    <button type="submit">
                        Apply ETA filters
                    </button>

                </form>

                {records.loading && (
                    <p role="status">Loading ETA documents…</p>
                )}

                {records.error && (
                    <p role="alert">
                        {records.error}
                        <button onClick={records.refresh}>
                            Retry ETA documents
                        </button>
                    </p>
                )}

                {records.data && (
                    <>
                        {!records.data.items.length && (
                            <p>
                                No stored ETA records match these filters.
                            </p>
                        )}

                        {records.data.items.map(r => (
                            <article className="email-card" key={r.id}>

                                <h3 dir="auto">
                                    {r.internal_id ?? r.official_uuid}
                                </h3>

                                <p>Official UUID: {r.official_uuid}</p>

                                <p>
                                    {r.record_type} · External status:{" "}
                                    <strong>{r.external_status}</strong>
                                </p>

                                <p>
                                    Issuer: {r.issuer_tax_id ?? "Unknown"}
                                    {" · "}
                                    Receiver: {r.receiver_tax_id ?? "Unknown"}
                                </p>

                                <p>
                                    Reported amount:{" "}
                                    {r.reported_total ?? "Unknown"}
                                    {" "}{r.reported_currency}
                                </p>

                                <p>
                                    Last checked:{" "}
                                    {r.status_checked_at ?? "Unknown"}
                                </p>

                                <p>
                                    Local approval:{" "}
                                    {r.local_approval_status ?? "Not linked"}
                                    {r.archived_at && " · Archived"}
                                </p>

                                <p>Payment: not established by ETA.</p>

                                {r.canonical_document_id ? (

                                    <Link
                                        to={`/documents/${encodeURIComponent(r.canonical_document_id)}`}
                                    >
                                        Open linked internal document
                                    </Link>

                                ) : (

                                    <p>
                                        Canonical linkage requires human review.
                                    </p>

                                )}

                                <p>
                                    <button
                                        aria-pressed={selected === r.id}
                                        onClick={() => setSelected(r.id)}
                                    >
                                        View status history
                                    </button>
                                </p>

                            </article>
                        ))}

                        <div className="email-toolbar">

                            <button
                                disabled={page === 1}
                                onClick={() => {
                                    setSelected(null);
                                    setPage(p => p - 1);
                                }}
                            >
                                Previous ETA page
                            </button>

                            <span>Page {page}</span>

                            <button
                                disabled={records.data.items.length < 20}
                                onClick={() => {
                                    setSelected(null);
                                    setPage(p => p + 1);
                                }}
                            >
                                Next ETA page
                            </button>

                        </div>
                    </>
                )}

            </div>

            {current && (
                <Timeline key={current.id} record={current} />
            )}

        </section>
    );

}