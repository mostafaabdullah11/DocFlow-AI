import { useCallback, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useUiText } from "../context/LanguageContext";
import { useAuth } from "../context/AuthContext";
import { hasPermission } from "../types/auth";
import AriesWorkspace from "../components/layout/AriesWorkspace";
import DocumentViewer from "../components/workspace/DocumentViewer";
import {
  ResourceMessage,
  StatusPill,
  WorkspaceNotice,
  useWorkspaceResource,
} from "../components/workspace/WorkspaceUI";
import {
  DuplicateIdentity,
  fieldIssues,
  IssueHint,
  issueStyle,
} from "../components/workspace/ReviewExtras";
import {
  dateLabel,
  errorMessage,
  sizeLabel,
  statusLabel,
  workspaceApi,
} from "../services/workspaceService";
import type {
  LocalDocument,
  DocumentChecks,
} from "../services/workspaceService";
import {
  ConfidenceMiniRing,
  LifecycleBadge,
  OutcomeBadge,
  TonedIcon,
  V22Icon,
  V22ScanningBanner,
} from "../components/ui";
import { documentInfo } from "../components/workspace/DocumentTable";

const LIFECYCLE_STEPS = [
  { key: "UPLOADED", label: "Uploaded" },
  { key: "PROCESSING", label: "Processing" },
  { key: "PENDING_REVIEW", label: "Pending Review" },
  { key: "REVIEWED", label: "Reviewed" },
  { key: "APPROVED", label: "Approved" },
] as const;

function stepIndex(status: string): number {
  const s = status.toUpperCase();
  if (s === "APPROVED") return 4;
  if (s === "REVIEWED" || s === "PROCESSED") return 3;
  if (s === "PENDING_REVIEW" || s === "REVIEW_REQUIRED" || s === "DUPLICATE")
    return 2;
  if (s === "PROCESSING") return 1;
  return 0;
}

function LifecycleStepper({ status }: { status: string }) {
  const uiText = useUiText();
  const activeIdx = stepIndex(status);

  return (
    <div className="card-crisp px-5 py-3.5 flex flex-wrap items-center justify-between gap-3">
      <div className="flex flex-wrap items-center gap-2 sm:gap-3 flex-1">
        {LIFECYCLE_STEPS.map((step, idx) => {
          const done = idx < activeIdx || status.toUpperCase() === "APPROVED";
          const current =
            idx === activeIdx && status.toUpperCase() !== "APPROVED";
          return (
            <div key={step.key} className="flex items-center gap-2">
              <span
                className={`w-6 h-6 rounded-full flex items-center justify-center text-[11px] font-bold border ${
                  done
                    ? "bg-emerald-500 border-emerald-500 text-white"
                    : current
                      ? "bg-[#1D63ED] border-[#1D63ED] text-white"
                      : "bg-[#F8FAFC] border-[#D0D5DD] text-[#667085]"
                }`}
              >
                {done ? "✓" : idx + 1}
              </span>
              <span
                className={`text-[12.5px] font-semibold ${
                  done || current ? "text-[#101828]" : "text-[#667085]"
                }`}
              >
                {uiText(step.label)}
              </span>
              {idx < LIFECYCLE_STEPS.length - 1 && (
                <span className="hidden sm:inline-block w-6 h-px bg-[#EAECF0]" />
              )}
            </div>
          );
        })}
      </div>

      <LifecycleBadge status={status} />
    </div>
  );
}

