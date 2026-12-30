import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import AriesWorkspace from "../components/layout/AriesWorkspace";
import { TonedIcon, V22Icon } from "../components/ui";
import { useUiText } from "../context/LanguageContext";
import { fetchStoredDocuments } from "../services/liveDocumentService";
import type {
  DocumentListResponse,
  DocumentStatus,
  DocumentType,
} from "../types/documents";

const STATES: DocumentStatus[] = [
  "UPLOADED",
  "PROCESSING",
  "PENDING_REVIEW",
  "REVIEWED",
  "APPROVED",
  "DUPLICATE",
];

const PAGE_SIZE = 5;

function dateLabel(value: string) {
  const date = new Date(value);
  return Number.isNaN(date.getTime())
    ? "Unknown"
    : date.toLocaleDateString("en-US");
}

function sizeLabel(n: number) {
  return n < 1048576
    ? `${(n / 1024).toFixed(1)} KB`
    : `${(n / 1048576).toFixed(2)} MB`;
}

function statusLabel(value: string) {
  return value
    .replaceAll("_", " ")
    .toLowerCase()
    .replace(/^./, (a) => a.toUpperCase());
}

function statusPillClasses(status: string): { pill: string; dot: string } {
  const s = status.toUpperCase();
  if (s === "APPROVED") {
    return {
      pill: "bg-emerald-50 text-emerald-700 border-emerald-200",
      dot: "bg-emerald-500",
    };
  }
  if (s === "PENDING_REVIEW") {
    return {
      pill: "bg-amber-50 text-amber-700 border-amber-200",
      dot: "bg-amber-500",
    };
  }
  if (s === "PROCESSING") {
    return {
      pill: "bg-sky-50 text-sky-700 border-sky-200",
      dot: "bg-sky-500 pulse-soft",
    };
  }
  if (s === "DUPLICATE") {
    return {
      pill: "bg-red-50 text-red-700 border-red-200",
      dot: "bg-red-500",
    };
  }
  if (s === "REVIEWED") {
    return {
      pill: "bg-blue-50 text-[#1D63ED] border-blue-200",
      dot: "bg-[#1D63ED]",
    };
  }
  return {
    pill: "bg-slate-100 text-slate-700 border-slate-200",
    dot: "bg-slate-400",
  };
}

