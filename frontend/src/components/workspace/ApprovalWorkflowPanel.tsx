import { useCallback, useState } from "react";
import type { FormEvent } from "react";
import { Link } from "react-router-dom";
import { useUiText } from "../../context/LanguageContext";
import { useAuth } from "../../context/AuthContext";
import { apiRequest } from "../../services/api";
import { errorMessage } from "../../services/workspaceService";
import { useWorkspaceResource } from "./WorkspaceUI";
import {
  LifecycleBadge,
  RiskBadge,
  TonedIcon,
  V22Icon,
  V22MeterBar,
} from "../ui";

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
  APPROVAL_HISTORY_STALE:
    "Approval policy changed. Reopen and review the document.",
  SOD_UPLOADER: "You uploaded this document. Another approver is required.",
  SOD_REVIEWER: "You reviewed this document. Another approver is required.",
  LIMIT_EXCEEDED: "This amount exceeds your approval limit.",
  SECOND_APPROVER_MUST_DIFFER: "The next approver must be a different person.",
  ADMIN_REQUIRED_HIGH_RISK:
    "High-risk documents require Admin or Owner approval.",
  ADMIN_REQUIRED_FINAL_STEP: "Final approval requires an Admin or Owner.",
  ADMIN_REQUIRED_FOREIGN_CURRENCY:
    "Foreign-currency documents require Admin or Owner approval.",
  PRECONDITIONS_FAILED: "Complete the required financial fields.",
  APPROVAL_COMPLETE: "All approval steps are complete.",
  PERMISSION_DENIED: "Your role cannot approve this document.",
};

