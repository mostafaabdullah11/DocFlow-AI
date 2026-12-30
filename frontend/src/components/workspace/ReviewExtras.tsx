import { useCallback, useMemo, useState } from "react";
import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { useUiText } from "../../context/LanguageContext";
import LiveDocumentActivity from "./LiveDocumentActivity";
import { useWorkspaceResource } from "./WorkspaceUI";
import { workspaceApi, isLiveWorkspace } from "../../services/workspaceService";
import type { ValidationIssue } from "../../services/workspaceService";
import { TonedIcon, V22Icon } from "../ui";

export function fieldIssues(
  issues: ValidationIssue[],
  field: string,
  index?: number,
): ValidationIssue[] {
  return issues.filter((issue) => {
    const key = issue.field_key.replace(/^header\./, "");

    if (index === undefined) {
      return (
        key === field ||
        ((field === "invoice_number" || field === "po_number") &&
          key === "number") ||
        ((field === "invoice_date" || field === "order_date") && key === "date")
      );
    }

    const match = /^(?:items|line_items)(?:\[(\d+)\]|\.(\d+))(?:\.(.+))?$/.exec(
      key,
    );

    if (match) {
      return (
        Number(match[1] ?? match[2]) === index &&
        (!match[3] || match[3] === field)
      );
    }

    return (
      issue.line_no === index + 1 &&
      (!key ||
        key === "document" ||
        key === "line_items" ||
        key === "items" ||
        key === field)
    );
  });
}

export function issueStyle(issues: ValidationIssue[]) {
  return issues.length
    ? {
        borderColor: issues.some((i) => i.severity === "ERROR")
          ? "#F04438"
          : "#F59E0B",
        boxShadow: issues.some((i) => i.severity === "ERROR")
          ? "0 0 0 2px rgba(240, 68, 56, 0.16)"
          : "0 0 0 2px rgba(245, 158, 11, 0.16)",
      }
    : undefined;
}

export function IssueHint({ issues }: { issues: ValidationIssue[] }) {
  if (!issues.length) {
    return null;
  }

  const hasError = issues.some((i) => i.severity === "ERROR");

  return (
    <span
      className={`mt-1 block text-[11.5px] font-medium ${
        hasError ? "text-rose-700" : "text-amber-700"
      }`}
    >
      {issues.map((issue) => (
        <small key={issue.id} className="block">
          {issue.severity}: {issue.message}
          {issue.acknowledged ? " (acknowledged)" : ""}
        </small>
      ))}
    </span>
  );
}

export function OcrTextPanel({
  id,
  revision,
  status,
  documentType,
}: {
  id: string;
  revision: string;
  status?: string;
  documentType?: string;
}) {
  const uiText = useUiText();
  const isApproved = status === "APPROVED";

  return (
    <div className="space-y-4">
      {isLiveWorkspace && (
        <section className="card-crisp p-5 space-y-3">
          <div className="flex items-start justify-between gap-3">
            <div>
              <span className="text-[10.5px] font-bold uppercase tracking-wider text-[#1D63ED]">
                HUMAN AUTHORIZATION
              </span>
              <h3 className="text-[15px] font-bold text-[#101828] mt-0.5">
                {uiText(isApproved ? "Approval history" : "Approval workflow")}
              </h3>
            </div>
            <TonedIcon name="approval-queue" tone={isApproved ? "green" : "blue"} />
          </div>

          <p className="text-[12.5px] text-[#667085]">
            {uiText(
              isApproved
                ? "Review completed approval steps and audit records."
                : "Review approval requirements, completed steps, risk restrictions and rejection reasons before authorizing this document.",
            )}
          </p>

          {!isApproved && (
            <p className="text-[12px] text-[#667085]">
              {uiText(
                "Save any pending corrections before opening the approval workspace.",
              )}
            </p>
          )}

          <Link
            className={`df-btn ${isApproved ? "" : "df-btn--primary"} !min-h-[36px]`}
            to={`/documents?approval=${encodeURIComponent(id)}`}
          >
            <V22Icon name="approval-queue" size={15} />
            <span>
              {uiText(
                isApproved
                  ? documentType === "PO"
                    ? "Approval history & canonical PO"
                    : "View approval history"
                  : "Open approval workflow",
              )}
            </span>
          </Link>
        </section>
      )}

      <OcrTextContent key={`${id}:${revision}`} id={id} />

      {isLiveWorkspace && <LiveDocumentActivity key={id} id={id} />}
    </div>
  );
}

function highlightOcrText(text: string, query: string): { nodes: ReactNode; count: number } {
  const q = query.trim();
  if (!q) {
    return { nodes: text, count: 0 };
  }
  const escaped = q.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  const regex = new RegExp(`(${escaped})`, "gi");
  const parts = text.split(regex);
  if (parts.length <= 1) {
    return { nodes: text, count: 0 };
  }
  let count = 0;
  const nodes = parts.map((part, idx) => {
    if (idx % 2 === 1) {
      count++;
      return <mark key={idx}>{part}</mark>;
    }
    return part;
  });
  return { nodes, count };
}

