import { useUiText } from "../../context/LanguageContext";
import { useCallback, useState } from "react";
import type { FormEvent } from "react";
import { Link } from "react-router-dom";

import { useAuth } from "../../context/AuthContext";
import { apiRequest } from "../../services/api";
import { errorMessage } from "../../services/workspaceService";
import { useWorkspaceResource } from "./WorkspaceUI";

import "../../styles/orderLedger.css";

type Step = {
    step_number: number;
    decision: string;
    decided_role: string;
    actor_name: string;
    comment: string | null;
    decided_at: string;
};

type Approval = {
    document_id: string;
    status: string;
    revision: string;
    document_revision: number;
    required_steps: number;
    completed_steps: number;
    next_step_roles: string[];
    can_approve: boolean;
    reason: string | null;
    analysis_status: string;
    risk_level: string | null;
    rejection_reason: string | null;
    counterparty_id: string | null;
    document_type: string;
    steps: Step[];
};

type POLine = {
    line_no: number;
    description: string;
    quantity: string;
    unit_price: string;
    line_total: string;
};

type Canonical = {
    purchase_order_id: string;
    currency: string;
    total_amount: string;
    lines: POLine[];
    version: {
        id: string;
        version_no: number;
        status: string;
    } | null;
    can_create: boolean;
};

type VerifiedLine = {
    line_no: number;
    uom: string;
    discount_amount: string;
    tax_amount: string;
};

const reasons: Record<string, string> = {
    DOCUMENT_ARCHIVED: "This document is archived.",
    DOCUMENT_NOT_REVIEWED: "Complete human review before approval.",
    ANALYSIS_REQUIRED: "Run successful AI analysis before approval.",
    APPROVAL_HISTORY_STALE: "Approval policy changed. Reopen and review the document.",
    SOD_UPLOADER: "You uploaded this document. Another approver is required.",
    SOD_REVIEWER: "You reviewed this document. Another approver is required.",
    LIMIT_EXCEEDED: "This amount exceeds your approval limit.",
    SECOND_APPROVER_MUST_DIFFER: "The next approver must be a different person.",
    ADMIN_REQUIRED_HIGH_RISK: "High-risk documents require Admin or Owner approval.",
    ADMIN_REQUIRED_FINAL_STEP: "Final approval requires an Admin or Owner.",
    ADMIN_REQUIRED_FOREIGN_CURRENCY: "Foreign-currency documents require Admin or Owner approval.",
    PRECONDITIONS_FAILED: "Complete the required financial fields.",
    APPROVAL_COMPLETE: "All approval steps are complete.",
    PERMISSION_DENIED: "Your role cannot approve this document.",
};

const endpoint = (id: string) =>
    `/documents/${encodeURIComponent(id)}`;

