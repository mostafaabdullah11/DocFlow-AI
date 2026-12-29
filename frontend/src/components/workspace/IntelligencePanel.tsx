import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { useUiText } from "../../context/LanguageContext";
import { useAuth } from "../../context/AuthContext";
import { apiRequest, isApiClientError } from "../../services/api";
import { workspaceApi, errorMessage } from "../../services/workspaceService";
import { useWorkspaceResource } from "./WorkspaceUI";
import {
  SeverityBadge,
  TonedIcon,
  V22Accordion,
  V22Icon,
  V22MeterBar,
} from "../ui";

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
  SAME_SUPPLIER_AND_NUMBER: "Same supplier and invoice number",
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
  if (value === null || value === undefined || value === "") {
    return "—";
  }
  return typeof value === "object" ? JSON.stringify(value) : String(value);
}

function percentage(value: unknown): number | null {
  if (value === null || value === undefined || value === "") {
    return null;
  }
  const n = Number(value);
  return Number.isFinite(n) && n >= 0 && n <= 1 ? Math.round(n * 100) : null;
}

function money(
  value: Money | undefined,
  currency: string | null | undefined,
) {
  return value == null ? "—" : `${value}${currency ? ` ${currency}` : ""}`;
}

function Pill({ value }: { value: string }) {
  return <SeverityBadge severity={value} />;
}

