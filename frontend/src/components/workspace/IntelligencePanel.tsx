import { useUiText } from "../../context/LanguageContext";
import {
    useCallback,
    useEffect,
    useState,
} from "react";

import { Link } from "react-router-dom";
import { useAuth } from "../../context/AuthContext";

import {
    apiRequest,
    isApiClientError,
} from "../../services/api";

import {
    workspaceApi,
    errorMessage,
} from "../../services/workspaceService";

import { useWorkspaceResource } from "./WorkspaceUI";

import "../../styles/intelligence.css";

type Money = string | number | null;

type Invoice = {
    number: string | null;
    supplier: string | null;
    date: string | null;
    currency: string | null;
    total: Money;
};

type Anomaly = {
    id: string;
    code: string;
    severity: string;
    explanation: string;
    evidence: Record<string, unknown>;
    status: "OPEN" | "RESOLVED" | "DISMISSED";
    resolution_note: string | null;
};

type Duplicate = {
    id: string;
    document_id: string;
    matched_document_id: string;
    matched_file_name: string;
    matched_document_status: string;
    matched_number: string | null;
    matched_supplier: string | null;
    matched_date: string | null;
    matched_currency: string | null;
    matched_total: Money;
    basis: string;
    similarity_score: Money;
    explanation: Record<string, unknown> | null;
    resolution: string;
    resolution_note: string | null;
};

type LineLink = {
    invoice_line: number;
    allocations: {
        po_line: number;
        quantity: string;
        similarity: number;
    }[];
    unallocated_quantity: string;
    split: boolean;
};

type Suggestion = {
    id: string;
    po_document_id: string;
    rank: number;
    score: Money;
    stale: boolean;
    comparison_exists: boolean;
    breakdown: {
        po_number?: string | null;
        po_supplier?: string | null;
        po_currency?: string | null;
        po_total?: Money;
        reasons?: string[];
        conflicts?: string[];
        anchors?: string[];
        ambiguity_margin?: number;
        matching_model_version?: string;
        breakdown?: Record<string, number>;
        evidence?: Record<string, unknown>[];
        proposed_line_links?: LineLink[];
    };
};

type IntelligenceResult = {
    document_id: string;
    document_type: string;
    status: string;
    archived: boolean;
    revision: string;
    risk_score: number | null;
    risk_level: string | null;
    invoice: Invoice | null;
    anomalies: Anomaly[];
    duplicates: Duplicate[];
    suggestions: Suggestion[];
};

type Decision = {
    title: string;
    description: string;
    endpoint: string;
    body: Record<string, unknown>;
    noteRequired: boolean;
};

const anomalyNames: Record<string, string> = {
    A1: "Unusual invoice amount",
    A2: "Unexpected price increase",
    A3: "Potential split invoice",
    A4: "Round amount without line items",
    A5: "Unusual document date",
    A6: "High-value new supplier",
    A7: "Unexpected tax rate",
    A8: "High-confidence AI value overridden",
};

const basisNames: Record<string, string> = {
    SAME_FILE: "Identical file",
    SAME_SUPPLIER_AND_NUMBER:
        "Same supplier and invoice number",
    SAME_CONTENT: "Similar document content",
    PROBABLE_DUPLICATE: "Probable duplicate",
};

const componentNames: Record<string, string> = {
    po_reference: "PO reference",
    supplier: "Supplier similarity",
    amount: "Amount similarity",
    date: "Document date",
    lines: "Line item alignment",
};

function display(value: unknown): string {
    if (
        value === null ||
        value === undefined ||
        value === ""
    ) {
        return "—";
    }

    return typeof value === "object"
        ? JSON.stringify(value)
        : String(value);
}

function percentage(value: unknown): number | null {
    if (
        value === null ||
        value === undefined ||
        value === ""
    ) {
        return null;
    }

    const n = Number(value);

    return Number.isFinite(n) && n >= 0 && n <= 1
        ? Math.round(n * 100)
        : null;
}

function money(
    value: Money | undefined,
    currency: string | null | undefined,
) {
    return value == null
        ? "—"
        : `${value}${currency ? ` ${currency}` : ""}`;
}

function Pill({ value }: { value: string }) {
    const styles: Record<string, string> = {
        HIGH: "danger",
        CRITICAL: "danger",
        MEDIUM: "warning",
        LOW: "success",
        OPEN: "warning",
        RESOLVED: "success",
        DISMISSED: "neutral",
        CONFIRMED: "danger",
        UNRESOLVED: "warning",
    };

    const style = styles[value] ?? "neutral";

    return (
        <span
            className={`df-intel-pill df-intel-pill--${style}`}
        >
            {value.replaceAll("_", " ")}
        </span>
    );
}

