import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useUiText } from "../context/LanguageContext";
import type { Evidence } from "../services/extractionEvidence";
import AriesWorkspace from "../components/layout/AriesWorkspace";
import DocumentViewer from "../components/workspace/DocumentViewer";
import {
  ResourceMessage,
  StatusPill,
  useWorkspaceResource,
} from "../components/workspace/WorkspaceUI";
import {
  DuplicateIdentity,
  fieldIssues,
  issueStyle,
  IssueHint,
  OcrTextPanel,
} from "../components/workspace/ReviewExtras";
import { useUnsavedChanges } from "../hooks/useUnsavedChanges";
import { useAuth } from "../context/AuthContext";
import { hasPermission } from "../types/auth";
import {
  errorMessage,
  statusLabel,
  workspaceApi,
} from "../services/workspaceService";
import type {
  DocumentChecks,
  LocalDocument,
} from "../services/workspaceService";
import { workflowApi } from "../services/workflowService";
import type {
  ComparisonResult,
  EditableData,
  EditableItem,
  POCandidate,
  SavedMatch,
  WorkflowStatus,
} from "../services/workflowService";
import {
  LifecycleBadge,
  OutcomeBadge,
  TonedIcon,
  V22Icon,
  V22ScanningBanner,
} from "../components/ui";

type HeaderField = Exclude<keyof EditableData, "items">;

type WorkspaceData = {
  document: LocalDocument;
  status: WorkflowStatus;
  checks: DocumentChecks;
  candidates: POCandidate[];
  matches: SavedMatch[];
};

const savedAtRevision = new Map<string, string>();
const carriedErrors = new Map<string, string>();

const ITEM_FIELDS: (keyof EditableItem)[] = [
  "description",
  "quantity",
  "unit_price",
  "line_total",
];

const ITEM_LABELS = {
  description: "Description",
  quantity: "Quantity",
  unit_price: "Unit price",
  line_total: "Line total",
};

const EMPTY_ITEM: EditableItem = {
  description: null,
  quantity: null,
  unit_price: null,
  line_total: null,
};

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

function initialData(document: LocalDocument): EditableData {
  const invoice = document.extraction?.invoice;
  const po = document.extraction?.purchase_order;
  const data = invoice ?? po;

  return {
    number: invoice?.invoice_number ?? po?.po_number ?? null,
    ...(invoice ? { po_reference: invoice.po_reference ?? null } : {}),
    supplier_name: data?.supplier_name ?? null,
    business_date: invoice?.invoice_date ?? po?.order_date ?? null,
    currency: data?.currency ?? null,
    subtotal: invoice?.subtotal ?? null,
    tax_amount: invoice?.tax_amount ?? null,
    discount_amount: invoice?.discount_amount ?? null,
    total_amount: data?.total_amount ?? null,
    items: data?.line_items.map((item) => ({ ...item })) ?? [],
  };
}

