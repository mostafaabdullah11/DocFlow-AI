import { useCallback, useRef, useState } from "react";
import type { DragEvent, FormEvent } from "react";
import { Link } from "react-router-dom";
import AriesWorkspace from "../components/layout/AriesWorkspace";
import DocumentTable, {
  documentInfo,
} from "../components/workspace/DocumentTable";
import {
  ConfidenceMiniRing,
  LifecycleBadge,
  OutcomeBadge,
  TonedIcon,
  V22Icon,
  V22ScanningBanner,
} from "../components/ui";
import { useUiText } from "../context/LanguageContext";
import {
  WorkspaceNotice,
  ResourceMessage,
  useWorkspaceResource,
} from "../components/workspace/WorkspaceUI";
import {
  errorMessage,
  isLiveWorkspace,
  sizeLabel,
  workspaceApi,
} from "../services/workspaceService";
import type { LocalDocument } from "../services/workspaceService";
import type { DocumentType } from "../types/documents";

const MAX_SIZE = 10 * 1024 * 1024;

const MIME_TYPES: Record<string, string> = {
  ".pdf": "application/pdf",
  ".jpg": "image/jpeg",
  ".jpeg": "image/jpeg",
  ".png": "image/png",
};

export default function LocalUploadPage() {
  const uiText = useUiText();
  const input = useRef<HTMLInputElement>(null);

  const [type, setType] = useState<DocumentType>("INVOICE");
  const [file, setFile] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const [dragging, setDragging] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState<LocalDocument | null>(null);

  const loadHistory = useCallback(
    (signal: AbortSignal) =>
      workspaceApi.list({ page: 1, page_size: 10 }, signal),
    [],
  );

  const history = useWorkspaceResource(loadHistory);

  function changeType(value: DocumentType) {
    if (busy) return;
    setType(value);
    setResult(null);
  }

  function choose(selected?: File) {
    if (busy || !selected) return;

    setError("");
    setResult(null);
    setFile(null);

    const extension = selected.name
      .slice(selected.name.lastIndexOf("."))
      .toLowerCase();

    const expectedMime = MIME_TYPES[extension];

    if (!expectedMime || (selected.type && selected.type !== expectedMime)) {
      setError("Choose a PDF, JPG, JPEG or PNG file.");
      return;
    }

    if (selected.size === 0 || selected.size > MAX_SIZE) {
      setError("File size must be between 1 byte and 10 MB.");
      return;
    }

    setFile(
      selected.type
        ? selected
        : new File([selected], selected.name, {
            type: expectedMime,
            lastModified: selected.lastModified,
          }),
    );
  }

  function onDrop(event: DragEvent<HTMLDivElement>) {
    event.preventDefault();
    setDragging(false);
    if (!busy) {
      choose(event.dataTransfer.files[0]);
    }
  }

  function remove() {
    setFile(null);
    setError("");
    if (input.current) {
      input.current.value = "";
    }
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!file || busy) return;

    setBusy(true);
    setError("");
    setResult(null);

    try {
      const uploaded = await workspaceApi.upload(file, type);
      setResult(uploaded);
      remove();
      history.refresh();
    } catch (reason) {
      setError(errorMessage(reason));
    } finally {
      setBusy(false);
    }
  }

  return (
    <AriesWorkspace
      active="upload"
      title={uiText("Upload Documents")}
      description={uiText("Upload financial documents.")}
    >
      <div className="max-w-4xl mx-auto space-y-5">
        <WorkspaceNotice />

        <section className="card-crisp p-6 sm:p-7">
          <form onSubmit={submit} className="space-y-5">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
              <div>
                <h2 className="text-[16.5px] font-bold text-[#101828]">
                  {uiText("Upload Financial Document")}
                </h2>
                <p className="text-[12.5px] text-[#667085] mt-0.5">
                  {uiText(
                    "Supported: PDF, JPG, JPEG, PNG · Max 10 MB · Max 10 PDF pages",
                  )}
                </p>
              </div>

              <div
                className="df-upload-switch self-start sm:self-auto"
                role="group"
                aria-label={uiText("Document type")}
              >
                <button
                  type="button"
                  className="df-upload-option"
                  aria-pressed={type === "INVOICE"}
                  disabled={busy}
                  onClick={() => changeType("INVOICE")}
                >
                  <V22Icon name="file" size={16} />
                  <span>{uiText("Invoice")}</span>
                </button>

                <button
                  type="button"
                  className="df-upload-option"
                  aria-pressed={type === "PO"}
                  disabled={busy}
                  onClick={() => changeType("PO")}
                >
                  <V22Icon name="approval-queue" size={16} />
                  <span>{uiText("Purchase Order")}</span>
                </button>
              </div>
            </div>

            <div
              className={`rounded-2xl border-2 border-dashed p-8 sm:p-10 text-center transition-colors ${
                dragging
                  ? "border-[#1D63ED] bg-[#EFF6FF]"
                  : "border-[#D0D5DD] bg-[#F8FAFC] hover:border-[#98A2B3]"
              }`}
              onDragOver={(event) => {
                event.preventDefault();
                if (!busy) setDragging(true);
              }}
              onDragLeave={() => setDragging(false)}
              onDrop={onDrop}
            >
              <div className="mx-auto w-12 h-12 rounded-2xl bg-[#EFF6FF] border border-blue-200 flex items-center justify-center text-[#1D63ED] mb-3.5">
                <V22Icon name="upload" size={22} />
              </div>

              <h3 className="text-[14.5px] font-semibold text-[#101828]">
                {uiText("Drop your invoice or purchase order here, or")}{" "}
                <button
                  type="button"
                  className="text-[#1D63ED] font-bold hover:underline"
                  disabled={busy}
                  onClick={() => input.current?.click()}
                >
                  {uiText("browse files")}
                </button>
              </h3>

              <p className="mt-1 text-[12.5px] text-[#667085]">
                {uiText(
                  "Upload documents for OCR, field extraction and financial validation.",
                )}
              </p>

              <input
                ref={input}
                type="file"
                accept=".pdf,.jpg,.jpeg,.png"
                aria-label={uiText("Choose document")}
                disabled={busy}
                className="sr-only"
                onChange={(event) => {
                  choose(event.target.files?.[0]);
                  event.target.value = "";
                }}
              />

              <div className="mt-4 flex flex-wrap items-center justify-center gap-2">
                {["PDF", "JPG", "JPEG", "PNG"].map((fmt) => (
                  <span
                    key={fmt}
                    className="px-2.5 py-0.5 rounded-md bg-white border border-[#EAECF0] text-[11px] font-semibold text-[#475467]"
                  >
                    {fmt}
                  </span>
                ))}
              </div>
            </div>

            {file && (
              <div className="rounded-xl border border-[#EAECF0] bg-[#F8FAFC] p-3.5 flex flex-wrap items-center justify-between gap-3">
                <div className="flex items-center gap-3 min-w-0">
                  <TonedIcon name="file" tone="blue" />
                  <div className="min-w-0">
                    <strong className="text-[13.5px] font-semibold text-[#101828] block break-all">
                      {file.name}
                    </strong>
                    <small className="text-[12px] text-[#667085]">
                      {sizeLabel(file.size)} ·{" "}
                      {type === "INVOICE"
                        ? uiText("Invoice")
                        : uiText("Purchase Order")}
                    </small>
                  </div>
                </div>

                <div className="flex items-center gap-2 shrink-0">
                  <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[11px] font-semibold bg-emerald-50 text-emerald-700 border border-emerald-200">
                    {uiText("Ready to upload")}
                  </span>
                  <button
                    type="button"
                    className="w-8 h-8 rounded-lg border border-[#EAECF0] bg-white hover:bg-rose-50 hover:text-rose-600 text-[#667085] flex items-center justify-center"
                    disabled={busy}
                    onClick={remove}
                    aria-label={uiText("Remove file")}
                    title={uiText("Remove file")}
                  >
                    <V22Icon name="close" size={16} />
                  </button>
                </div>
              </div>
            )}

            {error && (
              <div
                className="rounded-xl border border-rose-200 bg-rose-50 p-3.5 flex items-start gap-2.5 text-rose-800"
                role="alert"
              >
                <V22Icon
                  name="alert"
                  size={18}
                  className="text-rose-600 shrink-0 mt-0.5"
                />
                <div className="text-[13px]">
                  <strong className="font-semibold block">
                    {uiText("Upload failed")}
                  </strong>
                  <p className="mt-0.5">{uiText(error)}</p>
                </div>
              </div>
            )}

            {busy && (
              <V22ScanningBanner
                title={uiText("Uploading document...")}
                subtitle={uiText("Please keep this page open.")}
                fileName={file?.name}
              />
            )}

            <div className="pt-2 border-t border-[#F2F4F7] flex flex-wrap items-center justify-between gap-3">
              <span className="text-[12.5px] text-[#667085]">
                {file
                  ? uiText("Your document is ready.")
                  : uiText("Select a document to continue.")}
              </span>

              <button
                className="df-btn df-btn--primary"
                type="submit"
                disabled={!file || busy}
              >
                <V22Icon name="upload" size={16} />
                <span>
                  {uiText(busy ? "Uploading document..." : "Upload document")}
                </span>
              </button>
            </div>
          </form>

          {result && (
            <div
              className="mt-5 rounded-xl border border-emerald-200 bg-emerald-50/70 p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-4"
              role="status"
            >
              <div className="flex items-start gap-3 min-w-0">
                <TonedIcon name="validation" tone="green" />
                <div className="min-w-0">
                  <strong className="text-[13.5px] font-bold text-emerald-900 block">
                    Document uploaded successfully.
                  </strong>
                  <div className="mt-1.5 flex flex-wrap items-center gap-2 text-[12.5px] text-emerald-800">
                    <span dir="auto" title={result.file_name} className="font-medium truncate max-w-[260px]">
                      {result.file_name}
                    </span>
                    <LifecycleBadge status={result.status} />
                    {result.extraction?.outcome && (
                      <OutcomeBadge outcome={result.extraction.outcome} />
                    )}
                    {documentInfo(result).confidence !== null && (
                      <ConfidenceMiniRing value={documentInfo(result).confidence} />
                    )}
                  </div>
                </div>
              </div>

              <div className="flex flex-wrap items-center gap-2">
                <Link
                  className="df-btn"
                  to={`/documents/${result.document_id}`}
                >
                  {uiText("Open document")}
                </Link>

                {isLiveWorkspace && (
                  <Link
                    className="df-btn df-btn--primary"
                    to={`/documents/${result.document_id}/review`}
                  >
                    {uiText("Track extraction & review")}
                  </Link>
                )}
              </div>
            </div>
          )}
        </section>

        <section className="card-crisp overflow-hidden">
          <div className="px-6 py-4 border-b border-[#EAECF0] flex items-center justify-between gap-3">
            <div>
              <h2 className="text-[15px] font-bold text-[#101828]">
                {uiText("Recent Upload History")}
              </h2>
              <p className="text-[12.5px] text-[#667085] mt-0.5">
                {uiText("Latest 10 visible documents")}
              </p>
            </div>

            <Link
              className="text-[13px] font-semibold text-[#1D63ED] hover:underline"
              to="/documents"
            >
              {uiText("View all")}
            </Link>
          </div>

          <ResourceMessage loading={history.loading} error={history.error}>
            <DocumentTable documents={history.data?.items ?? []} compact />
          </ResourceMessage>
        </section>
      </div>
    </AriesWorkspace>
  );
}