function ScoreBar({
    label,
    value,
}: {
    label: string;
    value: unknown;
}) {
    const score = percentage(value);

    return (
        <div className="df-intel-score">
            <div className="df-intel-score-heading">
                <span>{label}</span>
                <strong>
                    {score === null
                        ? "Not scored"
                        : `${score}%`}
                </strong>
            </div>

            {score !== null && (
                <div
                    className="df-intel-track"
                    role="meter"
                    aria-label={label}
                    aria-valuemin={0}
                    aria-valuemax={100}
                    aria-valuenow={score}
                >
                    <span
                        style={{ width: `${score}%` }}
                    />
                </div>
            )}
        </div>
    );
}

function JsonDetails({
    value,
    label = "View supporting evidence",
}: {
    value: unknown;
    label?: string;
}) {
    if (value == null) return null;

    return (
        <details className="df-intel-details">
            <summary>{label}</summary>
            <pre dir="auto">
                {JSON.stringify(value, null, 2)}
            </pre>
        </details>
    );
}

function DocumentPreview({
    id,
    title,
}: {
    id: string;
    title: string;
}) {
  const uiText = useUiText();

    const [url, setUrl] = useState("");

    const load = useCallback(
        (signal: AbortSignal) =>
            workspaceApi.preview(id, 1, signal),
        [id],
    );

    const resource = useWorkspaceResource(load);

    useEffect(() => {
        if (!resource.data) {
            setUrl("");
            return;
        }

        const next = URL.createObjectURL(resource.data);

        setUrl(next);

        return () => URL.revokeObjectURL(next);
    }, [resource.data]);

    return (
        <div className="df-intel-preview">
            <strong dir="auto">{title}</strong>

            {resource.loading && (
                <p role="status">Loading preview…</p>
            )}

            {resource.error && (
                <p role="alert">
                    Preview unavailable.
                    <button
                        type="button"
                        className="df-intel-link-button"
                        onClick={resource.refresh}
                    >{uiText("Retry")}</button>
                </p>
            )}

            {url && (
                <img
                    src={url}
                    alt={`${title}, first page`}
                />
            )}

            <Link
                className="df-intel-document-link"
                to={`/documents/${encodeURIComponent(id)}`}
            >
                Open full document
            </Link>
        </div>
    );
}

function DuplicateComparison({
    id,
    invoice,
    flag,
}: {
    id: string;
    invoice: Invoice | null;
    flag: Duplicate;
}) {
  const uiText = useUiText();

    const fields = [
        ["Invoice number", invoice?.number, flag.matched_number],
        ["Supplier", invoice?.supplier, flag.matched_supplier],
        ["Date", invoice?.date, flag.matched_date],
        ["Currency", invoice?.currency, flag.matched_currency],
        [
            "Total",
            money(invoice?.total, invoice?.currency),
            money(flag.matched_total, flag.matched_currency),
        ],
    ];

    return (
        <div className="df-intel-comparison">
            <div className="df-intel-preview-grid">
                <DocumentPreview
                    id={id}
                    title="Current invoice"
                />
                <DocumentPreview
                    id={flag.matched_document_id}
                    title={flag.matched_file_name}
                />
            </div>

            <div className="df-intel-table-scroll">
                <table className="df-intel-table">
                    <thead>
                        <tr>
                            <th scope="col">{uiText("Field")}</th>
                            <th scope="col">Current</th>
                            <th scope="col">Candidate</th>
                        </tr>
                    </thead>
                    <tbody>
                        {fields.map(([name, left, right]) => {
                            const same =
                                left != null &&
                                right != null &&
                                left !== "—" &&
                                String(left).trim() ===
                                    String(right).trim();

                            return (
                                <tr
                                    key={name}
                                    className={
                                        same ? "df-intel-equal" : ""
                                    }
                                >
                                    <th scope="row">{name}</th>
                                    <td dir="auto">{display(left)}</td>
                                    <td dir="auto">{display(right)}</td>
                                </tr>
                            );
                        })}
                    </tbody>
                </table>
            </div>

            <p className="df-intel-muted">
                Highlighted values are equal as displayed.
                AI similarity may also use normalized text.
            </p>
        </div>
    );
}