function CanonicalPOForm({
    approval,
    disabled,
    onChanged,
}: {
    approval: Approval;
    disabled: boolean;
    onChanged: () => void;
}) {
    const load = useCallback(
        (signal: AbortSignal) =>
            apiRequest<Canonical>(
                `${endpoint(approval.document_id)}/canonical-po`,
                { requiresAuth: true, signal },
            ),
        [approval.document_id],
    );

    const resource = useWorkspaceResource(load);

    const [values, setValues] = useState<Record<number, VerifiedLine>>({});
    const [note, setNote] = useState("");
    const [verified, setVerified] = useState(false);
    const [busy, setBusy] = useState(false);
    const [error, setError] = useState("");

    const data = resource.data;

    function lineValue(number: number): VerifiedLine {
        return values[number] ?? {
            line_no: number,
            uom: "",
            discount_amount: "",
            tax_amount: "",
        };
    }

    function update(
        number: number,
        key: "uom" | "discount_amount" | "tax_amount",
        value: string,
    ) {
        setValues(previous => ({
            ...previous,
            [number]: {
                ...lineValue(number),
                [key]: value,
            },
        }));

        setVerified(false);
    }

    const invalid = !data || data.lines.some(line => {
        const value = lineValue(line.line_no);

        return !value.uom.trim()
            || !/^\d+(\.\d{1,2})?$/.test(value.tax_amount)
            || !/^\d+(\.\d{1,2})?$/.test(value.discount_amount);
    });

    async function submit(event: FormEvent) {
        event.preventDefault();

        if (
            busy || disabled || invalid
            || !data || !verified
            || note.trim().length < 10
        ) return;

        setBusy(true);
        setError("");

        try {
            await apiRequest(
                `${endpoint(approval.document_id)}/canonical-po`,
                {
                    method: "POST",
                    requiresAuth: true,
                    body: {
                        revision: approval.revision,
                        lines: data.lines.map(line =>
                            lineValue(line.line_no)
                        ),
                        verified: true,
                        note: note.trim(),
                    },
                },
            );

            resource.refresh();
            onChanged();

        } catch (reason) {
            setError(errorMessage(reason));

        } finally {
            setBusy(false);
        }
    }

    return (
        <section className="df-ledger-card">
            <h3>Canonical purchase order</h3>

            {resource.loading && <p role="status">Loading PO data…</p>}

            {resource.error && (
                <p role="alert" className="df-ledger-error">
                    {resource.error}
                </p>
            )}

            {data?.version ? (
                <>
                    <p>
                        Version {data.version.version_no}
                        {" — "}{data.version.status}
                    </p>
                    <Link
                        className="df-ledger-btn"
                        to={`/operations/business?tab=orders&order=${data.purchase_order_id}`}
                    >
                        Open order tracking
                    </Link>
                </>
            ) : data?.can_create ? (
                <form className="df-ledger-form" onSubmit={submit}>
                    <p className="df-ledger-muted">
                        Verify every unit, tax amount and discount
                        against the original purchase order.
                        Enter zero explicitly when no tax or discount applies.
                    </p>

                    <fieldset disabled={busy || disabled}>
                        {data.lines.map(line => {
                            const item = lineValue(line.line_no);

                            return (
                                <div className="df-ledger-card" key={line.line_no}>
                                    <strong dir="auto">
                                        Line {line.line_no}: {line.description}
                                    </strong>

                                    <p>
                                        Quantity: {line.quantity}
                                        {" · Gross: "}{line.line_total} {data.currency}
                                    </p>

                                    <label>
                                        Unit of measure
                                        <input
                                            required
                                            maxLength={32}
                                            value={item.uom}
                                            placeholder="e.g. EA, KG, M"
                                            onChange={e => update(
                                                line.line_no, "uom", e.target.value
                                            )}
                                        />
                                    </label>

                                    <label>
                                        Verified discount
                                        <input
                                            required
                                            inputMode="decimal"
                                            value={item.discount_amount}
                                            onChange={e => update(
                                                line.line_no, "discount_amount",
                                                e.target.value
                                            )}
                                        />
                                    </label>

                                    <label>
                                        Verified tax
                                        <input
                                            required
                                            inputMode="decimal"
                                            value={item.tax_amount}
                                            onChange={e => update(
                                                line.line_no, "tax_amount",
                                                e.target.value
                                            )}
                                        />
                                    </label>
                                </div>
                            );
                        })}

                        <label>
                            Verification note
                            <textarea
                                required
                                minLength={10}
                                maxLength={500}
                                value={note}
                                onChange={e => setNote(e.target.value)}
                            />
                        </label>

                        <label className="df-ledger-check">
                            <input
                                type="checkbox"
                                checked={verified}
                                onChange={e => setVerified(e.target.checked)}
                            />
                            I verified the source financial values and units.
                        </label>

                        <button
                            type="submit"
                            className="df-ledger-btn df-ledger-btn--primary"
                            disabled={
                                busy || invalid || !verified
                                || note.trim().length < 10
                            }
                        >
                            {busy ? "Creating…" : "Create effective PO version"}
                        </button>
                    </fieldset>
                </form>
            ) : (
                <p className="df-ledger-muted">
                    An approved PO with verified identity is required.
                </p>
            )}

            {error && (
                <p role="alert" className="df-ledger-error">{error}</p>
            )}
        </section>
    );
}