function ScoreBar({
  label,
  value,
  invertRisk = false,
}: {
  label: string;
  value: unknown;
  invertRisk?: boolean;
}) {
  const score = percentage(value);
  const tone =
    score === null
      ? "slate"
      : invertRisk
        ? score >= 70
          ? "red"
          : score >= 40
            ? "amber"
            : "green"
        : score >= 80
          ? "blue"
          : score >= 50
            ? "amber"
            : "red";

  return (
    <div className="space-y-1.5">
      <div className="flex items-center justify-between text-[12px]">
        <span className="text-[#475467] font-medium">{label}</span>
        <strong className="font-bold text-[#101828] tabular-nums">
          {score === null ? "Not scored" : `${score}%`}
        </strong>
      </div>

      {score !== null && (
        <V22MeterBar value={score} max={100} label={label} tone={tone} />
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
    <V22Accordion title={label ?? "Details"} className="text-[12px]">
      <pre
        dir="auto"
        className="overflow-auto max-h-48 text-[11.5px] font-mono text-[#475467] whitespace-pre-wrap"
      >
        {JSON.stringify(value, null, 2)}
      </pre>
    </V22Accordion>
  );
}

function DocumentPreview({ id, title }: { id: string; title: string }) {
  const uiText = useUiText();
  const [url, setUrl] = useState("");

  const load = useCallback(
    (signal: AbortSignal) => workspaceApi.preview(id, 1, signal),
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
    <div className="rounded-xl border border-[#EAECF0] bg-[#F8FAFC] p-3 space-y-2">
      <strong dir="auto" className="text-[12.5px] font-bold text-[#101828] block truncate">
        {title}
      </strong>

      {resource.loading && (
        <p role="status" className="text-[12px] text-[#667085]">
          Loading preview…
        </p>
      )}

      {resource.error && (
        <p role="alert" className="text-[12px] text-rose-700 flex items-center gap-2">
          <span>Preview unavailable.</span>
          <button
            type="button"
            className="font-semibold underline"
            onClick={resource.refresh}
          >
            {uiText("Retry")}
          </button>
        </p>
      )}

      {url && (
        <img
          src={url}
          alt={`${title}, first page`}
          className="w-full h-auto rounded-lg border border-[#EAECF0]"
        />
      )}

      <Link
        className="inline-flex items-center gap-1 text-[12px] font-semibold text-[#1D63ED] hover:underline"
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
    <div className="space-y-3 pt-2">
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
        <DocumentPreview id={id} title="Current invoice" />
        <DocumentPreview
          id={flag.matched_document_id}
          title={flag.matched_file_name}
        />
      </div>

      <div className="overflow-x-auto rounded-xl border border-[#EAECF0]">
        <table className="w-full border-collapse text-start text-[12.5px]">
          <thead className="bg-[#F8FAFC] border-b border-[#EAECF0] text-[#667085] uppercase text-[11px]">
            <tr>
              <th scope="col" className="py-2 px-3 text-start">
                {uiText("Field")}
              </th>
              <th scope="col" className="py-2 px-3 text-start">
                Current
              </th>
              <th scope="col" className="py-2 px-3 text-start">
                Candidate
              </th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[#F2F4F7]">
            {fields.map(([name, left, right]) => {
              const same =
                left != null &&
                right != null &&
                left !== "—" &&
                String(left).trim() === String(right).trim();

              return (
                <tr key={name} className={same ? "bg-amber-50/60" : ""}>
                  <th scope="row" className="py-2 px-3 text-start font-semibold text-[#344054]">
                    {name}
                  </th>
                  <td dir="auto" className="py-2 px-3 text-[#101828]">
                    {display(left)}
                  </td>
                  <td dir="auto" className="py-2 px-3 text-[#101828]">
                    {display(right)}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      <p className="text-[11.5px] text-[#667085]">
        Highlighted values are equal as displayed. AI similarity may also use
        normalized text.
      </p>
    </div>
  );
}

function ReviewerNote({ note }: { note: string | null }) {
  if (!note) return null;

  return (
    <div className="rounded-lg bg-[#F8FAFC] border border-[#EAECF0] p-2.5 text-[12px]">
      <strong className="font-semibold text-[#101828] block">
        Reviewer note
      </strong>
      <p dir="auto" className="text-[#475467] mt-0.5">
        {note}
      </p>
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
      title: status === "RESOLVED" ? "Resolve anomaly" : "Dismiss anomaly",
      description: "Record your review decision and supporting reason.",
      endpoint: `/anomalies/${encodeURIComponent(flag.id)}/resolve`,
      body: { revision, status },
      noteRequired: true,
    });
  }

  return (
    <article className="rounded-xl border border-[#EAECF0] bg-white p-4 space-y-3">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <small className="text-[11px] font-bold uppercase tracking-wider text-[#667085]">
            {flag.code}
          </small>
          <h4 className="text-[14px] font-bold text-[#101828]">
            {anomalyNames[flag.code] ?? flag.code}
          </h4>
        </div>

        <div className="flex items-center gap-1.5">
          <Pill value={flag.severity} />
          <Pill value={flag.status} />
        </div>
      </div>

      <p dir="auto" className="text-[13px] text-[#475467]">
        {flag.explanation}
      </p>

      <JsonDetails value={flag.evidence} />
      <ReviewerNote note={flag.resolution_note} />

      {flag.status === "OPEN" && (
        <div className="flex flex-wrap items-center gap-2 pt-1">
          <button
            type="button"
            className="df-btn df-btn--primary !min-h-[34px] !px-3 !text-[12px]"
            disabled={disabled}
            onClick={() => decide("RESOLVED")}
          >
            Resolve
          </button>

          <button
            type="button"
            className="df-btn !min-h-[34px] !px-3 !text-[12px]"
            disabled={disabled}
            onClick={() => decide("DISMISSED")}
          >
            {uiText("Dismiss")}
          </button>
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
      title: resolution === "CONFIRMED" ? "Confirm duplicate" : "Not a duplicate",
      description: "Verify both documents and record a supporting reason.",
      endpoint: `/duplicate-flags/${encodeURIComponent(flag.id)}/resolve`,
      body: { resolution },
      noteRequired: true,
    });
  }

  return (
    <article className="rounded-xl border border-[#EAECF0] bg-white p-4 space-y-3">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h4 dir="auto" className="text-[14px] font-bold text-[#101828]">
            {flag.matched_file_name}
          </h4>
          <p className="text-[12px] text-[#667085]">
            {basisNames[flag.basis] ?? flag.basis}
          </p>
        </div>

        <Pill value={flag.resolution} />
      </div>

      <ScoreBar label="Duplicate similarity" value={flag.similarity_score} />

      <p className="text-[12px] text-[#667085]">
        Candidate status: {flag.matched_document_status}
      </p>

      <JsonDetails label="Match explanation" value={flag.explanation} />

      <button
        type="button"
        className="df-btn !min-h-[34px] !px-3 !text-[12px]"
        aria-expanded={compare}
        onClick={() => setCompare((v) => !v)}
      >
        {compare ? "Hide comparison" : uiText("Compare documents")}
      </button>

      {compare && (
        <DuplicateComparison id={id} invoice={invoice} flag={flag} />
      )}

      <ReviewerNote note={flag.resolution_note} />

      {flag.resolution === "UNRESOLVED" && (
        <div className="flex flex-wrap items-center gap-2 pt-1">
          <button
            type="button"
            className="df-btn df-btn--danger !min-h-[34px] !px-3 !text-[12px]"
            disabled={disabled}
            onClick={() => decide("CONFIRMED")}
          >
            {uiText("Confirm duplicate")}
          </button>

          <button
            type="button"
            className="df-btn !min-h-[34px] !px-3 !text-[12px]"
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

function LineAlignment({ links }: { links: LineLink[] }) {
  const uiText = useUiText();

  if (!links.length) {
    return (
      <p className="text-[12px] text-[#667085]">
        No line alignment proposals available.
      </p>
    );
  }

  return (
    <V22Accordion title={uiText("Proposed line alignment")} className="text-[12px]">
      <p className="text-[#667085]">
        These are AI proposals, not financial postings.
      </p>

      <div className="mt-2 overflow-x-auto rounded-lg border border-[#EAECF0]">
        <table className="w-full border-collapse text-start">
          <thead className="bg-[#F8FAFC] border-b border-[#EAECF0] text-[11px] uppercase text-[#667085]">
            <tr>
              <th scope="col" className="py-2 px-3 text-start">
                Invoice line
              </th>
              <th scope="col" className="py-2 px-3 text-start">
                PO lines
              </th>
              <th scope="col" className="py-2 px-3 text-start">
                Unallocated
              </th>
            </tr>
          </thead>

          <tbody className="divide-y divide-[#F2F4F7]">
            {links.map((line) => (
              <tr
                key={line.invoice_line}
                className={
                  Number(line.unallocated_quantity) > 0 ? "bg-amber-50/50" : ""
                }
              >
                <td className="py-2 px-3 tabular-nums">
                  {line.invoice_line + 1}
                </td>
                <td className="py-2 px-3">
                  {line.allocations.map((a, index) => (
                    <div key={index}>
                      Line {a.po_line + 1} · Qty {a.quantity} ·{" "}
                      {percentage(a.similarity) ?? "—"}%
                    </div>
                  ))}
                  {!line.allocations.length && "—"}
                </td>
                <td className="py-2 px-3 tabular-nums">
                  {line.unallocated_quantity}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </V22Accordion>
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
      endpoint: `/po-suggestions/${encodeURIComponent(suggestion.id)}/${action}`,
      body: { revision },
      noteRequired: false,
    });
  }

  return (
    <article className="rounded-xl border border-[#EAECF0] bg-white p-4 space-y-3">
      <div className="flex items-start justify-between gap-2">
        <div>
          <small className="text-[11px] font-bold uppercase tracking-wider text-[#667085]">
            Rank #{suggestion.rank}
          </small>
          <h4 dir="auto" className="text-[14px] font-bold text-[#101828]">
            {detail.po_number ?? "Purchase order"}
          </h4>
          <p dir="auto" className="text-[12px] text-[#667085]">
            {detail.po_supplier ?? "Unknown supplier"}
          </p>
        </div>

        <div className="px-2.5 py-1 rounded-lg bg-blue-50 text-[#1D63ED] border border-blue-200 text-[13px] font-extrabold tabular-nums">
          {percentage(suggestion.score) === null
            ? "—"
            : `${percentage(suggestion.score)}%`}
        </div>
      </div>

      <p className="text-[12.5px] text-[#475467]">
        PO total:{" "}
        <strong className="font-bold text-[#101828] tabular-nums">
          {money(detail.po_total, detail.po_currency)}
        </strong>
      </p>

      <ScoreBar
        label="Calibrated matching confidence"
        value={suggestion.score}
      />

      {Object.entries(detail.breakdown ?? {}).map(([key, value]) => (
        <ScoreBar
          key={key}
          label={componentNames[key] ?? key.replaceAll("_", " ")}
          value={value}
        />
      ))}

      {suggestion.stale && (
        <p className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-[12px] font-medium text-amber-800">
          Outdated suggestion. Run analysis again.
        </p>
      )}

      {conflicts.length > 0 && (
        <div className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-[12px] text-amber-800">
          <strong className="font-semibold block">Conflicting evidence</strong>
          <ul className="ps-4 list-disc mt-1">
            {conflicts.map((conflict, index) => (
              <li key={index}>{conflict.replaceAll("_", " ")}</li>
            ))}
          </ul>
        </div>
      )}

      {suggestion.comparison_exists && (
        <p className="rounded-lg bg-[#F8FAFC] border border-[#EAECF0] px-3 py-2 text-[12px] text-[#475467]">
          A comparison already exists for this pair.
        </p>
      )}

      <LineAlignment links={detail.proposed_line_links ?? []} />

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

      <div className="flex flex-wrap items-center gap-2 pt-1">
        <button
          type="button"
          className="df-btn df-btn--primary !min-h-[34px] !px-3 !text-[12px]"
          disabled={disabled || suggestion.stale || conflicts.length > 0}
          onClick={() => decide("accept")}
        >
          Accept suggestion
        </button>

        <button
          type="button"
          className="df-btn !min-h-[34px] !px-3 !text-[12px]"
          disabled={disabled}
          onClick={() => decide("dismiss")}
        >
          {uiText("Dismiss")}
        </button>

        <Link
          className="df-btn !min-h-[34px] !px-3 !text-[12px]"
          to={`/documents/${encodeURIComponent(suggestion.po_document_id)}`}
        >
          View PO
        </Link>
      </div>
    </article>
  );
}

function IntelligenceWorkspace({ id }: { id: string }) {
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
  const [decision, setDecision] = useState<Decision | null>(null);
  const [tab, setTab] = useState<"risk" | "duplicates" | "matching">("risk");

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

  async function mutate(endpoint: string, body: Record<string, unknown>) {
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
        setError("Document or suggestion changed. Review the refreshed data.");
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
    if (
      !window.confirm(
        "Run analysis on the saved document? Save any pending edits first.",
      )
    )
      return;

    void mutate(`/documents/${encodeURIComponent(id)}/intelligence/refresh`, {
      revision: data.revision,
    });
  }

  return (
    <section className="card-crisp p-5 space-y-4" aria-label="AI Intelligence">
      <header className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex items-center gap-3">
          <TonedIcon name="sparkles" tone="purple" />
          <div>
            <h3 className="text-[15px] font-bold text-[#101828]">
              AI Intelligence
            </h3>
            <p className="text-[12px] text-[#667085]">
              Risk, duplicates and PO insights
            </p>
          </div>
        </div>

        <button
          type="button"
          className="df-btn df-btn--primary !min-h-[34px] !px-3 !text-[12px]"
          disabled={disabled}
          onClick={runAnalysis}
        >
          <V22Icon name="sparkles" size={14} />
          <span>{busy ? "Working…" : "Run analysis"}</span>
        </button>
      </header>

      <p className="text-[12px] text-[#667085]">
        Analysis uses saved document data. Risk signals are not proof of fraud.
      </p>

      {resource.loading && (
        <p role="status" className="text-[12.5px] text-[#667085]">
          Loading intelligence…
        </p>
      )}

      {resource.error && (
        <p
          role="alert"
          className="rounded-xl border border-amber-200 bg-amber-50 px-3.5 py-2.5 text-[12.5px] text-amber-900 flex items-center justify-between gap-2"
        >
          <span>{resource.error}</span>
          <button
            type="button"
            className="font-semibold underline"
            onClick={resource.refresh}
          >
            {uiText("Retry")}
          </button>
        </p>
      )}

      {error && (
        <p
          role="alert"
          className="rounded-xl border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-[12.5px] text-rose-800"
        >
          {error}
        </p>
      )}

      {notice && (
        <p
          role="status"
          className="rounded-xl border border-emerald-200 bg-emerald-50 px-3.5 py-2.5 text-[12.5px] text-emerald-800"
        >
          {notice}
        </p>
      )}

      {data && (
        <>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <div className="rounded-xl bg-[#F8FAFC] border border-[#EAECF0] p-3.5 space-y-2">
              <span className="text-[11.5px] font-semibold text-[#667085] block">
                Stored risk score
              </span>
              <strong className="text-[20px] font-extrabold text-[#101828] tabular-nums block">
                {data.risk_score ?? "—"}
                <small className="text-[12px] font-medium text-[#667085]">
                  {" "}
                  / 100
                </small>
              </strong>
              <ScoreBar
                label="Risk points"
                value={data.risk_score == null ? null : data.risk_score / 100}
                invertRisk
              />
              {data.risk_level && <Pill value={data.risk_level} />}
            </div>

            <div className="rounded-xl bg-[#F8FAFC] border border-[#EAECF0] p-3.5">
              <span className="text-[11.5px] font-semibold text-[#667085] block">
                Open anomalies
              </span>
              <strong className="mt-1 block text-[22px] font-extrabold text-[#101828] tabular-nums">
                {data.anomalies.filter((a) => a.status === "OPEN").length}
              </strong>
            </div>

            <div className="rounded-xl bg-[#F8FAFC] border border-[#EAECF0] p-3.5">
              <span className="text-[11.5px] font-semibold text-[#667085] block">
                Unresolved duplicates
              </span>
              <strong className="mt-1 block text-[22px] font-extrabold text-[#101828] tabular-nums">
                {
                  data.duplicates.filter((d) => d.resolution === "UNRESOLVED")
                    .length
                }
              </strong>
            </div>
          </div>

          {["HIGH", "CRITICAL"].includes(data.risk_level ?? "") && (
            <div className="rounded-xl border border-amber-200 bg-amber-50 p-3.5 text-[12.5px] text-amber-900">
              <strong className="font-bold block">High-risk document</strong>
              <p className="mt-0.5 text-amber-800">
                Escalate to an authorized reviewer. This panel alone does not
                enforce the approval policy.
              </p>
            </div>
          )}

          <nav
            className="df-upload-switch w-full !grid !grid-cols-3"
            aria-label="Intelligence sections"
          >
            {(
              [
                ["risk", "Risk signals", data.anomalies.length],
                ["duplicates", "Duplicates", data.duplicates.length],
                ["matching", "PO matching", data.suggestions.length],
              ] as const
            ).map(([key, label, count]) => (
              <button
                key={key}
                type="button"
                aria-label={label}
                className="df-upload-option"
                aria-pressed={tab === key}
                onClick={() => setTab(key)}
              >
                <span>{label}</span>
                {count > 0 && (
                  <span
                    aria-hidden="true"
                    className={`px-1.5 py-0.2 rounded-full text-[10.5px] font-bold tabular-nums ${
                      tab === key
                        ? "bg-white/20 text-white"
                        : "bg-white/80 text-[#344054]"
                    }`}
                  >
                    {count}
                  </span>
                )}
              </button>
            ))}
          </nav>

          <div className="space-y-3">
            {tab === "risk" && (
              <>
                {!data.anomalies.length && (
                  <p className="py-6 text-center text-[12.5px] text-[#667085]">
                    No stored anomaly signals.
                  </p>
                )}

                {data.anomalies.map((flag) => (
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
                  <p className="py-6 text-center text-[12.5px] text-[#667085]">
                    No stored duplicate candidates.
                  </p>
                )}

                {data.duplicates.map((flag) => (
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
                  <p className="py-6 text-center text-[12.5px] text-[#667085]">
                    No active PO suggestions.
                  </p>
                )}

                {data.suggestions.map((suggestion) => (
                  <SuggestionCard
                    key={suggestion.id}
                    suggestion={suggestion}
                    revision={data.revision}
                    disabled={disabled}
                    onDecision={openDecision}
                  />
                ))}

                <p className="text-[11.5px] text-[#667085]">
                  Manual matching remains available in the review workspace.
                </p>
              </>
            )}
          </div>
        </>
      )}

      {decision && (
        <form
          className="rounded-xl border border-[var(--df-selected-border)] bg-[var(--df-selected-bg)] p-4 space-y-3"
          aria-label={decision.title}
          onSubmit={(event) => {
            event.preventDefault();
            if (decision.noteRequired && !note.trim()) return;

            void mutate(decision.endpoint, {
              ...decision.body,
              ...(decision.noteRequired ? { note: note.trim() } : {}),
            });
          }}
        >
          <div>
            <h4 className="text-[14px] font-bold text-[#101828]">
              {decision.title}
            </h4>
            <p className="text-[12.5px] text-[#475467] mt-0.5">
              {decision.description}
            </p>
          </div>

          {decision.noteRequired && (
            <label className="block text-[12.5px] font-semibold text-[#344054]">
              Resolution note
              <textarea
                dir="auto"
                required
                rows={3}
                maxLength={500}
                value={note}
                onChange={(e) => setNote(e.target.value)}
                className="mt-1 w-full rounded-xl border border-[#D0D5DD] bg-white p-2.5 text-[13px] text-[#101828]"
              />
            </label>
          )}

          <div className="flex flex-wrap items-center gap-2">
            <button
              type="submit"
              className="df-btn df-btn--primary !min-h-[34px]"
              disabled={disabled || (decision.noteRequired && !note.trim())}
            >
              Confirm decision
            </button>

            <button
              type="button"
              className="df-btn !min-h-[34px]"
              disabled={busy}
              onClick={() => setDecision(null)}
            >
              {uiText("Cancel")}
            </button>
          </div>
        </form>
      )}
    </section>
  );
}

export default function IntelligencePanel({ id }: { id: string }) {
  const { user } = useAuth();

  if (!user || !["OWNER", "ADMIN", "MANAGER"].includes(user.role)) {
    return (
      <p
        className="card-crisp p-4 text-[12.5px] text-[#667085]"
        role="status"
      >
        Company-wide intelligence review requires Manager, Admin or Owner
        permission.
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