const endpoint = (id: string) => `/documents/${encodeURIComponent(id)}`;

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
      apiRequest<Canonical>(`${endpoint(approval.document_id)}/canonical-po`, {
        requiresAuth: true,
        signal,
      }),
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
    return (
      values[number] ?? {
        line_no: number,
        uom: "",
        discount_amount: "",
        tax_amount: "",
      }
    );
  }

  function update(
    number: number,
    key: "uom" | "discount_amount" | "tax_amount",
    value: string,
  ) {
    setValues((previous) => ({
      ...previous,
      [number]: {
        ...lineValue(number),
        [key]: value,
      },
    }));
    setVerified(false);
  }

  const invalid =
    !data ||
    data.lines.some((line) => {
      const value = lineValue(line.line_no);
      return (
        !value.uom.trim() ||
        !/^\d+(\.\d{1,2})?$/.test(value.tax_amount) ||
        !/^\d+(\.\d{1,2})?$/.test(value.discount_amount)
      );
    });

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (busy || disabled || invalid || !data || !verified) return;

    setBusy(true);
    setError("");

    try {
      await apiRequest(`${endpoint(approval.document_id)}/canonical-po`, {
        method: "POST",
        requiresAuth: true,
        body: {
          revision: approval.revision,
          lines: data.lines.map((line) => lineValue(line.line_no)),
          verified: true,
          note: note.trim(),
        },
      });

      resource.refresh();
      onChanged();
    } catch (reason) {
      setError(errorMessage(reason));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="card-crisp p-5 space-y-4">
      <div className="flex items-center justify-between gap-2">
        <h3 className="text-[15px] font-bold text-[#101828]">
          Canonical purchase order
        </h3>
        <TonedIcon name="po-matching" tone="purple" />
      </div>

      {resource.loading && (
        <p role="status" className="text-[13px] text-[#667085]">
          Loading PO data…
        </p>
      )}

      {resource.error && (
        <p
          role="alert"
          className="rounded-xl border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-[13px] text-rose-800"
        >
          {resource.error}
        </p>
      )}

      {data?.version ? (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl bg-[#F8FAFC] border border-[#EAECF0] p-4">
          <p className="text-[13px] font-semibold text-[#101828]">
            Version {data.version.version_no} — {data.version.status}
          </p>
          <Link
            className="df-btn"
            to={`/operations/business?tab=orders&order=${data.purchase_order_id}`}
          >
            Open order tracking
          </Link>
        </div>
      ) : data?.can_create ? (
        <form className="df-ledger-form space-y-4" onSubmit={submit}>
          <p className="text-[12.5px] text-[#667085]">
            Verify every unit, tax amount and discount against the original
            purchase order. Enter zero explicitly when no tax or discount
            applies.
          </p>

          <fieldset disabled={busy || disabled} className="space-y-4">
            {data.lines.map((line) => {
              const item = lineValue(line.line_no);
              return (
                <div
                  className="rounded-xl border border-[#EAECF0] bg-[#F8FAFC] p-4 space-y-3"
                  key={line.line_no}
                >
                  <div>
                    <strong
                      dir="auto"
                      className="text-[13.5px] font-bold text-[#101828] block"
                    >
                      Line {line.line_no}: {line.description}
                    </strong>
                    <p className="text-[12px] text-[#667085] mt-0.5 tabular-nums">
                      Quantity: {line.quantity} · Gross: {line.line_total}{" "}
                      {data.currency}
                    </p>
                  </div>

                  <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                    <label className="block text-[12px] font-semibold text-[#344054]">
                      Unit of measure
                      <input
                        required
                        maxLength={32}
                        value={item.uom}
                        placeholder="e.g. EA, KG, M"
                        onChange={(e) =>
                          update(line.line_no, "uom", e.target.value)
                        }
                        className="mt-1 w-full h-9 rounded-lg border border-[#D0D5DD] bg-white px-3 text-[13px] text-[#101828]"
                      />
                    </label>

                    <label className="block text-[12px] font-semibold text-[#344054]">
                      Verified discount
                      <input
                        required
                        inputMode="decimal"
                        value={item.discount_amount}
                        onChange={(e) =>
                          update(
                            line.line_no,
                            "discount_amount",
                            e.target.value,
                          )
                        }
                        className="mt-1 w-full h-9 rounded-lg border border-[#D0D5DD] bg-white px-3 text-[13px] text-[#101828]"
                      />
                    </label>

                    <label className="block text-[12px] font-semibold text-[#344054]">
                      Verified tax
                      <input
                        required
                        inputMode="decimal"
                        value={item.tax_amount}
                        onChange={(e) =>
                          update(line.line_no, "tax_amount", e.target.value)
                        }
                        className="mt-1 w-full h-9 rounded-lg border border-[#D0D5DD] bg-white px-3 text-[13px] text-[#101828]"
                      />
                    </label>
                  </div>
                </div>
              );
            })}

            <label className="block text-[12.5px] font-semibold text-[#344054]">
              Verification note (optional)
              <textarea
                maxLength={500}
                value={note}
                onChange={(e) => setNote(e.target.value)}
                rows={2}
                className="mt-1 w-full rounded-xl border border-[#D0D5DD] bg-white p-3 text-[13px] text-[#101828]"
              />
            </label>

            <label className="flex items-center gap-2 text-[13px] font-medium text-[#344054] cursor-pointer">
              <input
                type="checkbox"
                checked={verified}
                onChange={(e) => setVerified(e.target.checked)}
                className="rounded border-[#D0D5DD] text-[#1D63ED]"
              />
              <span>I verified the source financial values and units.</span>
            </label>

            <button
              type="submit"
              className="df-btn df-btn--primary"
              disabled={busy || invalid || !verified}
            >
              {busy ? "Creating…" : "Create effective PO version"}
            </button>
          </fieldset>
        </form>
      ) : (
        <p className="text-[13px] text-[#667085]">
          An approved PO with verified identity is required.
        </p>
      )}

      {error && (
        <p
          role="alert"
          className="rounded-xl border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-[13px] text-rose-800"
        >
          {error}
        </p>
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

  const privileged =
    !!user && ["OWNER", "ADMIN", "MANAGER"].includes(user.role);

  const load = useCallback(
    (signal: AbortSignal) =>
      apiRequest<Approval>(`${endpoint(id)}/approval`, {
        requiresAuth: true,
        signal,
        cache: "no-store",
      }),
    [id],
  );

  const resource = useWorkspaceResource(load);
  const data = resource.data;

  const [note, setNote] = useState("");
  const [taxId, setTaxId] = useState("");
  const [verified, setVerified] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function mutate(path: string, body: Record<string, unknown>) {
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
    <div className="space-y-4">
      <section className="card-crisp p-5 space-y-4">
        <div className="flex items-start justify-between gap-3">
          <div>
            <span className="text-[10.5px] font-bold uppercase tracking-wider text-[#1D63ED]">
              HUMAN AUTHORIZATION
            </span>
            <h3 className="text-[15.5px] font-bold text-[#101828] mt-0.5">
              Approval workflow
            </h3>
          </div>
          <button
            type="button"
            className="df-btn !min-h-[34px] !px-3 !text-[12px]"
            onClick={resource.refresh}
          >
            <V22Icon name="refresh" size={14} />
            <span>{uiText("Refresh")}</span>
          </button>
        </div>

        {resource.loading && (
          <p role="status" className="text-[13px] text-[#667085]">
            Loading approval policy…
          </p>
        )}

        {resource.error && (
          <p
            role="alert"
            className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-[13px] text-rose-800"
          >
            {resource.error}
          </p>
        )}

        {data && (
          <>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
              <div className="rounded-xl bg-[#F8FAFC] border border-[#EAECF0] p-3.5 space-y-2">
                <span className="text-[11.5px] font-semibold text-[#667085] block">
                  Approval steps
                </span>
                <strong className="block text-[18px] font-extrabold text-[#101828] tabular-nums">
                  {data.completed_steps} / {data.required_steps}
                </strong>
                <V22MeterBar
                  value={data.completed_steps}
                  max={Math.max(1, data.required_steps)}
                  tone={
                    data.completed_steps >= data.required_steps &&
                    data.required_steps > 0
                      ? "green"
                      : "blue"
                  }
                />
              </div>

              <div className="rounded-xl bg-[#F8FAFC] border border-[#EAECF0] p-3.5 flex flex-col justify-between gap-2">
                <span className="text-[11.5px] font-semibold text-[#667085] block">
                  {uiText("Risk")}
                </span>
                <div>
                  <RiskBadge level={data.risk_level} />
                </div>
              </div>

              <div className="rounded-xl bg-[#F8FAFC] border border-[#EAECF0] p-3.5">
                <span className="text-[11.5px] font-semibold text-[#667085] block">
                  AI analysis
                </span>
                <strong className="mt-1 block text-[16px] font-extrabold text-[#101828]">
                  {data.analysis_status}
                </strong>
              </div>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-2 text-[13px] font-medium text-[#344054]">
              <p>Status: {data.status}</p>
              <LifecycleBadge status={data.status} />
            </div>

            {data.status === "REVIEWED" && (
              <p className="text-[12.5px] text-[#475467]">
                Next eligible roles: {data.next_step_roles.join(", ")}
              </p>
            )}

            {data.status !== "APPROVED" && data.reason && (
              <p className="rounded-xl border border-amber-200 bg-amber-50 px-3.5 py-2.5 text-[12.5px] font-medium text-amber-800">
                {reasons[data.reason] ?? data.reason}
              </p>
            )}

            {data.rejection_reason && (
              <p
                className="rounded-xl border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-[12.5px] font-medium text-rose-800"
                dir="auto"
              >
                Rejection reason: {data.rejection_reason}
              </p>
            )}

            {data.steps.length > 0 && (
              <div className="space-y-2">
                {data.steps.map((step) => (
                  <div
                    className="rounded-xl border border-[#EAECF0] bg-[#F8FAFC] p-3.5 text-[12.5px]"
                    key={step.step_number}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <strong className="font-bold text-[#101828]">
                        Step {step.step_number}: {step.decision}
                      </strong>
                      <small className="text-[#667085] tabular-nums">
                        {new Date(step.decided_at).toLocaleString()}
                      </small>
                    </div>
                    <p dir="auto" className="text-[#475467] mt-0.5">
                      {step.actor_name} · {step.decided_role}
                    </p>
                    {step.comment && (
                      <p dir="auto" className="mt-1 text-[#101828]">
                        {step.comment}
                      </p>
                    )}
                  </div>
                ))}
              </div>
            )}

            {privileged && data.status === "REVIEWED" && (
              <div className="space-y-3 pt-2 border-t border-[#F2F4F7]">
                <label className="block text-[12.5px] font-semibold text-[#344054]">
                  Approval comment or rejection reason
                  <textarea
                    rows={3}
                    maxLength={500}
                    value={note}
                    dir="auto"
                    onChange={(e) => setNote(e.target.value)}
                    className="mt-1.5 w-full rounded-xl border border-[#D0D5DD] bg-white p-3 text-[13px] text-[#101828] focus:outline-none focus:border-[#1D63ED]"
                  />
                </label>

                <div className="flex flex-wrap items-center gap-2.5">
                  <button
                    type="button"
                    className="df-btn df-btn--primary"
                    disabled={disabled || busy || !data.can_approve}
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
                    className="df-btn df-btn--danger"
                    disabled={disabled || busy || note.trim().length < 10}
                    onClick={() => {
                      if (window.confirm("Reject this document?")) {
                        void mutate("reject", { reason: note.trim() });
                      }
                    }}
                  >
                    Reject
                  </button>
                </div>
              </div>
            )}

            {(data.status === "REJECTED" || data.status === "REVIEWED") && (
              <button
                type="button"
                className="df-btn"
                disabled={disabled || busy}
                onClick={() => {
                  if (
                    window.confirm(
                      "Reopen for review? Previous approvals will no longer apply.",
                    )
                  ) {
                    void mutate("reopen", {});
                  }
                }}
              >
                Reopen for review
              </button>
            )}

            {data.status === "APPROVED" && (
              <p className="rounded-xl border border-emerald-200 bg-emerald-50 px-3.5 py-2.5 text-[12.5px] font-semibold text-emerald-800">
                All required approvals have completed.
              </p>
            )}

            {privileged &&
              !data.counterparty_id &&
              ["PENDING_REVIEW", "REVIEWED"].includes(data.status) && (
                <form
                  className="rounded-xl border border-[#EAECF0] bg-[#F8FAFC] p-4 space-y-3"
                  onSubmit={(e) => {
                    e.preventDefault();
                    void mutate("identity", {
                      tax_id: taxId.trim(),
                      note: note.trim(),
                      verified: true,
                    });
                  }}
                >
                  <fieldset disabled={busy || disabled} className="space-y-3">
                    <h3 className="text-[14px] font-bold text-[#101828]">
                      Verify supplier identity
                    </h3>

                    <label className="block text-[12.5px] font-semibold text-[#344054]">
                      Supplier tax ID
                      <input
                        required
                        minLength={3}
                        maxLength={50}
                        value={taxId}
                        onChange={(e) => {
                          setTaxId(e.target.value);
                          setVerified(false);
                        }}
                        className="mt-1 w-full h-9 rounded-lg border border-[#D0D5DD] bg-white px-3 text-[13px] text-[#101828]"
                      />
                    </label>

                    <label className="block text-[12.5px] font-semibold text-[#344054]">
                      Verification note (optional)
                      <textarea
                        maxLength={500}
                        value={note}
                        onChange={(e) => setNote(e.target.value)}
                        rows={2}
                        className="mt-1 w-full rounded-lg border border-[#D0D5DD] bg-white p-2.5 text-[13px] text-[#101828]"
                      />
                    </label>

                    <label className="flex items-center gap-2 text-[12.5px] font-medium text-[#344054] cursor-pointer">
                      <input
                        type="checkbox"
                        checked={verified}
                        onChange={(e) => setVerified(e.target.checked)}
                      />
                      <span>
                        I verified this tax identity from the source.
                      </span>
                    </label>

                    <button
                      type="submit"
                      className="df-btn df-btn--primary"
                      disabled={!verified || taxId.trim().length < 3}
                    >
                      Save verified identity
                    </button>
                  </fieldset>
                </form>
              )}
          </>
        )}

        {error && (
          <p
            role="alert"
            className="rounded-xl border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-[13px] text-rose-800"
          >
            {error}
          </p>
        )}
      </section>

      {data &&
        privileged &&
        data.document_type === "PO" &&
        data.status === "APPROVED" && (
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
    <div className="space-y-4">
      <div className="flex items-center justify-between gap-2">
        <h2 className="text-[15px] font-bold text-[#101828]">
          My approval queue
        </h2>
        <TonedIcon name="approval-queue" tone="blue" />
      </div>

      {resource.loading && (
        <p role="status" className="text-[13px] text-[#667085]">
          Loading…
        </p>
      )}

      {resource.error && (
        <p
          role="alert"
          className="rounded-xl border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-[13px] text-rose-800"
        >
          {resource.error}
        </p>
      )}

      {resource.data?.items.length === 0 && (
        <p className="py-6 text-center text-[13px] text-[#667085]">
          No eligible documents on this page.
        </p>
      )}

      {!!resource.data?.items.length && (
        <div className="divide-y divide-[#F2F4F7] border border-[#EAECF0] rounded-xl overflow-hidden">
          {resource.data.items.map((item) => (
            <div
              key={item.document_id}
              className="p-3.5 bg-white hover:bg-[#F8FAFC] flex flex-wrap items-center justify-between gap-3 transition-colors"
            >
              <div className="flex items-start gap-3 min-w-0 flex-1">
                <TonedIcon
                  name={item.document_type === "PO" ? "approval-queue" : "file"}
                  tone={item.document_type === "PO" ? "purple" : "blue"}
                  className="mt-0.5"
                />
                <div className="min-w-0 flex-1 max-w-sm space-y-1.5">
                  <div className="flex flex-wrap items-center gap-2">
                    <strong
                      dir="auto"
                      title={item.file_name}
                      className="text-[13.5px] font-semibold text-[#101828] truncate max-w-[240px]"
                    >
                      {item.file_name}
                    </strong>
                    {item.risk_level && <RiskBadge level={item.risk_level} />}
                  </div>
                  <div className="flex items-center gap-2.5 text-[12px] text-[#667085]">
                    <span className="whitespace-nowrap tabular-nums">
                      {uiText("Approval ")}
                      {item.completed_steps + 1}
                      {uiText(" of ")}
                      {item.required_steps}
                    </span>
                    <div className="w-20">
                      <V22MeterBar
                        value={item.completed_steps}
                        max={Math.max(1, item.required_steps)}
                        tone="blue"
                      />
                    </div>
                  </div>
                </div>
              </div>

              <Link
                className="df-btn !min-h-[34px] !px-3 !text-[12px]"
                to={`/documents/${item.document_id}/review`}
              >
                Review document
              </Link>
            </div>
          ))}
        </div>
      )}

      <div className="flex items-center justify-between gap-2 pt-1 text-[12.5px] text-[#667085]">
        <button
          type="button"
          className="df-btn !min-h-[34px] !px-3 !text-[12px]"
          disabled={page <= 1}
          onClick={() => setPage((p) => p - 1)}
        >
          {uiText("Previous")}
        </button>

        <span className="font-medium text-[#344054] tabular-nums">
          {uiText("Page ")}
          {page}
        </span>

        <button
          type="button"
          className="df-btn !min-h-[34px] !px-3 !text-[12px]"
          disabled={!resource.data?.has_more_candidates}
          onClick={() => setPage((p) => p + 1)}
        >
          {uiText("Next")}
        </button>
      </div>
    </div>
  );
}