function ReviewerNote({
    note,
}: {
    note: string | null;
}) {
    if (!note) return null;

    return (
        <div className="df-intel-note">
            <strong>Reviewer note</strong>
            <p dir="auto">{note}</p>
        </div>
    );
}

function AnomalyCard({
    flag,
    revision,
    disabled,
    onDecision,
}: {
    flag: Anomaly;
    revision: string;
    disabled: boolean;
    onDecision: (decision: Decision) => void;
}) {
  const uiText = useUiText();

    function decide(status: "RESOLVED" | "DISMISSED") {
        onDecision({
            title:
                status === "RESOLVED"
                    ? "Resolve anomaly"
                    : "Dismiss anomaly",
            description:
                "Record your review decision and supporting reason.",
            endpoint:
                `/anomalies/${encodeURIComponent(flag.id)}/resolve`,
            body: { revision, status },
            noteRequired: true,
        });
    }

    return (
        <article className="df-intel-card">
            <div className="df-intel-card-heading">
                <div>
                    <small className="df-intel-muted">
                        {flag.code}
                    </small>
                    <h4>
                        {anomalyNames[flag.code] ?? flag.code}
                    </h4>
                </div>

                <div className="df-intel-pills">
                    <Pill value={flag.severity} />
                    <Pill value={flag.status} />
                </div>
            </div>

            <p
                dir="auto"
                className="df-intel-explanation"
            >
                {flag.explanation}
            </p>

            <JsonDetails value={flag.evidence} />
            <ReviewerNote note={flag.resolution_note} />

            {flag.status === "OPEN" && (
                <div className="df-intel-actions">
                    <button
                        type="button"
                        className="df-intel-btn df-intel-btn--primary"
                        disabled={disabled}
                        onClick={() => decide("RESOLVED")}
                    >
                        Resolve
                    </button>

                    <button
                        type="button"
                        className="df-intel-btn"
                        disabled={disabled}
                        onClick={() => decide("DISMISSED")}
                    >{uiText("Dismiss")}</button>
                </div>
            )}
        </article>
    );
}

function DuplicateCard({
    id,
    invoice,
    flag,
    disabled,
    onDecision,
}: {
    id: string;
    invoice: Invoice | null;
    flag: Duplicate;
    disabled: boolean;
    onDecision: (decision: Decision) => void;
}) {
  const uiText = useUiText();

    const [compare, setCompare] = useState(false);

    function decide(resolution: "CONFIRMED" | "DISMISSED") {
        onDecision({
            title:
                resolution === "CONFIRMED"
                    ? "Confirm duplicate"
                    : "Not a duplicate",
            description:
                "Verify both documents and record a supporting reason.",
            endpoint:
                `/duplicate-flags/${encodeURIComponent(flag.id)}/resolve`,
            body: { resolution },
            noteRequired: true,
        });
    }

    return (
        <article className="df-intel-card">
            <div className="df-intel-card-heading">
                <div>
                    <h4 dir="auto">{flag.matched_file_name}</h4>
                    <p className="df-intel-muted">
                        {basisNames[flag.basis] ?? flag.basis}
                    </p>
                </div>

                <Pill value={flag.resolution} />
            </div>

            <ScoreBar
                label="Duplicate similarity"
                value={flag.similarity_score}
            />

            <p className="df-intel-muted">
                Candidate status: {flag.matched_document_status}
            </p>

            <JsonDetails
                label="Match explanation"
                value={flag.explanation}
            />

            <button
                type="button"
                className="df-intel-btn"
                aria-expanded={compare}
                onClick={() => setCompare(v => !v)}
            >
                {compare ? "Hide comparison" : uiText("Compare documents")}
            </button>

            {compare && (
                <DuplicateComparison
                    id={id}
                    invoice={invoice}
                    flag={flag}
                />
            )}

            <ReviewerNote note={flag.resolution_note} />

            {flag.resolution === "UNRESOLVED" && (
                <div className="df-intel-actions">
                    <button
                        type="button"
                        className="df-intel-btn df-intel-btn--danger"
                        disabled={disabled}
                        onClick={() => decide("CONFIRMED")}
                    >{uiText("Confirm duplicate")}</button>

                    <button
                        type="button"
                        className="df-intel-btn"
                        disabled={disabled}
                        onClick={() => decide("DISMISSED")}
                    >
                        Not a duplicate
                    </button>
                </div>
            )}
        </article>
    );
}