export default function ApprovalWorkflowPanel({
    id,
    disabled,
    onChanged,
}: {
    id: string;
    disabled: boolean;
    onChanged: () => void;
}) {
  const uiText = useUiText();

    const { user } = useAuth();

    const privileged = !!user && [
        "OWNER", "ADMIN", "MANAGER",
    ].includes(user.role);

    const load = useCallback(
        (signal: AbortSignal) =>
            apiRequest<Approval>(
                `${endpoint(id)}/approval`,
                { requiresAuth: true, signal, cache: "no-store" },
            ),
        [id],
    );

    const resource = useWorkspaceResource(load);
    const data = resource.data;

    const [note, setNote] = useState("");
    const [taxId, setTaxId] = useState("");
    const [verified, setVerified] = useState(false);
    const [busy, setBusy] = useState(false);
    const [error, setError] = useState("");

    async function mutate(
        path: string,
        body: Record<string, unknown>,
    ) {
        if (!data || busy || disabled) return;

        setBusy(true);
        setError("");

        try {
            await apiRequest(`${endpoint(id)}/${path}`, {
                method: "POST",
                requiresAuth: true,
                body: { revision: data.revision, ...body },
            });

            setNote("");
            setVerified(false);

            resource.refresh();
            onChanged();

        } catch (reason) {
            setError(errorMessage(reason));
            resource.refresh();

        } finally {
            setBusy(false);
        }
    }

    return (
        <div className="df-ledger">
            <section className="df-ledger-card">
                <div className="df-ledger-header">
                    <div>
                        <span className="df-ledger-eyebrow">
                            HUMAN AUTHORIZATION
                        </span>
                        <h3>Approval workflow</h3>
                    </div>
                    <button
                        type="button"
                        className="df-ledger-btn"
                        onClick={resource.refresh}
                    >{uiText("Refresh")}</button>
                </div>

                {resource.loading && (
                    <p role="status">Loading approval policy…</p>
                )}

                {resource.error && (
                    <p role="alert" className="df-ledger-error">
                        {resource.error}
                    </p>
                )}

                {data && (
                    <>
                        <div className="df-ledger-kpis">
                            <div>
                                <span>Approval steps</span>
                                <strong>
                                    {data.completed_steps} / {data.required_steps}
                                </strong>
                            </div>
                            <div>
                                <span>{uiText("Risk")}</span>
                                <strong>{data.risk_level ?? "Not assessed"}</strong>
                            </div>
                            <div>
                                <span>AI analysis</span>
                                <strong>{data.analysis_status}</strong>
                            </div>
                        </div>

                        <p>Status: {data.status}</p>

                        {data.status === "REVIEWED" && (
                            <p>
                                Next eligible roles: {data.next_step_roles.join(", ")}
                            </p>
                        )}

                        {data.status !== "APPROVED" && data.reason && (
                            <p className="df-ledger-warning">
                                {reasons[data.reason] ?? data.reason}
                            </p>
                        )}

                        {data.rejection_reason && (
                            <p className="df-ledger-error" dir="auto">
                                Rejection reason: {data.rejection_reason}
                            </p>
                        )}

                        {data.steps.map(step => (
                            <div
                                className="df-ledger-info"
                                key={step.step_number}
                            >
                                <strong>
                                    Step {step.step_number}: {step.decision}
                                </strong>
                                <p dir="auto">
                                    {step.actor_name} · {step.decided_role}
                                </p>
                                <small>
                                    {new Date(step.decided_at).toLocaleString()}
                                </small>
                                {step.comment && <p dir="auto">{step.comment}</p>}
                            </div>
                        ))}

                        {privileged && data.status === "REVIEWED" && (
                            <>
                                <label>
                                    Approval comment or rejection reason
                                    <textarea
                                        rows={3}
                                        maxLength={500}
                                        value={note}
                                        dir="auto"
                                        onChange={e => setNote(e.target.value)}
                                    />
                                </label>

                                <div className="df-ledger-actions">
                                    <button
                                        type="button"
                                        className="df-ledger-btn df-ledger-btn--primary"
                                        disabled={
                                            disabled || busy || !data.can_approve
                                        }
                                        onClick={() => {
                                            if (window.confirm("Confirm this approval step?")) {
                                                void mutate("approval/confirm", {
                                                    expected_steps: data.completed_steps,
                                                    comment: note.trim() || null,
                                                });
                                            }
                                        }}
                                    >
                                        Approve step
                                    </button>

                                    <button
                                        type="button"
                                        className="df-ledger-btn"
                                        disabled={
                                            disabled || busy || note.trim().length < 10
                                        }
                                        onClick={() => {
                                            if (window.confirm("Reject this document?")) {
                                                void mutate("reject", {
                                                    reason: note.trim(),
                                                });
                                            }
                                        }}
                                    >
                                        Reject
                                    </button>
                                </div>
                            </>
                        )}

                        {(data.status === "REJECTED"
                            || data.status === "REVIEWED") && (
                            <button
                                type="button"
                                className="df-ledger-btn"
                                disabled={disabled || busy}
                                onClick={() => {
                                    if (window.confirm("Reopen for review? Previous approvals will no longer apply.")) {
                                        void mutate("reopen", {});
                                    }
                                }}
                            >
                                Reopen for review
                            </button>
                        )}

                        {data.status === "APPROVED" && (
                            <p className="df-ledger-info">
                                All required approvals have completed.
                            </p>
                        )}

                        {privileged
                            && !data.counterparty_id
                            && ["PENDING_REVIEW", "REVIEWED"].includes(data.status)
                            && (
                                <form
                                    className="df-ledger-form"
                                    onSubmit={e => {
                                        e.preventDefault();
                                        void mutate("identity", {
                                            tax_id: taxId.trim(),
                                            note: note.trim(),
                                            verified: true,
                                        });
                                    }}
                                >
                                    <fieldset disabled={busy || disabled}>
                                        <h3>Verify supplier identity</h3>

                                        <label>
                                            Supplier tax ID
                                            <input
                                                required
                                                minLength={3}
                                                maxLength={50}
                                                value={taxId}
                                                onChange={e => {
                                                    setTaxId(e.target.value);
                                                    setVerified(false);
                                                }}
                                            />
                                        </label>

                                        <label>
                                            Verification note
                                            <textarea
                                                required
                                                minLength={10}
                                                maxLength={500}
                                                value={note}
                                                onChange={e => setNote(e.target.value)}
                                            />
                                        </label>

                                        <label className="df-ledger-check">
                                            <input
                                                type="checkbox"
                                                checked={verified}
                                                onChange={e => setVerified(e.target.checked)}
                                            />
                                            I verified this tax identity from the source.
                                        </label>

                                        <button
                                            type="submit"
                                            className="df-ledger-btn df-ledger-btn--primary"
                                            disabled={
                                                !verified || taxId.trim().length < 3
                                                || note.trim().length < 10
                                            }
                                        >
                                            Save verified identity
                                        </button>
                                    </fieldset>
                                </form>
                            )}
                    </>
                )}

                {error && (
                    <p role="alert" className="df-ledger-error">{error}</p>
                )}
            </section>

            {data && privileged
                && data.document_type === "PO"
                && data.status === "APPROVED" && (
                    <CanonicalPOForm
                        approval={data}
                        disabled={disabled}
                        onChanged={onChanged}
                    />
                )}
        </div>
    );
}