function DocumentMetadata({
  document,
  checks,
  locatedField,
}: {
  document: LocalDocument;
  checks: DocumentChecks;
  locatedField?: string | null;
}) {
  const uiText = useUiText();
  const extraction = document.extraction;
  const invoice = extraction?.invoice;
  const po = extraction?.purchase_order;
  const data = invoice ?? po;
  const summaryInfo = documentInfo(document);

  const fields = [
    { label: "File name", value: document.file_name },
    {
      label: "Document type",
      value:
        document.document_type === "INVOICE" ? "Invoice" : "Purchase Order",
    },
    { label: "File size", value: sizeLabel(document.file_size) },
    {
      label: "Pages",
      value:
        document.page_count === null ? "Unknown" : String(document.page_count),
    },
    { label: "Uploaded", value: dateLabel(document.created_at) },
    {
      label: "Document number",
      value: invoice?.invoice_number ?? po?.po_number ?? "Not available",
      key: document.document_type === "INVOICE" ? "invoice_number" : "po_number",
    },
    {
      label: "Supplier",
      value: data?.supplier_name || "Not available",
      key: "supplier_name",
    },
    {
      label: "Document date",
      value: invoice?.invoice_date ?? po?.order_date ?? "Not available",
      key: document.document_type === "INVOICE" ? "invoice_date" : "order_date",
    },
    {
      label: "Total amount",
      value:
        data?.total_amount != null
          ? `${data.total_amount} ${data.currency ?? ""}`.trim()
          : "Not available",
      key: "total_amount",
    },
    {
      label: "Extraction outcome",
      value: extraction?.outcome
        ? statusLabel(extraction.outcome)
        : "Not available",
    },
  ];

  const itemFields = [
    "description",
    "quantity",
    "unit_price",
    "line_total",
  ] as const;

  return (
    <section className="card-crisp p-6 space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <span className="text-[11px] font-bold uppercase tracking-wider text-[#1D63ED]">
            DOCUMENT INFORMATION
          </span>
          <h3 className="text-[16px] font-bold text-[#101828] mt-0.5">
            Details
          </h3>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {extraction?.outcome && <OutcomeBadge outcome={extraction.outcome} />}
          {summaryInfo.confidence !== null && (
            <ConfidenceMiniRing value={summaryInfo.confidence} />
          )}
          <StatusPill status={document.status} />
        </div>
      </div>

      <dl className="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
        {fields.map((field) => {
          const issues = field.key
            ? fieldIssues(checks.issues, field.key)
            : [];
          const isLocated =
            !!locatedField &&
            !!field.key &&
            locatedField.replace(/^header\./, "") === field.key;

          return (
            <div
              key={field.label}
              id={field.key ? `doc-field-${field.key}` : undefined}
              style={issueStyle(issues)}
              className={`rounded-xl border border-[#EAECF0] bg-[#F8FAFC] p-3.5 transition-all ${
                isLocated
                  ? "field-pulse ring-2 ring-[#1D63ED] bg-[var(--df-selected-bg)]"
                  : ""
              }`}
            >
              <dt className="text-[11.5px] font-semibold text-[#667085]">
                {field.label}
              </dt>
              <dd
                dir="auto"
                className="mt-1 text-[13.5px] font-semibold text-[#101828] break-words tabular-nums"
              >
                {field.value}
                <IssueHint issues={issues} />
              </dd>
            </div>
          );
        })}
      </dl>

      {!data && (
        <div className="rounded-xl border border-blue-200 bg-[#EFF6FF] p-4 text-[13px] text-[#1D4ED8]">
          <strong className="font-bold block">
            {extraction?.outcome === "FAILED"
              ? uiText("Extraction failed")
              : "Extraction pending"}
          </strong>
          <span className="text-[#344054]">
            The original file is available. Structured document data has not
            been completed yet.
          </span>
        </div>
      )}

      {data && (
        <div className="space-y-3 pt-2 border-t border-[#EAECF0]">
          <div>
            <span className="text-[10.5px] font-bold uppercase tracking-wider text-[#1D63ED]">
              STORED DATA
            </span>
            <h3 className="text-[15px] font-bold text-[#101828] mt-0.5">
              {uiText("Line items")}
            </h3>
          </div>

          {data.line_items.length ? (
            <div className="overflow-x-auto rounded-xl border border-[#EAECF0]">
              <table className="w-full min-w-[420px] border-collapse text-start text-[13px]">
                <thead className="bg-[#F8FAFC] border-b border-[#EAECF0] text-[11px] font-semibold uppercase tracking-wider text-[#667085]">
                  <tr>
                    <th className="py-2.5 px-3.5 text-start">Description</th>
                    <th className="py-2.5 px-3.5 text-end">Quantity</th>
                    <th className="py-2.5 px-3.5 text-end">Unit price</th>
                    <th className="py-2.5 px-3.5 text-end">
                      {uiText("Total")}
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#F2F4F7]">
                  {data.line_items.map((item, index) => (
                    <tr key={index} className="hover:bg-[#F8FAFC]">
                      {itemFields.map((field, fIdx) => {
                        const issues = fieldIssues(
                          checks.issues,
                          field,
                          index,
                        );
                        return (
                          <td
                            key={field}
                            style={issueStyle(issues)}
                            className={`py-2.5 px-3.5 ${
                              fIdx === 0
                                ? "font-medium text-[#101828]"
                                : "text-end tabular-nums text-[#344054]"
                            }`}
                          >
                            {item[field] ?? "—"}
                            <IssueHint issues={issues} />
                          </td>
                        );
                      })}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <div className="py-6 text-center text-[13px] text-[#667085] rounded-xl bg-[#F8FAFC] border border-[#EAECF0]">
              {uiText("No line items available.")}
            </div>
          )}
        </div>
      )}
    </section>
  );
}

function ChecksPanel({
  document,
  checks,
  refresh,
  onLocateField,
}: {
  document: LocalDocument;
  checks: DocumentChecks;
  refresh: () => void;
  onLocateField?: (fieldKey: string) => void;
}) {
  const uiText = useUiText();
  const { user } = useAuth();
  const canResolve = hasPermission(user, "flags:resolve");

  const [note, setNote] = useState("");
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");

  const locked =
    document.status === "APPROVED" || document.status === "DUPLICATE";
  const disabled = locked || document.status === "PROCESSING" || !!busy;
  const hasData = !!(
    document.extraction?.invoice || document.extraction?.purchase_order
  );

  async function execute(id: string, task: () => Promise<unknown>) {
    if (busy) return;
    setBusy(id);
    setError("");

    try {
      await task();
      setNote("");
      refresh();
    } catch (reason) {
      setError(errorMessage(reason));
    } finally {
      setBusy("");
    }
  }

  function acknowledge(id: string, severity: string) {
    if (severity === "ERROR" && !note.trim()) {
      setError("Enter an acknowledgement note.");
      return;
    }
    void execute(id, () => workspaceApi.acknowledge(id, note));
  }

  function resolve(id: string, resolution: "CONFIRMED" | "DISMISSED") {
    if (!note.trim()) {
      setError("Enter a duplicate resolution note.");
      return;
    }
    if (
      resolution === "CONFIRMED" &&
      (locked ||
        !window.confirm("Confirm that this invoice is a duplicate?"))
    ) {
      return;
    }
    void execute(id, () => workspaceApi.resolve(id, resolution, note));
  }

  return (
    <div className="space-y-5">
      {/* CHECKS CONTROL CARD */}
      <section className="card-crisp p-6 space-y-4">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <span className="text-[11px] font-bold uppercase tracking-wider text-[#1D63ED]">
              DOCUMENT CHECKS
            </span>
            <h3 className="text-[16px] font-bold text-[#101828] mt-0.5">
              Validation and duplicate checks
            </h3>
            <p className="text-[12.5px] text-[#667085] mt-0.5">
              Run the business checks against the currently stored document
              data.
            </p>
          </div>

          <button
            type="button"
            className="df-btn df-btn--primary !min-h-[36px]"
            disabled={disabled}
            onClick={() =>
              void execute("refresh", () =>
                workspaceApi.refreshChecks(document.document_id),
              )
            }
          >
            <V22Icon name="refresh" size={15} />
            <span>
              {busy === "refresh" ? "Checking document..." : "Run checks"}
            </span>
          </button>
        </div>

        <label className="block">
          <span className="block text-[12.5px] font-semibold text-[#344054] mb-1.5">
            Acknowledgement / resolution note
          </span>
          <textarea
            rows={3}
            value={note}
            maxLength={500}
            disabled={!!busy}
            placeholder="Enter the reason for your decision..."
            onChange={(event) => setNote(event.target.value)}
            className="w-full rounded-xl border border-[#D0D5DD] bg-white p-3 text-[13px] text-[#101828] placeholder:text-[#98A2B3] focus:outline-none focus:border-[#1D63ED]"
          />
        </label>

        <p className="text-[12px] text-[#667085]">
          Acknowledging an issue does not correct the underlying financial
          value.
        </p>

        {error && (
          <div
            className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-[13px] font-medium text-rose-800"
            role="alert"
          >
            {error}
          </div>
        )}
      </section>

      {/* VALIDATION ISSUES CARD */}
      <section className="card-crisp p-6 space-y-4">
        <div className="flex items-center justify-between gap-3">
          <div>
            <span className="text-[11px] font-bold uppercase tracking-wider text-[#1D63ED]">
              FINANCIAL VALIDATION
            </span>
            <h3 className="text-[15.5px] font-bold text-[#101828] mt-0.5">
              Validation issues
            </h3>
          </div>
          <span className="px-2.5 py-0.5 rounded-full text-[11.5px] font-semibold bg-[#F2F4F7] text-[#344054]">
            {checks.issues.length} issues
          </span>
        </div>

        {!checks.issues.length ? (
          <div
            className={`rounded-xl border p-4 text-[13px] ${
              hasData
                ? "border-emerald-200 bg-emerald-50/70 text-emerald-800 font-medium"
                : "border-[#EAECF0] bg-[#F8FAFC] text-[#667085]"
            }`}
          >
            {hasData
              ? "No stored validation issues. Run checks to verify the current data."
              : "Financial validation requires extracted document data."}
          </div>
        ) : (
          <div className="space-y-3">
            {checks.issues.map((issue) => {
              const isErr = issue.severity === "ERROR";
              return (
                <article
                  key={issue.id}
                  className={`rounded-xl border p-4 space-y-2 ${
                    isErr
                      ? "border-rose-200 bg-rose-50/40"
                      : "border-amber-200 bg-amber-50/40"
                  }`}
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <strong className="text-[13.5px] font-bold text-[#101828]">
                      {issue.rule_code} · {issue.field_key}
                      {issue.line_no ? ` · Line ${issue.line_no}` : ""}
                    </strong>

                    <span
                      className={`px-2 py-0.5 rounded-full text-[11px] font-bold border ${
                        isErr
                          ? "bg-rose-50 text-rose-700 border-rose-200"
                          : "bg-amber-50 text-amber-700 border-amber-200"
                      }`}
                    >
                      {issue.severity}
                    </span>
                  </div>

                  <p className="text-[13px] text-[#344054]">{issue.message}</p>

                  {issue.acknowledged ? (
                    <div className="text-[12px] text-[#667085]">
                      <small className="font-semibold text-emerald-700">
                        {uiText("Acknowledged")}
                        {issue.acknowledged_at
                          ? ` · ${dateLabel(issue.acknowledged_at)}`
                          : ""}
                      </small>
                      {issue.note && <p className="mt-0.5">Note: {issue.note}</p>}
                    </div>
                  ) : (
                    <div className="flex flex-wrap items-center gap-2 pt-0.5">
                      {onLocateField && issue.field_key && (
                        <button
                          type="button"
                          className="df-btn !min-h-[34px] !px-3 !text-[12px]"
                          onClick={() => onLocateField(issue.field_key)}
                        >
                          {uiText("Locate field")}
                        </button>
                      )}
                      <button
                        type="button"
                        className="df-btn !min-h-[34px] !px-3 !text-[12px]"
                        disabled={disabled}
                        onClick={() => acknowledge(issue.id, issue.severity)}
                      >
                        {busy === issue.id ? "Saving..." : uiText("Acknowledge")}
                      </button>
                    </div>
                  )}
                </article>
              );
            })}
          </div>
        )}
      </section>

      {/* DUPLICATE DETECTION CARD */}
      <section className="card-crisp p-6 space-y-4">
        <div className="flex items-start justify-between gap-3">
          <div>
            <span className="text-[11px] font-bold uppercase tracking-wider text-[#1D63ED]">
              DUPLICATE DETECTION
            </span>
            <h3 className="text-[15.5px] font-bold text-[#101828] mt-0.5">
              Potential duplicates
            </h3>
            <p className="text-[12.5px] text-[#667085]">
              Matching invoice numbers and original file hashes.
            </p>
          </div>

          <span className="px-2.5 py-0.5 rounded-full text-[11.5px] font-semibold bg-[#F2F4F7] text-[#344054]">
            {checks.duplicates.length} flags
          </span>
        </div>

        {!checks.duplicates.length ? (
          <div className="rounded-xl border border-[#EAECF0] bg-[#F8FAFC] p-4 text-[13px] text-[#667085] flex items-center gap-2.5">
            <TonedIcon name="duplicates" tone="slate" />
            <span>No stored duplicate flags for this document.</span>
          </div>
        ) : (
          <div className="space-y-3">
            {checks.duplicates.map((flag) => (
              <article
                key={flag.id}
                className="rounded-xl border border-amber-200 bg-amber-50/30 p-4 space-y-3"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <strong className="text-[14px] font-bold text-[#101828]">
                    {flag.matched_file_name}
                  </strong>
                  <StatusPill status={flag.resolution} />
                </div>

                <DuplicateIdentity id={flag.matched_document_id} />

                <div className="flex flex-wrap items-center justify-between gap-2 text-[12.5px] text-[#475467]">
                  <p>
                    Detection basis:{" "}
                    <strong>{flag.basis.map(statusLabel).join(", ")}</strong>
                  </p>

                  <Link
                    className="font-semibold text-[#1D63ED] hover:underline"
                    to={`/documents/${flag.matched_document_id}`}
                  >
                    {uiText("View matched document")}
                  </Link>
                </div>

                {flag.resolution === "UNRESOLVED" && canResolve ? (
                  <div className="flex flex-wrap items-center gap-2 pt-1">
                    <button
                      type="button"
                      className="df-btn !min-h-[34px] !px-3 !text-[12px]"
                      disabled={!!busy || document.status === "PROCESSING"}
                      onClick={() => resolve(flag.id, "DISMISSED")}
                    >
                      {uiText("Dismiss")}
                    </button>

                    <button
                      type="button"
                      className="df-btn df-btn--danger !min-h-[34px] !px-3 !text-[12px]"
                      disabled={disabled}
                      onClick={() => resolve(flag.id, "CONFIRMED")}
                    >
                      {uiText("Confirm duplicate")}
                    </button>
                  </div>
                ) : (
                  <div className="text-[12px] text-[#667085]">
                    <small className="font-semibold text-[#344054]">
                      Resolution: {statusLabel(flag.resolution)}
                    </small>
                    {flag.resolved_at && (
                      <small> Resolved on {dateLabel(flag.resolved_at)}</small>
                    )}
                    {flag.note && <p className="mt-0.5">Note: {flag.note}</p>}
                  </div>
                )}
              </article>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}

export default function LocalDocumentDetailsPage() {
  const uiText = useUiText();
  const { id = "" } = useParams<{ id: string }>();

  const load = useCallback(
    async (signal: AbortSignal) => {
      if (!id) {
        throw new Error("Document ID is missing.");
      }
      const [document, checks] = await Promise.all([
        workspaceApi.get(id, signal),
        workspaceApi.checks(id, signal),
      ]);
      return { document, checks };
    },
    [id],
  );

  const resource = useWorkspaceResource(load);
  const [locatedField, setLocatedField] = useState<string | null>(null);

  function locateField(fieldKey: string) {
    const clean = fieldKey.replace(/^header\./, "");
    setLocatedField(clean);
    const el = window.document.getElementById(`doc-field-${clean}`);
    if (el && typeof el.scrollIntoView === "function") {
      el.scrollIntoView({ behavior: "smooth", block: "center" });
    }
  }

  return (
    <AriesWorkspace
      active="documents"
      title={uiText("Document details")}
      description={uiText(
        "Inspect the original file and stored document checks.",
      )}
      action={
        <Link to="/documents" className="df-btn">
          <V22Icon name="chevron-left" size={15} className="rtl:rotate-180" />
          <span>{uiText("Back to documents")}</span>
        </Link>
      }
    >
      <WorkspaceNotice />

      <ResourceMessage loading={resource.loading} error={resource.error}>
        {resource.data && (
          <div className="space-y-5">
            <LifecycleStepper status={resource.data.document.status} />

            {resource.data.document.status === "PROCESSING" && (
              <V22ScanningBanner
                title={uiText("Extraction in progress")}
                subtitle={uiText("Analyzing document pages and validating financial totals.")}
                fileName={resource.data.document.file_name}
              />
            )}

            <div className="grid grid-cols-1 xl:grid-cols-12 gap-6 items-start">
              <div className="xl:col-span-5">
                <DocumentViewer
                  key={resource.data.document.document_id}
                  document={resource.data.document}
                />
              </div>

              <div className="xl:col-span-7 space-y-5">
                <DocumentMetadata
                  document={resource.data.document}
                  checks={resource.data.checks}
                  locatedField={locatedField}
                />

                <ChecksPanel
                  key={resource.data.document.document_id}
                  document={resource.data.document}
                  checks={resource.data.checks}
                  refresh={resource.refresh}
                  onLocateField={locateField}
                />
              </div>
            </div>
          </div>
        )}
      </ResourceMessage>
    </AriesWorkspace>
  );
}