function Confidence({ value }: { value: number | undefined }) {
  if (value === undefined) {
    return (
      <small className="inline-flex items-center px-2 py-0.5 rounded-full text-[10.5px] font-medium bg-slate-100 text-slate-500">
        Not scored
      </small>
    );
  }

  const pct = Math.round(value * 100);
  const classes =
    value >= 0.8
      ? "bg-emerald-50 text-emerald-700 border-emerald-200"
      : value >= 0.5
        ? "bg-amber-50 text-amber-700 border-amber-200"
        : "bg-rose-50 text-rose-700 border-rose-200";
  const dotClass =
    value >= 0.8
      ? "bg-emerald-500"
      : value >= 0.5
        ? "bg-amber-500"
        : "bg-rose-500";

  return (
    <small
      className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10.5px] font-semibold border tabular-nums ${classes}`}
    >
      <span aria-hidden="true" className={`w-1.5 h-1.5 rounded-full ${dotClass}`} />
      <span>{pct}%</span>
    </small>
  );
}

function SectionTitle({ eyebrow, title }: { eyebrow: string; title: string }) {
  return (
    <div>
      <span className="text-[10.5px] font-bold uppercase tracking-wider text-[#1D63ED] block">
        {eyebrow}
      </span>
      <h3 className="text-[15.5px] font-bold text-[#101828] mt-0.5">{title}</h3>
    </div>
  );
}

function ComparisonTable({ match }: { match: SavedMatch }) {
  const uiText = useUiText();
  const payload = match.differences as Partial<ComparisonResult> | null;
  const rows = Array.isArray(payload?.comparisons) ? payload.comparisons : [];

  return (
    <div className="rounded-xl border border-[#EAECF0] bg-[#FCFCFD] p-4 space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <strong className="text-[14px] font-bold text-[#101828]">
          {match.po_number ?? "Purchase order"}
        </strong>
        <StatusPill status={match.result} />
      </div>

      {match.stale && (
        <div className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-[12.5px] text-amber-900">
          <strong className="font-bold">{uiText("Outdated comparison")}</strong>
          <span> — {uiText("Document data has changed. Run matching again.")}</span>
        </div>
      )}

      {rows.length ? (
        <div className="overflow-x-auto rounded-xl border border-[#EAECF0] bg-white">
          <table className="w-full border-collapse text-start text-[12.5px]">
            <thead className="bg-[#F8FAFC] border-b border-[#EAECF0] text-[11px] font-semibold uppercase tracking-wider text-[#667085]">
              <tr>
                <th className="py-2.5 px-3 text-start">{uiText("Field")}</th>
                <th className="py-2.5 px-3 text-start">{uiText("Invoice")}</th>
                <th className="py-2.5 px-3 text-start">
                  {uiText("Purchase Order")}
                </th>
                <th className="py-2.5 px-3 text-start">
                  {uiText("Difference")}
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#F2F4F7]">
              {rows.map((row, index) => (
                <tr
                  key={`${row.field}-${index}`}
                  className={
                    row.matched
                      ? "hover:bg-[#F8FAFC]"
                      : "wf-difference bg-rose-50/50 text-rose-900"
                  }
                >
                  <td className="py-2.5 px-3 font-medium">{row.field}</td>
                  <td className="py-2.5 px-3 tabular-nums">
                    {row.invoice ?? "—"}
                  </td>
                  <td className="py-2.5 px-3 tabular-nums">
                    {row.purchase_order ?? "—"}
                  </td>
                  <td className="py-2.5 px-3 font-semibold tabular-nums">
                    {row.matched ? "Match" : (row.difference ?? "Different")}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <p className="text-[12.5px] text-[#667085]">
          {uiText(
            "This comparison was stored using a previous database format.",
          )}
        </p>
      )}
    </div>
  );
}

function ReviewWorkspace({
  value,
  refresh,
}: {
  value: WorkspaceData;
  refresh: () => void;
}) {
  const uiText = useUiText();
  const { document, status, checks, candidates, matches } = value;
  const { user } = useAuth();
  const canApprove = hasPermission(user, "documents:approve");
  const canResolve = hasPermission(user, "flags:resolve");

  const [selectedEvidence, setSelectedEvidence] = useState<Evidence | null>(
    null,
  );
  const [locatedField, setLocatedField] = useState<string | null>(null);
  const [draft, setDraft] = useState(() => initialData(document));
  const [dirty, setDirty] = useState(false);
  const [itemsStructureChanged, setItemsStructureChanged] = useState(false);
  const [note, setNote] = useState("");
  const [decisionNote, setDecisionNote] = useState("");
  const [selectedPO, setSelectedPO] = useState("");
  const [busy, setBusy] = useState("");
  const [error, setError] = useState(() => {
    const carried = carriedErrors.get(document.document_id) ?? "";
    carriedErrors.delete(document.document_id);
    return carried;
  });
  const [pollError, setPollError] = useState("");

  const actionRef = useRef(false);
  const [savedRevision] = useState(
    () => savedAtRevision.get(document.document_id) ?? "",
  );

  const id = document.document_id;
  const revision = document.updated_at;
  const isInvoice = document.document_type === "INVOICE";
  const locked =
    document.status === "APPROVED" || document.status === "DUPLICATE";
  const processing = document.status === "PROCESSING";
  const canEdit = !locked && !processing && !busy;
  const unsaved = dirty || !!note.trim() || !!decisionNote.trim();

  useUnsavedChanges(unsaved || !!busy);

  const alreadySaved =
    !locked && savedRevision === revision && !dirty && !note.trim();

  const failed =
    document.extraction?.outcome === "FAILED" || status.outcome === "FAILED";

  const scores = new Map(
    document.extraction?.confidences.map((item) => [item.field, item.score]) ??
      [],
  );

  useEffect(() => {
    if (
      unsaved ||
      busy ||
      !["UPLOADED", "PROCESSING"].includes(document.status)
    ) {
      return;
    }

    let active = true;
    let polling = false;
    const controller = new AbortController();

    const poll = async () => {
      if (polling || !active || window.document.hidden) return;
      polling = true;

      try {
        const current = await workflowApi.status(id, controller.signal);
        if (!active) return;
        setPollError("");

        if (
          current.updated_at !== revision ||
          current.status !== document.status
        ) {
          active = false;
          refresh();
        }
      } catch (reason) {
        if (active) {
          setPollError(errorMessage(reason));
        }
      } finally {
        polling = false;
      }
    };

    const interval = window.setInterval(() => {
      void poll();
    }, 2500);

    return () => {
      active = false;
      window.clearInterval(interval);
      controller.abort();
    };
  }, [id, revision, document.status, unsaved, busy, refresh]);

  const discard = () => !unsaved || window.confirm("Discard unsaved changes?");

  function updateHeader(field: HeaderField, value: string) {
    setDraft((current) => ({
      ...current,
      [field]: value || null,
    }));
    setDirty(true);
  }

  function updateItem(
    index: number,
    field: keyof EditableItem,
    value: string,
  ) {
    setDraft((current) => ({
      ...current,
      items: current.items.map((item, i) =>
        i === index ? { ...item, [field]: value || null } : item,
      ),
    }));
    setDirty(true);
  }

  async function execute(action: string, task: () => Promise<unknown>) {
    if (busy || actionRef.current) return;

    actionRef.current = true;
    setBusy(action);
    setError("");

    try {
      await task();
      setDirty(false);
      setNote("");
      setDecisionNote("");
      refresh();
    } catch (reason) {
      setError(errorMessage(reason));
    } finally {
      actionRef.current = false;
      setBusy("");
    }
  }

  function save() {
    if (alreadySaved || busy || actionRef.current) return;

    if (
      decisionNote.trim() &&
      !window.confirm(
        "Saving verified data will discard the unused decision note. Continue?",
      )
    ) {
      return;
    }

    void execute("save", async () => {
      const saved = await workflowApi.save(id, revision, draft, note.trim());
      savedAtRevision.set(id, saved.updated_at);
    });
  }

  async function approveNow() {
    if (busy || actionRef.current) return;

    if (
      !window.confirm(
        document.status === "PENDING_REVIEW"
          ? "Mark this document as reviewed and approve it? It will become read-only and eligible for export."
          : "Approve this document? It will become read-only and eligible for export.",
      )
    ) {
      return;
    }

    actionRef.current = true;
    setBusy("approve");
    setError("");

    let reviewed = false;

    try {
      let current = revision;
      if (document.status === "PENDING_REVIEW") {
        current = (await workflowApi.review(id, current)).updated_at;
        reviewed = true;
      }
      await workflowApi.approve(id, current);
      refresh();
    } catch (reason) {
      const message = errorMessage(reason);
      if (reviewed) {
        carriedErrors.set(id, message);
        refresh();
      } else {
        setError(message);
      }
    } finally {
      actionRef.current = false;
      setBusy("");
    }
  }

  function startProcessing(retry: boolean) {
    if (
      !discard() ||
      (retry &&
        !window.confirm(
          "Reprocessing may replace existing extracted data. Continue?",
        ))
    ) {
      return;
    }

    void execute("processing", () =>
      retry ? workflowApi.reprocess(id) : workflowApi.process(id),
    );
  }

  function acknowledge(issueId: string, severity: string) {
    if (severity === "ERROR" && !decisionNote.trim()) {
      setError("An acknowledgement reason is required.");
      return;
    }

    void execute(`issue-${issueId}`, () =>
      workspaceApi.acknowledge(issueId, decisionNote.trim()),
    );
  }

  function resolveDuplicate(
    flagId: string,
    resolution: "CONFIRMED" | "DISMISSED",
  ) {
    if (!decisionNote.trim()) {
      setError("A duplicate resolution reason is required.");
      return;
    }

    if (
      resolution === "CONFIRMED" &&
      !window.confirm("Confirm this document as a duplicate?")
    ) {
      return;
    }

    void execute(`duplicate-${flagId}`, () =>
      workspaceApi.resolve(flagId, resolution, decisionNote.trim()),
    );
  }

  const fields: {
    key: HeaderField;
    label: string;
    type?: string;
    confidenceKey?: string;
  }[] = [
    {
      key: "number",
      label: isInvoice ? "Invoice number" : "PO number",
      confidenceKey: isInvoice ? "invoice_number" : "po_number",
    },
    { key: "supplier_name", label: "Supplier" },
    {
      key: "business_date",
      label: "Document date",
      type: "date",
      confidenceKey: isInvoice ? "invoice_date" : "order_date",
    },
    { key: "currency", label: "Currency" },
    ...(isInvoice
      ? [
          { key: "po_reference" as const, label: "PO reference" },
          { key: "subtotal" as const, label: "Subtotal" },
          { key: "tax_amount" as const, label: "Tax amount" },
          { key: "discount_amount" as const, label: "Discount amount" },
        ]
      : []),
    { key: "total_amount", label: "Total amount" },
  ];

  const blockActions =
    locked || processing || dirty || !!busy || !!note.trim();

  const activeStep = stepIndex(document.status);

  return (
    <div className="space-y-5">
      {/* TOP V22 LIFECYCLE STEPPER & DOCUMENT STATUS CARD */}
      <section className="card-crisp p-5 space-y-4">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="flex items-start gap-3.5 min-w-0">
            <TonedIcon
              name={isInvoice ? "file" : "approval-queue"}
              tone={isInvoice ? "blue" : "purple"}
              className="!w-10 !h-10 !rounded-xl mt-0.5"
            />
            <div className="min-w-0">
              <span className="text-[10.5px] font-bold uppercase tracking-wider text-[#1D63ED]">
                {uiText("PROCESSING STATUS")}
              </span>
              <h2 className="text-[17px] font-bold text-[#101828] truncate">
                {document.file_name}
              </h2>
              <div className="mt-1.5 flex flex-wrap items-center gap-2">
                <LifecycleBadge status={document.status} />
                {status.outcome && <OutcomeBadge outcome={status.outcome} />}
                {document.extraction?.method && (
                  <span className="px-2 py-0.5 rounded-md text-[11px] font-semibold bg-[#F2F4F7] text-[#475467]">
                    {uiText(statusLabel(document.extraction.method))}
                  </span>
                )}
              </div>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              className="df-btn !min-h-[36px]"
              disabled={!!busy}
              onClick={() => {
                if (discard()) refresh();
              }}
            >
              <V22Icon name="refresh" size={14} />
              <span>{uiText("Refresh")}</span>
            </button>

            {document.status === "UPLOADED" && (
              <button
                type="button"
                className="df-btn df-btn--primary !min-h-[36px]"
                disabled={!!busy}
                onClick={() => startProcessing(false)}
              >
                <V22Icon name="sparkles" size={15} />
                <span>{uiText("Start extraction")}</span>
              </button>
            )}

            {!locked && document.status !== "UPLOADED" && (
              <button
                type="button"
                className="df-btn !min-h-[36px]"
                disabled={!!busy}
                onClick={() => startProcessing(true)}
              >
                <V22Icon name="refresh" size={14} />
                <span>
                  {uiText(processing
                    ? "Retry stalled processing"
                    : "Reprocess document")}
                </span>
              </button>
            )}
          </div>
        </div>

        {/* 5-STEP LIFECYCLE BAR */}
        <div className="pt-3 border-t border-[#F2F4F7] flex flex-wrap items-center gap-2 sm:gap-3">
          {LIFECYCLE_STEPS.map((step, idx) => {
            const done =
              idx < activeStep || document.status.toUpperCase() === "APPROVED";
            const current =
              idx === activeStep &&
              document.status.toUpperCase() !== "APPROVED";
            return (
              <div key={step.key} aria-current={current ? "step" : undefined} className="flex items-center gap-2">
                <span
                  aria-hidden="true"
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

        {processing && (
          <V22ScanningBanner
            title={uiText("Extraction in progress. Status refreshes automatically.")}
            subtitle={uiText("Reading document pages, extracting fields and running financial checks.")}
            fileName={document.file_name}
          />
        )}

        {pollError && (
          <div
            className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-2.5 text-[12.5px] font-medium text-rose-800"
            role="alert"
          >
            {pollError}
          </div>
        )}

        {status.is_mock && (
          <div className="rounded-xl border border-amber-200 bg-amber-50/70 px-4 py-2.5 text-[12.5px] text-amber-900">
            <strong className="font-bold">{uiText("Mock extraction")}</strong>
            <span> — {uiText(
                "These values are development data, not real OCR results. Verify against the original file and save before approval.",
              )}
            </span>
          </div>
        )}

        {failed && (
          <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-2.5 text-[12.5px] text-rose-900">
            <strong className="font-bold">
              {uiText("Extraction failed")}
            </strong>
            <span>
              {" — "}
              {status.message ?? "Enter document information manually."}
            </span>
          </div>
        )}

        {status.manual_edit && (
          <div className="rounded-xl border border-blue-200 bg-[#EFF6FF] px-4 py-2.5 text-[12.5px] text-[#1D4ED8]">
            <strong className="font-bold">
              {uiText("Human-verified data")}
            </strong>
            {status.manual_edit.note && (
              <span> — {status.manual_edit.note}</span>
            )}
          </div>
        )}

        {status.approved_at && (
          <p className="text-[12px] text-[#667085]">
            {uiText("Approved at")}{" "}
            {new Date(status.approved_at).toLocaleString()}
          </p>
        )}

        {error && (
          <div
            className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-[13px] font-medium text-rose-800"
            role="alert"
          >
            {error}
          </div>
        )}
      </section>

      {/* FLAGSHIP SPLIT-SCREEN AI REVIEW GRID */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-6 items-start">
        {/* LEFT 5 COLS: DOCUMENT PREVIEW + EVIDENCE + OCR */}
        <div className="xl:col-span-5 space-y-5">
          <DocumentViewer
            document={document}
            showEvidence
            onEvidenceSelect={setSelectedEvidence}
          />

          <OcrTextPanel
            id={id}
            revision={revision}
            status={document.status}
            documentType={document.document_type}
          />
        </div>

        {/* RIGHT 7 COLS: EXTRACTED DATA + LINE ITEMS + VALIDATION + MATCHING + APPROVAL */}
        <div className="xl:col-span-7 space-y-5">
          {/* 1. EXTRACTED HEADER FIELDS */}
          <section className="card-crisp p-6 space-y-4">
            <SectionTitle
              eyebrow="EXTRACTED INFORMATION"
              title={uiText("Review and correct fields")}
            />

            {locked && (
              <div className="rounded-xl border border-slate-200 bg-[#F8FAFC] px-4 py-3 text-[12.5px] text-[#475467]">
                <strong className="font-bold text-[#101828]">
                  {uiText("Read-only document")}
                </strong>
                <span>
                  {" — "}
                  {uiText(
                    "Approved and confirmed duplicate documents cannot be edited.",
                  )}
                </span>
              </div>
            )}

            {dirty && (
              <div className="rounded-xl border border-amber-200 bg-amber-50/70 px-4 py-2.5 text-[12.5px] text-amber-900">
                {uiText(
                  "Unsaved changes. Validation highlights refer to the last saved data; save to recalculate.",
                )}
              </div>
            )}

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              {fields.map((field) => {
                const key = field.confidenceKey ?? field.key;
                const issues = fieldIssues(checks.issues, key);
                const evidenceActive =
                  (selectedEvidence?.currentRun &&
                    selectedEvidence.target === "FIELD" &&
                    [key, field.key].includes(selectedEvidence.field_name)) ||
                  (locatedField !== null &&
                    [key, field.key].includes(locatedField));

                return (
                  <label
                    key={field.key}
                    id={`review-field-${key}`}
                    className={`block rounded-xl p-2.5 -m-2.5 transition-all ${
                      evidenceActive
                        ? "field-pulse bg-[var(--df-selected-bg)] ring-2 ring-[#1D63ED]"
                        : ""
                    }`}
                  >
                    <span className="flex items-center justify-between gap-2 mb-1.5">
                      <span className="text-[12.5px] font-semibold text-[#344054]">
                        {field.label}
                      </span>
                      <Confidence
                        value={dirty ? undefined : scores.get(key)}
                      />
                    </span>

                    <input
                      dir="auto"
                      aria-label={field.label}
                      aria-invalid={issues.some((i) => i.severity === "ERROR")}
                      style={issueStyle(issues)}
                      type={field.type ?? "text"}
                      value={draft[field.key] ?? ""}
                      disabled={!canEdit}
                      maxLength={field.key === "currency" ? 3 : undefined}
                      inputMode={
                        [
                          "subtotal",
                          "tax_amount",
                          "discount_amount",
                          "total_amount",
                        ].includes(field.key)
                          ? "decimal"
                          : undefined
                      }
                      onChange={(event) =>
                        updateHeader(
                          field.key,
                          field.key === "currency"
                            ? event.target.value.toUpperCase()
                            : event.target.value,
                        )
                      }
                      className="w-full h-10 rounded-xl border border-[#D0D5DD] bg-white px-3 text-[13.5px] text-[#101828] disabled:bg-[#F8FAFC] disabled:text-[#667085] focus:outline-none focus:border-[#1D63ED]"
                    />

                    <IssueHint issues={issues} />
                  </label>
                );
              })}
            </div>
          </section>

          {/* 2. LINE ITEMS & SAVE */}
          <section className="card-crisp p-6 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <SectionTitle
                eyebrow="ITEM DETAILS"
                title={uiText("Line items")}
              />

              <button
                type="button"
                className="df-btn !min-h-[34px] !px-3 !text-[12px]"
                disabled={!canEdit || draft.items.length >= 500}
                onClick={() => {
                  setDraft((current) => ({
                    ...current,
                    items: [...current.items, { ...EMPTY_ITEM }],
                  }));
                  setDirty(true);
                  setItemsStructureChanged(true);
                }}
              >
                {uiText("+ Add line item")}
              </button>
            </div>

            {itemsStructureChanged && (
              <p className="text-[12px] text-[#667085]">
                {uiText(
                  "Save the changed item list to recalculate row-specific validation highlights.",
                )}
              </p>
            )}

            <IssueHint
              issues={checks.issues.filter(
                (i) =>
                  i.field_key === "line_items" || i.field_key === "items",
              )}
            />

            <div className="space-y-3">
              {draft.items.map((item, index) => {
                const rowHighlighted =
                  !itemsStructureChanged &&
                  selectedEvidence?.currentRun &&
                  selectedEvidence.reviewRow === index;

                return (
                  <div
                    key={index}
                    className={`rounded-xl border p-4 space-y-3 ${
                      rowHighlighted
                        ? "field-pulse border-[#1D63ED] bg-[var(--df-selected-bg)]"
                        : "border-[#EAECF0] bg-[#F8FAFC]"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <strong className="text-[13px] font-bold text-[#101828]">
                        {uiText("Item ")}
                        {index + 1}
                      </strong>

                      <button
                        type="button"
                        className="df-btn df-btn--danger !min-h-[28px] !px-2.5 !text-[11.5px]"
                        disabled={!canEdit}
                        onClick={() => {
                          setDraft((current) => ({
                            ...current,
                            items: current.items.filter((_, i) => i !== index),
                          }));
                          setDirty(true);
                          setItemsStructureChanged(true);
                        }}
                      >
                        {uiText("Remove")}
                      </button>
                    </div>

                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                      {ITEM_FIELDS.map((field) => {
                        const issues = itemsStructureChanged
                          ? []
                          : fieldIssues(checks.issues, field, index);

                        const score = dirty
                          ? undefined
                          : (scores.get(`items[${index}].${field}`) ??
                            scores.get(`items.${index}.${field}`) ??
                            scores.get(`line_items[${index}].${field}`) ??
                            scores.get(`line_items.${index}.${field}`));

                        return (
                          <label key={field} className="block">
                            <span className="flex items-center justify-between gap-2 mb-1">
                              <span className="text-[12px] font-semibold text-[#344054]">
                                {ITEM_LABELS[field]}
                              </span>
                              <Confidence value={score} />
                            </span>

                            <input
                              dir="auto"
                              aria-label={`${ITEM_LABELS[field]} item ${index + 1}`}
                              aria-invalid={issues.some(
                                (i) => i.severity === "ERROR",
                              )}
                              style={issueStyle(issues)}
                              value={item[field] ?? ""}
                              disabled={!canEdit}
                              inputMode={
                                field === "description" ? "text" : "decimal"
                              }
                              onChange={(event) =>
                                updateItem(index, field, event.target.value)
                              }
                              className="w-full h-9 rounded-lg border border-[#D0D5DD] bg-white px-3 text-[13px] text-[#101828] disabled:bg-[#F2F4F7] focus:outline-none focus:border-[#1D63ED]"
                            />

                            <IssueHint issues={issues} />
                          </label>
                        );
                      })}
                    </div>
                  </div>
                );
              })}

              {!draft.items.length && (
                <div className="py-6 text-center text-[13px] text-[#667085] rounded-xl bg-[#F8FAFC] border border-[#EAECF0]">
                  {uiText("No line items available.")}
                </div>
              )}
            </div>

            <div className="pt-3 border-t border-[#EAECF0] space-y-3">
              <label className="block">
                <span className="block text-[12.5px] font-semibold text-[#344054] mb-1.5">
                  {uiText("Manual verification note (optional)")}
                </span>
                <textarea
                  rows={2}
                  value={note}
                  maxLength={500}
                  disabled={!canEdit}
                  onChange={(event) => setNote(event.target.value)}
                  placeholder={uiText(
                    "Describe the correction or confirm that you verified the data...",
                  )}
                  className="w-full rounded-xl border border-[#D0D5DD] bg-white p-3 text-[13px] text-[#101828] placeholder:text-[#98A2B3] focus:outline-none focus:border-[#1D63ED]"
                />
              </label>

              <div className="flex flex-wrap items-center justify-between gap-3">
                {alreadySaved ? (
                  <p className="text-[12px] font-medium text-emerald-700">
                    {uiText("Saved. Change a value to save again.")}
                  </p>
                ) : (
                  <span />
                )}

                <button
                  type="button"
                  className="df-btn df-btn--primary"
                  disabled={!canEdit || alreadySaved}
                  aria-busy={busy === "save"}
                  onClick={save}
                >
                  <V22Icon name="check" size={15} />
                  <span>
                    {busy === "save"
                      ? uiText("Saving...")
                      : alreadySaved
                        ? uiText("Saved")
                        : uiText("Save verified data")}
                  </span>
                </button>
              </div>
            </div>
          </section>

          {/* 3. EXTRACTION WARNINGS */}
          {!!document.extraction?.warnings.length && (
            <section className="card-crisp p-6 space-y-3">
              <SectionTitle
                eyebrow="AI OUTPUT"
                title={uiText("Extraction warnings")}
              />

              <div className="space-y-2.5">
                {document.extraction.warnings.map((warning, index) => (
                  <article
                    key={index}
                    className="rounded-xl border border-amber-200 bg-amber-50/50 p-3.5 text-[12.5px]"
                  >
                    <strong className="font-bold text-amber-900 block">
                      {statusLabel(warning.code)}
                    </strong>
                    <p className="text-amber-800 mt-0.5">{warning.message}</p>
                  </article>
                ))}
              </div>
            </section>
          )}

          {/* 4. FINANCIAL VALIDATION & DUPLICATE DECISIONS */}
          <section className="card-crisp p-6 space-y-4">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <SectionTitle
                eyebrow="FINANCIAL VALIDATION"
                title={uiText("Validation issues and duplicate decisions")}
              />

              <button
                type="button"
                className="df-btn !min-h-[34px] !px-3 !text-[12px]"
                disabled={blockActions || !!decisionNote.trim()}
                onClick={() =>
                  void execute("checks", () => workspaceApi.refreshChecks(id))
                }
              >
                <V22Icon name="refresh" size={14} />
                <span>{uiText("Run financial checks")}</span>
              </button>
            </div>

            <label className="block">
              <span className="block text-[12.5px] font-semibold text-[#344054] mb-1.5">
                {uiText("Decision note")}
              </span>
              <textarea
                value={decisionNote}
                maxLength={500}
                rows={2}
                disabled={locked || processing || !!busy}
                onChange={(event) => setDecisionNote(event.target.value)}
                className="w-full rounded-xl border border-[#D0D5DD] bg-white p-3 text-[13px] text-[#101828] focus:outline-none focus:border-[#1D63ED]"
              />
            </label>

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
                      <p className="text-[12px] font-semibold text-emerald-700">
                        {uiText("Acknowledged")}
                        {issue.note ? `: ${issue.note}` : ""}
                      </p>
                    ) : (
                      <div className="flex flex-wrap items-center gap-2">
                        {issue.field_key && (
                          <button
                            type="button"
                            className="df-btn !min-h-[34px] !px-3 !text-[12px]"
                            onClick={() => {
                              const clean = issue.field_key.replace(/^header\./, "");
                              setLocatedField(clean);
                              const target = window.document.getElementById(
                                `review-field-${clean}`,
                              );
                              if (
                                target &&
                                typeof target.scrollIntoView === "function"
                              ) {
                                target.scrollIntoView({
                                  behavior: "smooth",
                                  block: "center",
                                });
                              }
                            }}
                          >
                            {uiText("Locate field")}
                          </button>
                        )}
                        <button
                          type="button"
                          className="df-btn !min-h-[34px] !px-3 !text-[12px]"
                          disabled={blockActions}
                          onClick={() => acknowledge(issue.id, issue.severity)}
                        >
                          {uiText("Acknowledge")}
                        </button>
                      </div>
                    )}
                  </article>
                );
              })}

              {!checks.issues.length && (
                <p className="rounded-xl border border-[#EAECF0] bg-[#F8FAFC] p-3.5 text-[12.5px] text-[#667085]">
                  {uiText(
                    "No stored validation issues. Complete the document data and run checks before approval.",
                  )}
                </p>
              )}

              {checks.duplicates.map((flag) => (
                <article
                  key={flag.id}
                  className="rounded-xl border border-amber-200 bg-amber-50/30 p-4 space-y-3"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <strong className="text-[13.5px] font-bold text-[#101828]">
                      {uiText("Potential duplicate")}
                    </strong>
                    <StatusPill status={flag.resolution} />
                  </div>

                  <p className="text-[13px] font-semibold text-[#344054]">
                    {flag.matched_file_name}
                  </p>

                  <DuplicateIdentity id={flag.matched_document_id} />

                  <div className="flex flex-wrap items-center justify-between gap-2 text-[12.5px] text-[#475467]">
                    <p>{flag.basis.map(statusLabel).join(", ")}</p>
                    <Link
                      className="font-semibold text-[#1D63ED] hover:underline"
                      to={`/documents/${flag.matched_document_id}`}
                    >
                      {uiText("View matched document")}
                    </Link>
                  </div>

                  {canResolve && flag.resolution === "UNRESOLVED" && (
                    <div className="flex flex-wrap items-center gap-2 pt-1">
                      <button
                        type="button"
                        className="df-btn !min-h-[34px] !px-3 !text-[12px]"
                        disabled={blockActions}
                        onClick={() => resolveDuplicate(flag.id, "DISMISSED")}
                      >
                        {uiText("Dismiss")}
                      </button>

                      <button
                        type="button"
                        className="df-btn df-btn--danger !min-h-[34px] !px-3 !text-[12px]"
                        disabled={blockActions}
                        onClick={() => resolveDuplicate(flag.id, "CONFIRMED")}
                      >
                        {uiText("Confirm duplicate")}
                      </button>
                    </div>
                  )}

                  {flag.note && (
                    <p className="text-[12px] text-[#667085]">{flag.note}</p>
                  )}
                </article>
              ))}
            </div>
          </section>

          {/* 5. INVOICE–PO MATCHING */}
          {isInvoice && (
            <section className="card-crisp p-6 space-y-4">
              <SectionTitle
                eyebrow="INVOICE–PO MATCHING"
                title={uiText("Compare with a purchase order")}
              />

              {!locked && (
                <div className="flex flex-wrap items-end gap-3">
                  <label className="flex-1 min-w-[220px] block">
                    <span className="block text-[12.5px] font-semibold text-[#344054] mb-1.5">
                      {uiText("Purchase order from same supplier")}
                    </span>
                    <select
                      value={selectedPO}
                      disabled={processing || unsaved || !!busy}
                      onChange={(event) => setSelectedPO(event.target.value)}
                      className="w-full h-10 rounded-xl border border-[#D0D5DD] bg-white px-3 text-[13px] font-medium text-[#101828]"
                    >
                      <option value="">
                        {uiText("Select purchase order")}
                      </option>
                      {candidates.map((po) => (
                        <option key={po.document_id} value={po.document_id}>
                          {po.po_number ?? "Unknown PO"} —{" "}
                          {po.total_amount ?? "Unknown amount"}{" "}
                          {po.currency ?? ""}
                        </option>
                      ))}
                    </select>
                  </label>

                  <button
                    type="button"
                    className="df-btn df-btn--primary !min-h-[40px]"
                    disabled={!selectedPO || unsaved || processing || !!busy}
                    onClick={() =>
                      void execute("match", () =>
                        workflowApi.match(id, selectedPO, revision),
                      )
                    }
                  >
                    <V22Icon name="po-matching" size={15} />
                    <span>{uiText("Compare documents")}</span>
                  </button>
                </div>
              )}

              {!candidates.length && !locked && (
                <p className="text-[12.5px] text-[#667085]">
                  {uiText(
                    "No eligible purchase orders were found for the current saved supplier.",
                  )}
                </p>
              )}

              <div className="space-y-4">
                {matches.map((match) => (
                  <div key={match.id} className="space-y-2.5">
                    <ComparisonTable match={match} />

                    <div className="flex flex-wrap items-center gap-2">
                      <Link
                        className="df-btn !min-h-[34px] !px-3 !text-[12px]"
                        to={`/documents/${match.po_document_id}`}
                      >
                        {uiText("Open purchase order")}
                      </Link>

                      {!locked && (
                        <button
                          type="button"
                          className="df-btn df-btn--danger !min-h-[34px] !px-3 !text-[12px]"
                          disabled={processing || unsaved || !!busy}
                          onClick={() => {
                            if (
                              window.confirm("Remove this saved PO comparison?")
                            ) {
                              void execute("remove-match", () =>
                                workflowApi.removeMatch(id, match.id, revision),
                              );
                            }
                          }}
                        >
                          {uiText("Remove comparison")}
                        </button>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            </section>
          )}

          {/* 6. HUMAN REVIEW & APPROVAL */}
          <section className="card-crisp p-6 space-y-4">
            <SectionTitle
              eyebrow="HUMAN REVIEW"
              title={uiText("Review and approval")}
            />

            <p className="text-[12.5px] text-[#667085]">
              {uiText(
                "Required fields must be complete. Unacknowledged financial errors and unresolved duplicate flags prevent approval.",
              )}
            </p>

            {/* V22 Approval Readiness Checklist */}
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
              {[
                {
                  label: uiText("Required header metadata"),
                  ready: Boolean(
                    draft.number &&
                      draft.supplier_name &&
                      draft.business_date &&
                      draft.total_amount,
                  ),
                },
                {
                  label: uiText("Financial validation errors"),
                  ready: !checks.issues.some(
                    (i) => i.severity === "ERROR" && !i.acknowledged,
                  ),
                },
                {
                  label: uiText("Duplicate flag resolution"),
                  ready: !checks.duplicates.some(
                    (d) => d.resolution === "UNRESOLVED",
                  ),
                },
                {
                  label: uiText("Changes saved"),
                  ready: !unsaved,
                },
              ].map((item) => (
                <div
                  key={item.label}
                  className={`rounded-xl border px-3 py-2.5 flex items-center justify-between gap-2 text-[12px] ${
                    item.ready
                      ? "border-emerald-200 bg-emerald-50/50 text-emerald-800"
                      : "border-amber-200 bg-amber-50/50 text-amber-900"
                  }`}
                >
                  <span className="font-medium truncate">{item.label}</span>
                  <span className="font-bold shrink-0">
                    {item.ready ? `✓ ${uiText("Ready")}` : `• ${uiText("Pending")}`}
                  </span>
                </div>
              ))}
            </div>

            {unsaved && (
              <div className="rounded-xl border border-amber-200 bg-amber-50/70 px-4 py-2.5 text-[12.5px] text-amber-900">
                {uiText(
                  "Save your changes or clear unused notes before review or approval.",
                )}
              </div>
            )}

            {document.status !== "APPROVED" && (
              <div className="flex flex-wrap items-center gap-2.5">
                <button
                  type="button"
                  className="df-btn"
                  disabled={
                    document.status !== "PENDING_REVIEW" || unsaved || !!busy
                  }
                  onClick={() =>
                    void execute("review", () => workflowApi.review(id, revision))
                  }
                >
                  {uiText("Mark reviewed")}
                </button>

                {canApprove && (
                  <button
                    type="button"
                    className="df-btn df-btn--primary"
                    disabled={
                      !["PENDING_REVIEW", "REVIEWED"].includes(document.status) ||
                      unsaved ||
                      !!busy
                    }
                    aria-busy={busy === "approve"}
                    onClick={() => void approveNow()}
                  >
                    <V22Icon name="check" size={15} />
                    <span>
                      {busy === "approve"
                        ? uiText("Approving...")
                        : document.status === "PENDING_REVIEW"
                          ? uiText("Review and approve")
                          : uiText("Approve document")}
                    </span>
                  </button>
                )}
              </div>
            )}

            {!canApprove && document.status !== "APPROVED" && (
              <p className="text-[12.5px] text-[#667085]">
                {uiText(
                  "Your role does not have permission to approve documents.",
                )}
              </p>
            )}

            {document.status === "APPROVED" && (
              <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-[13px] font-semibold text-emerald-800">
                {uiText(
                  "Document approved successfully. It is now available for export.",
                )}
              </div>
            )}

            {error && (
              <p className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-[13px] font-medium text-rose-800">
                {error}
              </p>
            )}
          </section>
        </div>
      </div>
    </div>
  );
}

export default function DocumentReviewPage() {
  const uiText = useUiText();
  const { id = "" } = useParams<{ id: string }>();

  const load = useCallback(
    async (signal: AbortSignal): Promise<WorkspaceData> => {
      if (!id) {
        throw new Error("Document ID is missing.");
      }

      const [document, status, checks] = await Promise.all([
        workspaceApi.get(id, signal),
        workflowApi.status(id, signal),
        workspaceApi.checks(id, signal),
      ]);

      const [candidates, matches] =
        document.document_type === "INVOICE"
          ? await Promise.all([
              workflowApi.candidates(id, signal),
              workflowApi.matches(id, signal),
            ])
          : [[], []];

      return {
        document,
        status,
        checks,
        candidates,
        matches,
      };
    },
    [id],
  );

  const resource = useWorkspaceResource(load);

  return (
    <AriesWorkspace
      active="documents"
      title={uiText("AI Processing & Review")}
      description={uiText(
        "Verify extraction, compare purchase orders and approve documents.",
      )}
      action={
        <Link className="df-btn" to={`/documents/${id}`}>
          <V22Icon name="chevron-left" size={15} className="rtl:rotate-180" />
          <span className="sr-only sm:not-sr-only">{uiText("Back to document")}</span>
        </Link>
      }
    >
      <ResourceMessage loading={resource.loading} error={resource.error}>
        {resource.data && (
          <ReviewWorkspace
            key={`${resource.data.document.document_id}:${resource.data.document.updated_at}`}
            value={resource.data}
            refresh={resource.refresh}
          />
        )}
      </ResourceMessage>

      {resource.error && (
        <div className="mt-4">
          <button type="button" className="df-btn" onClick={resource.refresh}>
            {uiText("Retry")}
          </button>
        </div>
      )}
    </AriesWorkspace>
  );
}