function OcrTextContent({ id }: { id: string }) {
  const uiText = useUiText();
  const [ocrSearch, setOcrSearch] = useState("");
  const [copied, setCopied] = useState(false);

  const load = useCallback(
    (signal: AbortSignal) => workspaceApi.ocrText(id, signal),
    [id],
  );

  const resource = useWorkspaceResource(load);
  const rawText = resource.data?.text ?? "";

  const highlighted = useMemo(
    () => highlightOcrText(rawText, ocrSearch),
    [rawText, ocrSearch],
  );

  async function copyText() {
    if (!rawText.trim() || !navigator.clipboard) return;
    try {
      await navigator.clipboard.writeText(rawText);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1800);
    } catch {
      // Clipboard may be restricted in non-secure contexts
    }
  }

  return (
    <section className="card-crisp df-ocr-panel">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <span className="text-[10.5px] font-bold uppercase tracking-wider text-[#1D63ED]">
            AI OUTPUT
          </span>
          <h3 className="text-[15px] font-bold text-[#101828] mt-0.5">
            OCR / extracted text
          </h3>
          <p className="text-[12px] text-[#667085] mt-0.5">
            Read-only source text from the latest extraction, including embedded
            PDF text when available.
          </p>
        </div>
        <div className="flex items-center gap-2">
          {rawText.trim() && (
            <button
              type="button"
              onClick={() => void copyText()}
              className="df-btn !min-h-[32px] !px-2.5 !text-[11.5px]"
            >
              <V22Icon name={copied ? "check" : "copy"} size={13} />
              <span>{copied ? uiText("Copied") : uiText("Copy text")}</span>
            </button>
          )}
          <TonedIcon name="library" tone="slate" />
        </div>
      </div>

      {resource.loading ? (
        <p role="status" className="text-[12.5px] text-[#667085]">
          Loading extracted text...
        </p>
      ) : resource.error ? (
        <div className="space-y-2.5">
          <p
            className="rounded-xl border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-[12.5px] font-medium text-rose-800"
            role="alert"
          >
            {resource.error}
          </p>

          <button
            type="button"
            className="df-btn !min-h-[34px] !text-[12px]"
            onClick={resource.refresh}
          >
            Retry text
          </button>
        </div>
      ) : rawText.trim() ? (
        <>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <label className="relative flex-1 min-w-[180px]">
              <span className="absolute inset-y-0 start-2.5 flex items-center text-[#98A2B3] pointer-events-none">
                <V22Icon name="search" size={14} />
              </span>
              <input
                type="search"
                aria-label={uiText("Search OCR text")}
                placeholder={uiText("Search OCR text...")}
                value={ocrSearch}
                onChange={(e) => setOcrSearch(e.target.value)}
                className="w-full h-8 rounded-lg border border-[#D0D5DD] bg-white ps-8 pe-3 text-[12px] text-[#101828] placeholder:text-[#98A2B3] focus:outline-none focus:border-[#1D63ED]"
              />
            </label>
            <span className="inline-flex items-center gap-1 text-[11px] font-semibold text-[#667085] px-2 py-1 rounded-md bg-[#F8FAFC] border border-[#EAECF0]">
              <V22Icon name="lock" size={12} />
              <span>
                {ocrSearch.trim()
                  ? `${highlighted.count} ${uiText("matches")}`
                  : uiText("Read-only")}
              </span>
            </span>
          </div>

          <div className="df-ocr-paper">
            <pre
              tabIndex={0}
              dir="auto"
              aria-label="Extracted document text"
              className="df-ocr-pre"
            >
              {highlighted.nodes}
            </pre>
          </div>
        </>
      ) : (
        <p className="text-[12.5px] text-[#667085]">
          No extracted text is stored for this document.
        </p>
      )}
    </section>
  );
}

export function DuplicateIdentity({ id }: { id: string }) {
  const load = useCallback(
    (signal: AbortSignal) => workspaceApi.get(id, signal),
    [id],
  );

  const resource = useWorkspaceResource(load);

  if (resource.loading) {
    return (
      <p className="text-[12px] text-[#667085]">
        Loading matched invoice details...
      </p>
    );
  }

  if (resource.error) {
    return (
      <div className="flex flex-wrap items-center gap-2 text-[12px] text-[#667085]">
        <span>Matched invoice details unavailable.</span>
        <button
          type="button"
          className="df-btn !min-h-[28px] !px-2.5 !text-[11.5px]"
          onClick={resource.refresh}
        >
          Retry details
        </button>
      </div>
    );
  }

  const invoice = resource.data?.extraction?.invoice;

  return (
    <dl className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 rounded-lg bg-[#F8FAFC] border border-[#EAECF0] p-3 text-[12px]">
      <div>
        <dt className="text-[#667085] font-medium">Matched invoice number</dt>
        <dd className="font-semibold text-[#101828] mt-0.5">
          {invoice?.invoice_number || "Not available"}
        </dd>
      </div>

      <div>
        <dt className="text-[#667085] font-medium">Matched supplier</dt>
        <dd dir="auto" className="font-semibold text-[#101828] mt-0.5">
          {invoice?.supplier_name || "Not available"}
        </dd>
      </div>
    </dl>
  );
}
