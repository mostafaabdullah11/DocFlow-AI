import { useCallback, useState } from "react";

import {
    apiRequest,
    apiRequestBlob,
} from "../services/api";

import { errorMessage } from "../services/workspaceService";

import {
    ResourceMessage,
    useWorkspaceResource,
} from "../components/workspace/WorkspaceUI";

import LiveForecastPanel from "./LiveForecastPanel";


const reports = [

    ["spend-by-supplier", "Spend by supplier"],
    ["monthly-spend", "Monthly spend"],
    ["approval-turnaround", "Approval turnaround"],
    ["extraction-quality", "Extraction quality"],
    ["anomalies", "Anomalies"],
    ["po-matching", "PO matching"],

] as const;


type Report = typeof reports[number][0];


type Filters = {
    type: Report;
    from: string;
    to: string;
};


type Result = {
    columns: string[];
    items: Record<string, string | number | null>[];
    total: number;
};


const button = "df-btn df-btn--secondary";


function localDate(d: Date) {

    return `${d.getFullYear()}-${String(
        d.getMonth() + 1
    ).padStart(2, "0")}-${String(
        d.getDate()
    ).padStart(2, "0")}`;

}


function defaults(): Filters {

    const now = new Date();

    return {
        type: "monthly-spend",
        from: localDate(
            new Date(now.getFullYear(), 0, 1)
        ),
        to: localDate(now),
    };

}


export default function LiveReportsPanel() {

    const [draft, setDraft] = useState(defaults);

    const [filters, setFilters] = useState(defaults);

    const [page, setPage] = useState(1);

    const [busy, setBusy] = useState(false);

    const [error, setError] = useState("");

    const path = `/reports/${filters.type}`;

    const load = useCallback(
        (signal: AbortSignal) =>
            apiRequest<Result>(
                path,
                {
                    requiresAuth: true,
                    signal,
                    query: {
                        from: filters.from,
                        to: filters.to,
                        format: "json",
                        page,
                        size: 25,
                    },
                },
            ),
        [path, filters, page],
    );

    const resource = useWorkspaceResource(load);


    async function download(
        format: "csv" | "xlsx",
    ) {

        if (busy) return;

        setBusy(true);
        setError("");

        try {

            const blob = await apiRequestBlob(
                path,
                {
                    requiresAuth: true,
                    query: {
                        from: filters.from,
                        to: filters.to,
                        format,
                    },
                },
            );

            const url = URL.createObjectURL(blob);

            const a = document.createElement("a");

            a.href = url;
            a.download = `${filters.type}.${format}`;

            document.body.appendChild(a);
            a.click();
            a.remove();

            window.setTimeout(
                () => URL.revokeObjectURL(url),
                1000,
            );

        } catch (e) {

            setError(errorMessage(e));

        } finally {

            setBusy(false);

        }

    }


    return (
        <>

            <section className="rounded-2xl border border-[#EAECF0] bg-white p-5 mb-5">

                <h2 className="font-semibold text-lg mb-4">
                    Reports center
                </h2>

                <form
                    className="local-form"
                    onSubmit={e => {

                        e.preventDefault();
                        setError("");

                        if (draft.from > draft.to) {

                            setError("Invalid date range.");

                            return;

                        }

                        setPage(1);
                        setFilters({ ...draft });

                    }}
                >

                    <div className="local-filters">

                        <label className="local-field">

                            <span>Report</span>

                            <select
                                value={draft.type}
                                onChange={e =>
                                    setDraft(p => ({
                                        ...p,
                                        type: e.target.value as Report,
                                    }))
                                }
                            >

                                {reports.map(([key, label]) => (
                                    <option key={key} value={key}>
                                        {label}
                                    </option>
                                ))}

                            </select>

                        </label>

                        <label className="local-field">

                            <span>From</span>

                            <input
                                type="date"
                                required
                                value={draft.from}
                                onChange={e =>
                                    setDraft(p => ({
                                        ...p,
                                        from: e.target.value,
                                    }))
                                }
                            />

                        </label>

                        <label className="local-field">

                            <span>To</span>

                            <input
                                type="date"
                                required
                                value={draft.to}
                                onChange={e =>
                                    setDraft(p => ({
                                        ...p,
                                        to: e.target.value,
                                    }))
                                }
                            />

                        </label>

                    </div>

                    <div className="local-actions">

                        <button className="df-btn df-btn--primary">
                            Run report
                        </button>

                        <button
                            type="button"
                            className={button}
                            disabled={
                                busy
                                || resource.loading
                                || !!resource.error
                            }
                            onClick={() => void download("csv")}
                        >
                            CSV
                        </button>

                        <button
                            type="button"
                            className={button}
                            disabled={
                                busy
                                || resource.loading
                                || !!resource.error
                            }
                            onClick={() => void download("xlsx")}
                        >
                            Excel
                        </button>

                    </div>

                </form>

                {error && (

                    <p
                        role="alert"
                        className="local-message local-message--error"
                    >
                        {error}
                    </p>

                )}

                <p className="local-muted my-3">

                    {filters.from} – {filters.to}.

                    Financial amounts are grouped by currency.

                </p>

                <ResourceMessage
                    loading={resource.loading}
                    error={resource.error}
                >

                    {resource.data && (

                        <>

                            <div className="local-table-scroll">

                                <table className="local-table">

                                    <thead>

                                        <tr>

                                            {resource.data.columns.map(c => (

                                                <th key={c} scope="col">

                                                    {c.replaceAll("_", " ")}

                                                </th>

                                            ))}

                                        </tr>

                                    </thead>

                                    <tbody>

                                        {resource.data.items.map((row, i) => (

                                            <tr key={i}>

                                                {resource.data!.columns.map(c => (

                                                    <td key={c}>

                                                        {row[c] ?? "—"}

                                                    </td>

                                                ))}

                                            </tr>

                                        ))}

                                    </tbody>

                                </table>

                            </div>

                            {!resource.data.items.length && (

                                <p className="local-empty">

                                    No records in this date range.

                                </p>

                            )}

                            <div className="local-pagination">

                                <button
                                    type="button"
                                    className={button}
                                    disabled={page <= 1}
                                    onClick={() => setPage(p => p - 1)}
                                >
                                    Previous
                                </button>

                                <span>
                                    Page {page} · {resource.data.total} records
                                </span>

                                <button
                                    type="button"
                                    className={button}
                                    disabled={page * 25 >= resource.data.total}
                                    onClick={() => setPage(p => p + 1)}
                                >
                                    Next
                                </button>

                            </div>

                        </>

                    )}

                </ResourceMessage>

            </section>

            <LiveForecastPanel />

        </>
    );

}