function LineAlignment({
    links,
}: {
    links: LineLink[];
}) {
    if (!links.length) {
        return (
            <p className="df-intel-muted">
                No line alignment proposals available.
            </p>
        );
    }

    return (
        <details className="df-intel-details">
            <summary>Proposed line alignment</summary>

            <p className="df-intel-muted">
                These are AI proposals, not financial postings.
            </p>

            <div className="df-intel-table-scroll">
                <table className="df-intel-table">
                    <thead>
                        <tr>
                            <th scope="col">Invoice line</th>
                            <th scope="col">PO lines</th>
                            <th scope="col">Unallocated</th>
                        </tr>
                    </thead>

                    <tbody>
                        {links.map(line => (
                            <tr
                                key={line.invoice_line}
                                className={
                                    Number(line.unallocated_quantity) > 0
                                        ? "df-intel-warning-row"
                                        : ""
                                }
                            >
                                <td>{line.invoice_line + 1}</td>
                                <td>
                                    {line.allocations.map((a, index) => (
                                        <div key={index}>
                                            Line {a.po_line + 1}
                                            {" · Qty "}{a.quantity}
                                            {" · "}
                                            {percentage(a.similarity) ?? "—"}%
                                        </div>
                                    ))}
                                    {!line.allocations.length && "—"}
                                </td>
                                <td>{line.unallocated_quantity}</td>
                            </tr>
                        ))}
                    </tbody>
                </table>
            </div>
        </details>
    );
}

function SuggestionCard({
    suggestion,
    revision,
    disabled,
    onDecision,
}: {
    suggestion: Suggestion;
    revision: string;
    disabled: boolean;
    onDecision: (decision: Decision) => void;
}) {
  const uiText = useUiText();

    const detail = suggestion.breakdown ?? {};
    const conflicts = detail.conflicts ?? [];

    function decide(action: "accept" | "dismiss") {
        onDecision({
            title:
                action === "accept"
                    ? "Accept purchase order suggestion"
                    : "Dismiss purchase order suggestion",
            description:
                action === "accept"
                    ? "Save a comparison only. No financial posting will be created."
                    : "Remove this candidate from active suggestions.",
            endpoint:
                `/po-suggestions/${encodeURIComponent(suggestion.id)}/${action}`,
            body: { revision },
            noteRequired: false,
        });
    }

    return (
        <article className="df-intel-card">
            <div className="df-intel-card-heading">
                <div>
                    <small className="df-intel-muted">
                        Rank #{suggestion.rank}
                    </small>

                    <h4 dir="auto">
                        {detail.po_number ?? "Purchase order"}
                    </h4>

                    <p dir="auto" className="df-intel-muted">
                        {detail.po_supplier ?? "Unknown supplier"}
                    </p>
                </div>

                <div className="df-intel-match-score">
                    {percentage(suggestion.score) === null
                        ? "—"
                        : `${percentage(suggestion.score)}%`}
                </div>
            </div>

            <p>
                PO total:{" "}
                <strong>
                    {money(detail.po_total, detail.po_currency)}
                </strong>
            </p>

            <ScoreBar
                label="Calibrated matching confidence"
                value={suggestion.score}
            />

            {Object.entries(detail.breakdown ?? {}).map(
                ([key, value]) => (
                    <ScoreBar
                        key={key}
                        label={
                            componentNames[key] ??
                            key.replaceAll("_", " ")
                        }
                        value={value}
                    />
                ),
            )}

            {suggestion.stale && (
                <p className="df-intel-warning">
                    Outdated suggestion. Run analysis again.
                </p>
            )}

            {conflicts.length > 0 && (
                <div className="df-intel-warning">
                    <strong>Conflicting evidence</strong>
                    <ul>
                        {conflicts.map((conflict, index) => (
                            <li key={index}>
                                {conflict.replaceAll("_", " ")}
                            </li>
                        ))}
                    </ul>
                </div>
            )}

            {suggestion.comparison_exists && (
                <p className="df-intel-note">
                    A comparison already exists for this pair.
                </p>
            )}

            <LineAlignment
                links={detail.proposed_line_links ?? []}
            />

            <JsonDetails
                label="Matching evidence and model details"
                value={{
                    reasons: detail.reasons ?? [],
                    anchors: detail.anchors ?? [],
                    evidence: detail.evidence ?? [],
                    model: detail.matching_model_version,
                    ambiguity_margin: detail.ambiguity_margin,
                }}
            />

            <div className="df-intel-actions">
                <button
                    type="button"
                    className="df-intel-btn df-intel-btn--primary"
                    disabled={
                        disabled ||
                        suggestion.stale ||
                        conflicts.length > 0
                    }
                    onClick={() => decide("accept")}
                >
                    Accept suggestion
                </button>

                <button
                    type="button"
                    className="df-intel-btn"
                    disabled={disabled}
                    onClick={() => decide("dismiss")}
                >{uiText("Dismiss")}</button>

                <Link
                    className="df-intel-btn"
                    to={`/documents/${encodeURIComponent(
                        suggestion.po_document_id,
                    )}`}
                >
                    View PO
                </Link>
            </div>
        </article>
    );
}