export function ApprovalQueuePanel() {
  const uiText = useUiText();

    const [page, setPage] = useState(1);

    const load = useCallback(
        (signal: AbortSignal) =>
            apiRequest<{
                items: (Approval & { file_name: string })[];
                has_more_candidates: boolean;
            }>("/approvals/queue", {
                requiresAuth: true,
                signal,
                query: { page, size: 20 },
            }),
        [page],
    );

    const resource = useWorkspaceResource(load);

    return (
        <div className="df-ledger">
            <section className="df-ledger-card">
                <h2>My approval queue</h2>

                {resource.loading && <p role="status">Loading…</p>}

                {resource.error && (
                    <p role="alert" className="df-ledger-error">
                        {resource.error}
                    </p>
                )}

                {resource.data?.items.length === 0 && (
                    <p>No eligible documents on this page.</p>
                )}

                {resource.data?.items.map(item => (
                    <div key={item.document_id} className="df-ledger-info">
                        <strong dir="auto">{item.file_name}</strong>
                        <p>{uiText("Approval ")}{item.completed_steps + 1}
                            {uiText(" of ")}{item.required_steps}
                        </p>

                        <Link
                            className="df-ledger-link"
                            to={`/documents/${item.document_id}/review`}
                        >
                            Review document
                        </Link>
                    </div>
                ))}

                <div className="df-ledger-pagination">
                    <button
                        type="button"
                        className="df-ledger-btn"
                        disabled={page <= 1}
                        onClick={() => setPage(p => p - 1)}
                    >{uiText("Previous")}</button>

                    <span>{uiText("Page ")}{page}</span>

                    <button
                        type="button"
                        className="df-ledger-btn"
                        disabled={!resource.data?.has_more_candidates}
                        onClick={() => setPage(p => p + 1)}
                    >{uiText("Next")}</button>
                </div>
            </section>
        </div>
    );
}