export default function LiveDocumentsPage() {
  const uiText = useUiText();

  const [search, setSearch] = useState("");
  const [type, setType] = useState<DocumentType | "ALL">("ALL");
  const [status, setStatus] = useState<DocumentStatus | "ALL">("ALL");
  const [page, setPage] = useState(1);
  const [result, setResult] = useState<DocumentListResponse | null>(null);
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    setBusy(true);
    setError("");

    fetchStoredDocuments({
      search,
      documentType: type,
      status,
      page,
      pageSize: PAGE_SIZE,
    })
      .then((data) => {
        if (active) {
          setResult(data);
        }
      })
      .catch((reason) => {
        if (active) {
          setError(
            reason instanceof Error ? reason.message : "Loading failed.",
          );
        }
      })
      .finally(() => {
        if (active) {
          setBusy(false);
        }
      });

    return () => {
      active = false;
    };
  }, [search, type, status, page]);

  const total = result?.total ?? 0;
  const pages = Math.max(1, Math.ceil(total / PAGE_SIZE));
  const first = total === 0 ? 0 : (page - 1) * PAGE_SIZE + 1;
  const last = Math.min(page * PAGE_SIZE, total);

  function reset() {
    setSearch("");
    setType("ALL");
    setStatus("ALL");
    setPage(1);
  }

  return (
    <AriesWorkspace
      active="documents"
      title={uiText("Documents")}
      description={uiText("Browse stored invoices and purchase orders.")}
      action={
        <Link
          to="/upload"
          className="inline-flex items-center gap-1.5 bg-[#1D63ED] hover:bg-[#164FC4] text-white text-[13px] font-semibold px-3.5 py-2 rounded-xl shadow-xs"
        >
          <V22Icon name="plus" size={16} />
          <span>{uiText("Upload Document")}</span>
        </Link>
      }
    >
      <section className="card-crisp overflow-hidden">
        <div className="px-6 py-4 border-b border-[#EAECF0] flex flex-wrap items-center justify-between gap-3">
          <div>
            <span className="text-[11px] font-bold uppercase tracking-wider text-[#1D63ED]">
              {uiText("DOCUMENT LIBRARY")}
            </span>
            <h3 className="text-[16px] font-bold text-[#101828] mt-0.5">
              {uiText("All Documents")}
            </h3>
            <p className="text-[12.5px] text-[#667085]">
              {uiText("Files saved in your company workspace.")}
            </p>
          </div>
          <span className="px-2.5 py-0.5 rounded-full text-[11px] font-semibold bg-blue-50 text-[#1D63ED] border border-blue-200">
            {uiText("Database")}
          </span>
        </div>

        <div className="px-6 py-4 bg-[#FCFCFD] border-b border-[#EAECF0] flex flex-wrap items-center gap-3">
          <input
            aria-label={uiText("Search documents")}
            placeholder={uiText("Search by filename...")}
            value={search}
            onChange={(event) => {
              setSearch(event.target.value);
              setPage(1);
            }}
            className="flex-[2_1_220px] h-10 rounded-xl border border-[#D0D5DD] bg-white px-3.5 text-[13px] text-[#101828] placeholder:text-[#98A2B3] focus:outline-none focus:border-[#1D63ED]"
          />

          <select
            aria-label={uiText("Filter by document type")}
            value={type}
            onChange={(event) => {
              setType(event.target.value as DocumentType | "ALL");
              setPage(1);
            }}
            className="flex-[1_1_160px] h-10 rounded-xl border border-[#D0D5DD] bg-white px-3 text-[13px] font-medium text-[#101828] focus:outline-none focus:border-[#1D63ED]"
          >
            <option value="ALL">{uiText("All types")}</option>
            <option value="INVOICE">{uiText("Invoices")}</option>
            <option value="PO">{uiText("Purchase Orders")}</option>
          </select>

          <select
            aria-label={uiText("Filter by document status")}
            value={status}
            onChange={(event) => {
              setStatus(event.target.value as DocumentStatus | "ALL");
              setPage(1);
            }}
            className="flex-[1_1_160px] h-10 rounded-xl border border-[#D0D5DD] bg-white px-3 text-[13px] font-medium text-[#101828] focus:outline-none focus:border-[#1D63ED]"
          >
            <option value="ALL">{uiText("All statuses")}</option>
            {STATES.map((item) => (
              <option key={item} value={item}>
                {uiText(statusLabel(item))}
              </option>
            ))}
          </select>

          <button
            type="button"
            className="df-btn !min-h-[40px]"
            onClick={reset}
          >
            {uiText("Reset")}
          </button>
        </div>

        {busy && (
          <p
            role="status"
            className="py-10 px-6 flex items-center justify-center gap-2.5 text-[13.5px] font-medium text-[#667085]"
          >
            <span className="w-4 h-4 rounded-full border-2 border-[#D0D5DD] border-t-[#1D63ED] spinner" />
            <span>{uiText("Loading documents...")}</span>
          </p>
        )}

        {error && (
          <p
            role="alert"
            className="m-6 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-[13px] font-medium text-rose-800"
          >
            {error}
          </p>
        )}

        {!busy && !error && (
          <>
            <div className="overflow-x-auto">
              <table
                aria-label={uiText("Documents table")}
                className="w-full border-collapse text-start"
              >
                <thead className="bg-[#F8FAFC] border-b border-[#EAECF0] text-[11px] font-semibold uppercase tracking-wider text-[#667085]">
                  <tr>
                    {["File Name", "Type", "Status", "Size", "Uploaded"].map(
                      (label) => (
                        <th
                          key={uiText(label)}
                          className="py-3 px-5 text-start"
                        >
                          {uiText(label)}
                        </th>
                      ),
                    )}
                  </tr>
                </thead>

                <tbody className="divide-y divide-[#F2F4F7] text-[13px]">
                  {result?.items.map((doc) => (
                    <tr
                      key={doc.document_id}
                      className="hover:bg-[#F8FAFC] transition-colors"
                    >
                      <td className="py-3.5 px-5">
                        <div className="flex items-center gap-3">
                          <TonedIcon
                            name={
                              doc.document_type === "PO"
                                ? "approval-queue"
                                : "file"
                            }
                            tone={
                              doc.document_type === "PO" ? "purple" : "blue"
                            }
                          />
                          <strong className="font-semibold text-[#101828]">
                            {doc.file_name}
                          </strong>
                        </div>
                      </td>

                      <td className="py-3.5 px-5 text-[#475467] font-medium">
                        {doc.document_type === "INVOICE"
                          ? uiText("Invoice")
                          : uiText("Purchase Order")}
                      </td>

                      <td className="py-3.5 px-5">
                        {(() => {
                          const tone = statusPillClasses(doc.status);
                          return (
                            <span
                              className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11.5px] font-semibold border whitespace-nowrap ${tone.pill}`}
                            >
                              <span
                                aria-hidden="true"
                                className={`w-1.5 h-1.5 rounded-full shrink-0 ${tone.dot}`}
                              />
                              <span>{uiText(statusLabel(doc.status))}</span>
                            </span>
                          );
                        })()}
                      </td>

                      <td className="py-3.5 px-5 text-[#667085] tabular-nums">
                        {sizeLabel(doc.file_size)}
                      </td>

                      <td className="py-3.5 px-5 text-[#667085] tabular-nums">
                        {dateLabel(doc.created_at)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>

              {result?.items.length === 0 && (
                <p
                  role="status"
                  className="py-10 px-6 text-center text-[13.5px] text-[#667085]"
                >
                  {uiText("No documents match your filters.")}
                </p>
              )}
            </div>

            <div className="px-6 py-3.5 border-t border-[#EAECF0] bg-[#FCFCFD] flex flex-wrap items-center justify-between gap-3 text-[12.5px] text-[#667085]">
              <p className="m-0 tabular-nums">
                {uiText("Showing ")}
                {first}–{last}
                {uiText(" of ")}
                {total}
                {uiText(" documents")}
              </p>

              <nav
                aria-label={uiText("Document pagination")}
                className="flex items-center gap-2"
              >
                <button
                  className="df-btn !min-h-[34px] !px-3 !text-[12.5px]"
                  type="button"
                  disabled={page <= 1}
                  onClick={() => setPage((current) => current - 1)}
                >
                  {uiText("Previous")}
                </button>

                <span className="px-2 font-medium text-[#344054] tabular-nums">
                  {uiText("Page ")}
                  {page}
                  {uiText(" of ")}
                  {pages}
                </span>

                <button
                  className="df-btn !min-h-[34px] !px-3 !text-[12.5px]"
                  type="button"
                  disabled={page >= pages}
                  onClick={() => setPage((current) => current + 1)}
                >
                  {uiText("Next")}
                </button>
              </nav>
            </div>
          </>
        )}
      </section>
    </AriesWorkspace>
  );
}