function IntelligenceWorkspace({
    id,
}: {
    id: string;
}) {
  const uiText = useUiText();

    const load = useCallback(
        (signal: AbortSignal) =>
            apiRequest<IntelligenceResult>(
                `/documents/${encodeURIComponent(id)}/intelligence`,
                {
                    requiresAuth: true,
                    signal,
                    cache: "no-store",
                },
            ),
        [id],
    );

    const resource = useWorkspaceResource(load);

    const [busy, setBusy] = useState(false);
    const [notice, setNotice] = useState("");
    const [error, setError] = useState("");
    const [note, setNote] = useState("");

    const [decision, setDecision] =
        useState<Decision | null>(null);

    const [tab, setTab] =
        useState<"risk" | "duplicates" | "matching">("risk");

    const data = resource.data;

    const disabled =
        busy ||
        resource.loading ||
        !!resource.error ||
        !data ||
        data.archived ||
        !["PENDING_REVIEW", "REVIEWED"].includes(data.status);

    function openDecision(value: Decision) {
        setDecision(value);
        setNote("");
        setError("");
        setNotice("");
    }

    async function mutate(
        endpoint: string,
        body: Record<string, unknown>,
    ) {
        if (disabled) return;

        setBusy(true);
        setError("");
        setNotice("");

        try {
            await apiRequest(endpoint, {
                method: "POST",
                requiresAuth: true,
                timeoutMs: 120000,
                body,
            });

            setDecision(null);
            setNote("");

            setNotice(
                "Operation saved. Refresh the main document workspace before further edits or approval.",
            );
        } catch (e) {
            if (isApiClientError(e) && e.status === 409) {
                setError(
                    "Document or suggestion changed. Review the refreshed data.",
                );

                setDecision(null);
            } else {
                setError(errorMessage(e));
            }
        } finally {
            setBusy(false);
            resource.refresh();
        }
    }

    function runAnalysis() {
        if (!data || disabled) return;

        if (!window.confirm(
            "Run analysis on the saved document? Save any pending edits first.",
        )) return;

        void mutate(
            `/documents/${encodeURIComponent(id)}/intelligence/refresh`,
            { revision: data.revision },
        );
    }

    return (
        <section
            className="df-intel-panel"
            aria-label="AI Intelligence"
        >
            <header className="df-intel-header">
                <div className="df-intel-brand">
                    <span
                        className="df-intel-brand-icon"
                        aria-hidden="true"
                    >
                        ✦
                    </span>
                    <div>
                        <h3>AI Intelligence</h3>
                        <p>Risk, duplicates and PO insights</p>
                    </div>
                </div>

                <button
                    type="button"
                    className="df-intel-btn df-intel-btn--primary"
                    disabled={disabled}
                    onClick={runAnalysis}
                >
                    {busy ? "Working…" : "Run analysis"}
                </button>
            </header>

            <p className="df-intel-muted">
                Analysis uses saved document data.
                Risk signals are not proof of fraud.
            </p>

            {resource.loading && (
                <p role="status">Loading intelligence…</p>
            )}

            {resource.error && (
                <p role="alert" className="df-intel-warning">
                    {resource.error}
                    <button
                        type="button"
                        className="df-intel-link-button"
                        onClick={resource.refresh}
                    >{uiText("Retry")}</button>
                </p>
            )}

            {error && (
                <p role="alert" className="df-intel-error">
                    {error}
                </p>
            )}

            {notice && (
                <p role="status" className="df-intel-note">
                    {notice}
                </p>
            )}

            {data && (
                <>
                    <div className="df-intel-kpis">
                        <div className="df-intel-kpi">
                            <span>Stored risk score</span>
                            <strong>
                                {data.risk_score ?? "—"}
                                <small> / 100</small>
                            </strong>
                            <ScoreBar
                                label="Risk points"
                                value={
                                    data.risk_score == null
                                        ? null
                                        : data.risk_score / 100
                                }
                            />
                            {data.risk_level && (
                                <Pill value={data.risk_level} />
                            )}
                        </div>

                        <div className="df-intel-kpi">
                            <span>Open anomalies</span>
                            <strong>
                                {data.anomalies.filter(
                                    a => a.status === "OPEN",
                                ).length}
                            </strong>
                        </div>

                        <div className="df-intel-kpi">
                            <span>Unresolved duplicates</span>
                            <strong>
                                {data.duplicates.filter(
                                    d => d.resolution === "UNRESOLVED",
                                ).length}
                            </strong>
                        </div>
                    </div>

                    {["HIGH", "CRITICAL"].includes(
                        data.risk_level ?? "",
                    ) && (
                        <div className="df-intel-warning">
                            <strong>High-risk document</strong>
                            <p>
                                Escalate to an authorized reviewer.
                                This panel alone does not enforce
                                the approval policy.
                            </p>
                        </div>
                    )}

                    <nav
                        className="df-intel-tabs"
                        aria-label="Intelligence sections"
                    >
                        {([
                            ["risk", "Risk signals"],
                            ["duplicates", "Duplicates"],
                            ["matching", "PO matching"],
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

                    <div className="df-intel-content">
                        {tab === "risk" && (
                            <>
                                {!data.anomalies.length && (
                                    <p className="df-intel-empty">
                                        No stored anomaly signals.
                                    </p>
                                )}

                                {data.anomalies.map(flag => (
                                    <AnomalyCard
                                        key={flag.id}
                                        flag={flag}
                                        revision={data.revision}
                                        disabled={disabled}
                                        onDecision={openDecision}
                                    />
                                ))}
                            </>
                        )}

                        {tab === "duplicates" && (
                            <>
                                {!data.duplicates.length && (
                                    <p className="df-intel-empty">
                                        No stored duplicate candidates.
                                    </p>
                                )}

                                {data.duplicates.map(flag => (
                                    <DuplicateCard
                                        key={flag.id}
                                        id={id}
                                        invoice={data.invoice}
                                        flag={flag}
                                        disabled={disabled}
                                        onDecision={openDecision}
                                    />
                                ))}
                            </>
                        )}

                        {tab === "matching" && (
                            <>
                                {!data.suggestions.length && (
                                    <p className="df-intel-empty">
                                        No active PO suggestions.
                                    </p>
                                )}

                                {data.suggestions.map(suggestion => (
                                    <SuggestionCard
                                        key={suggestion.id}
                                        suggestion={suggestion}
                                        revision={data.revision}
                                        disabled={disabled}
                                        onDecision={openDecision}
                                    />
                                ))}

                                <p className="df-intel-muted">
                                    Manual matching remains available
                                    in the review workspace.
                                </p>
                            </>
                        )}
                    </div>
                </>
            )}

            {decision && (
                <form
                    className="df-intel-decision"
                    aria-label={decision.title}
                    onSubmit={event => {
                        event.preventDefault();

                        if (
                            decision.noteRequired &&
                            !note.trim()
                        ) return;

                        void mutate(decision.endpoint, {
                            ...decision.body,
                            ...(decision.noteRequired
                                ? { note: note.trim() }
                                : {}),
                        });
                    }}
                >
                    <h4>{decision.title}</h4>
                    <p>{decision.description}</p>

                    {decision.noteRequired && (
                        <label>
                            Resolution note
                            <textarea
                                dir="auto"
                                required
                                rows={3}
                                maxLength={500}
                                value={note}
                                onChange={e =>
                                    setNote(e.target.value)
                                }
                            />
                        </label>
                    )}

                    <div className="df-intel-actions">
                        <button
                            type="submit"
                            className="df-intel-btn df-intel-btn--primary"
                            disabled={
                                disabled ||
                                (decision.noteRequired && !note.trim())
                            }
                        >
                            Confirm decision
                        </button>

                        <button
                            type="button"
                            className="df-intel-btn"
                            disabled={busy}
                            onClick={() => setDecision(null)}
                        >{uiText("Cancel")}</button>
                    </div>
                </form>
            )}
        </section>
    );
}

export default function IntelligencePanel({
    id,
}: {
    id: string;
}) {
    const { user } = useAuth();

    if (
        !user ||
        !["OWNER", "ADMIN", "MANAGER"].includes(user.role)
    ) {
        return (
            <p className="df-intel-muted" role="status">
                Company-wide intelligence review requires
                Manager, Admin or Owner permission.
            </p>
        );
    }

    return (
        <IntelligenceWorkspace
            key={`${user.company_id}:${user.id}:${id}`}
            id={id}
        />
    );
}