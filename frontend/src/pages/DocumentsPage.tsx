import { useState } from "react";
import { Link } from "react-router-dom";
import AriesWorkspace from "../components/layout/AriesWorkspace";
import { TonedIcon, V22Icon } from "../components/ui";
import { useUiText } from "../context/LanguageContext";
import { listDocuments } from "../services/documentService";
import type { DocumentStatus, DocumentType } from "../types/documents";

const STATUSES: DocumentStatus[] = [
  "UPLOADED",
  "PROCESSING",
  "PROCESSED",
  "REVIEW_REQUIRED",
  "FAILED",
  "APPROVED",
];

const PAGE_SIZE = 5;

function formatDate(value: string): string {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) {
    return "Unknown";
  }
  return date.toLocaleDateString("en-US", {
    year: "numeric",
    month: "short",
    day: "numeric",
  });
}

function formatFileSize(bytes: number): string {
  if (bytes < 1024) {
    return `${bytes} B`;
  }
  if (bytes < 1024 * 1024) {
    return `${(bytes / 1024).toFixed(1)} KB`;
  }
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function formatStatus(status: DocumentStatus): string {
  return status
    .split("_")
    .map((word) => word.charAt(0) + word.slice(1).toLowerCase())
    .join(" ");
}

export default function DocumentsPage() {
  const uiText = useUiText();

  const [search, setSearch] = useState("");
  const [documentType, setDocumentType] = useState<DocumentType | "ALL">("ALL");
  const [status, setStatus] = useState<DocumentStatus | "ALL">("ALL");
  const [page, setPage] = useState(1);

  const result = listDocuments({
    search,
    documentType,
    status,
    page,
    pageSize: PAGE_SIZE,
  });

  const totalPages = Math.max(1, Math.ceil(result.total / PAGE_SIZE));
  const firstItem = result.total === 0 ? 0 : (result.page - 1) * PAGE_SIZE + 1;
  const lastItem = Math.min(result.page * PAGE_SIZE, result.total);

  function resetFilters() {
    setSearch("");
    setDocumentType("ALL");
    setStatus("ALL");
    setPage(1);
  }

  return (
    <AriesWorkspace
      active="documents"
      title={uiText("Documents")}
      description={uiText("Browse and organize your workspace documents.")}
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
              {uiText("Explore sample invoices and purchase orders.")}
            </p>
          </div>
          <span className="px-2.5 py-0.5 rounded-full text-[11px] font-semibold bg-amber-50 text-amber-700 border border-amber-200">
            {uiText("Demo data")}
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
            value={documentType}
            onChange={(event) => {
              setDocumentType(event.target.value as DocumentType | "ALL");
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
            className="flex-[1_1_175px] h-10 rounded-xl border border-[#D0D5DD] bg-white px-3 text-[13px] font-medium text-[#101828] focus:outline-none focus:border-[#1D63ED]"
          >
            <option value="ALL">{uiText("All statuses")}</option>
            {STATUSES.map((item) => (
              <option value={item} key={item}>
                {formatStatus(item)}
              </option>
            ))}
          </select>

          <button
            type="button"
            onClick={resetFilters}
            className="df-btn !min-h-[40px]"
          >
            {uiText("Reset")}
          </button>
        </div>

        <div className="overflow-x-auto">
          <table
            aria-label={uiText("Documents table")}
            className="w-full border-collapse text-start"
          >
            <thead className="bg-[#F8FAFC] border-b border-[#EAECF0] text-[11px] font-semibold uppercase tracking-wider text-[#667085]">
              <tr>
                {["File Name", "Type", "Status", "Size", "Uploaded"].map(
                  (heading) => (
                    <th
                      key={heading}
                      scope="col"
                      className="py-3 px-5 text-start"
                    >
                      {heading}
                    </th>
                  ),
                )}
              </tr>
            </thead>

            <tbody className="divide-y divide-[#F2F4F7] text-[13px]">
              {result.items.map((document) => (
                <tr
                  key={document.document_id}
                  className="hover:bg-[#F8FAFC] transition-colors"
                >
                  <td className="py-3.5 px-5">
                    <div className="flex items-center gap-3">
                      <TonedIcon
                        name={
                          document.document_type === "PO"
                            ? "approval-queue"
                            : "file"
                        }
                        tone={
                          document.document_type === "PO" ? "purple" : "blue"
                        }
                      />
                      <strong className="font-semibold text-[#101828] break-all">
                        {document.file_name}
                      </strong>
                    </div>
                  </td>

                  <td className="py-3.5 px-5 text-[#475467] font-medium">
                    {document.document_type === "INVOICE"
                      ? uiText("Invoice")
                      : uiText("Purchase Order")}
                  </td>

                  <td className="py-3.5 px-5">
                    <span className="inline-flex items-center px-2.5 py-0.5 rounded-full text-[11.5px] font-semibold bg-blue-50 text-[#1D63ED] border border-blue-200">
                      {formatStatus(document.status)}
                    </span>
                  </td>

                  <td className="py-3.5 px-5 text-[#667085] tabular-nums">
                    {formatFileSize(document.file_size)}
                  </td>

                  <td className="py-3.5 px-5 text-[#667085] tabular-nums">
                    {formatDate(document.created_at)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>

          {result.items.length === 0 && (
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
            {firstItem}–{lastItem}
            {uiText(" of")} {result.total}
            {uiText(" documents")}
          </p>

          <nav
            aria-label={uiText("Document pagination")}
            className="flex items-center gap-2"
          >
            <button
              type="button"
              className="df-btn !min-h-[34px] !px-3 !text-[12.5px]"
              disabled={result.page <= 1}
              onClick={() => setPage(result.page - 1)}
            >
              {uiText("Previous")}
            </button>

            <span className="px-2 font-medium text-[#344054] tabular-nums">
              {uiText("Page ")}
              {result.page}
              {uiText(" of ")}
              {totalPages}
            </span>

            <button
              type="button"
              className="df-btn !min-h-[34px] !px-3 !text-[12.5px]"
              disabled={result.page >= totalPages}
              onClick={() => setPage(result.page + 1)}
            >
              {uiText("Next")}
            </button>
          </nav>
        </div>

        <p className="px-6 py-3 border-t border-[#F2F4F7] text-[12px] text-[#667085] m-0">
          {uiText(
            "Demo mode: These documents are sample records only. No documents are retrieved from the server.",
          )}
        </p>
      </section>
    </AriesWorkspace>
  );
}
