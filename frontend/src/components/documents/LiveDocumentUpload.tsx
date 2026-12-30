import { useRef, useState } from "react";
import type { ChangeEvent, DragEvent } from "react";
import { Link } from "react-router-dom";
import { useUiText } from "../../context/LanguageContext";
import { uploadStoredDocument } from "../../services/liveDocumentService";
import { LifecycleBadge, TonedIcon, V22Icon, V22ScanningBanner } from "../ui";
import type { DocumentRecord, DocumentType } from "../../types/documents";

const MAX_BYTES = 10 * 1024 * 1024;
const EXTENSIONS = [".pdf", ".jpg", ".jpeg", ".png"];
const MIMES = ["application/pdf", "image/jpeg", "image/png"];

export default function LiveDocumentUpload() {
  const uiText = useUiText();
  const input = useRef<HTMLInputElement>(null);

  const [file, setFile] = useState<File | null>(null);
  const [type, setType] = useState<DocumentType>("INVOICE");
  const [busy, setBusy] = useState(false);
  const [dragging, setDragging] = useState(false);
  const [error, setError] = useState("");
  const [stored, setStored] = useState<DocumentRecord | null>(null);

  function choose(selected?: File) {
    setStored(null);
    setError("");

    if (!selected) {
      return;
    }

    const ext = selected.name
      .slice(selected.name.lastIndexOf("."))
      .toLowerCase();

    if (!EXTENSIONS.includes(ext) || !MIMES.includes(selected.type)) {
      setError("Only PDF, JPG, JPEG, and PNG files are supported.");
      setFile(null);
      return;
    }

    if (selected.size === 0 || selected.size > MAX_BYTES) {
      setError("Choose a non-empty file no larger than 10 MB.");
      setFile(null);
      return;
    }

    setFile(selected);
  }

  function onFileChange(event: ChangeEvent<HTMLInputElement>) {
    choose(event.target.files?.[0]);
    event.target.value = "";
  }

  function onDrop(event: DragEvent<HTMLDivElement>) {
    event.preventDefault();
    setDragging(false);
    choose(event.dataTransfer.files[0]);
  }

  async function submit() {
    if (!file || busy) {
      return;
    }

    setBusy(true);
    setError("");
    setStored(null);

    try {
      const result = await uploadStoredDocument(file, type);
      setStored(result);
      setFile(null);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Upload failed.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="card-crisp p-6 sm:p-7 max-w-3xl mx-auto">
      <div className="mb-5">
        <span className="text-[11px] font-bold uppercase tracking-wider text-[#1D63ED]">
          {uiText("DOCUMENT UPLOAD")}
        </span>
        <h3 className="text-[17px] font-bold text-[#101828] mt-0.5">
          {uiText("Upload to your workspace")}
        </h3>
        <p className="text-[13px] text-[#667085] mt-0.5">
          {uiText("Choose an invoice or purchase order to save in your company workspace.")}
        </p>
      </div>

      <div className="space-y-5">
        <label className="block">
          <span className="block text-[12.5px] font-semibold text-[#344054] mb-1.5">
            {uiText("Document type")}
          </span>
          <select
            aria-label={uiText("Document type")}
            value={type}
            onChange={(event) => {
              setType(event.target.value as DocumentType);
              setStored(null);
            }}
            disabled={busy}
            className="w-full h-10 rounded-xl border border-[#D0D5DD] bg-white px-3.5 text-[13.5px] font-medium text-[#101828] focus:outline-none focus:border-[#1D63ED]"
          >
            <option value="INVOICE">{uiText("Invoice")}</option>
            <option value="PO">{uiText("Purchase Order")}</option>
          </select>
        </label>

        <div
          onDragOver={(event) => {
            event.preventDefault();
            setDragging(true);
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={onDrop}
          className={`rounded-2xl border-2 border-dashed p-9 text-center transition-colors ${
            dragging
              ? "border-[#1D63ED] bg-[#EFF6FF]"
              : "border-[#D0D5DD] bg-[#F8FAFC]"
          }`}
        >
          <input
            ref={input}
            type="file"
            accept=".pdf,.jpg,.jpeg,.png"
            aria-label={uiText("Choose document")}
            className="sr-only"
            onChange={onFileChange}
          />

          <div className="mx-auto w-12 h-12 rounded-2xl bg-[#EFF6FF] border border-blue-200 flex items-center justify-center text-[#1D63ED] mb-3">
            <V22Icon name="upload" size={22} />
          </div>

          <p className="text-[14.5px] font-semibold text-[#101828]">
            <strong>{uiText("Drag and drop your document here")}</strong>
          </p>
          <p className="mt-0.5 text-[12.5px] text-[#667085] mb-4">
            {uiText("or select a file from your computer")}
          </p>

          <button
            className="df-btn df-btn--primary"
            type="button"
            disabled={busy}
            onClick={() => input.current?.click()}
          >
            {uiText("Browse files")}
          </button>

          <p className="mt-3.5 text-[12px] text-[#667085]">
            {uiText("PDF, JPG, JPEG, PNG · Maximum 10 MB")}
          </p>
        </div>

        {file && (
          <div
            role="status"
            className="rounded-xl border border-[#EAECF0] bg-[#F8FAFC] p-3.5 flex flex-wrap items-center justify-between gap-3"
          >
            <div className="flex items-center gap-3 text-[13px]">
              <TonedIcon name="file" tone="blue" />
              <span>
                <strong className="font-semibold text-[#101828] break-all">
                  {file.name}
                </strong>{" "}
                — {(file.size / 1048576).toFixed(2)}
                {uiText(" MB")}
              </span>
            </div>

            <button
              type="button"
              className="df-btn !min-h-[34px] !px-3 !text-[12px]"
              disabled={busy}
              onClick={() => {
                setFile(null);
                setStored(null);
              }}
            >
              {uiText("Remove file")}
            </button>
          </div>
        )}

        {busy && (
          <V22ScanningBanner
            title={uiText("Uploading...")}
            subtitle={uiText("Saving document to your company workspace.")}
            fileName={file?.name}
          />
        )}

        {error && (
          <p
            role="alert"
            className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-[13px] font-medium text-rose-800"
          >
            {uiText(error)}
          </p>
        )}

        <div className="flex justify-end">
          <button
            type="button"
            className="df-btn df-btn--primary"
            disabled={!file || busy}
            onClick={submit}
          >
            <V22Icon name="upload" size={16} />
            <span>{uiText(busy ? "Uploading..." : "Upload document")}</span>
          </button>
        </div>

        {stored && (
          <div
            role="status"
            className="rounded-xl border border-emerald-200 bg-emerald-50/70 p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-4"
          >
            <div className="text-[13px] text-emerald-900">
              <strong className="font-bold block">
                {uiText("Document stored successfully.")}
              </strong>
              <p className="mt-1 flex flex-wrap items-center gap-2 text-emerald-800">
                <span>
                  {stored.file_name}
                  {uiText(" was saved with status")}{" "}
                  <strong>{stored.status}</strong>.
                </span>
                <LifecycleBadge status={stored.status} />
              </p>
              <p className="mt-0.5 text-[12px] text-emerald-700">
                {uiText("AI extraction has not started yet.")}
              </p>
            </div>

            <Link to="/documents" className="df-btn shrink-0">
              {uiText("View your documents")}
            </Link>
          </div>
        )}
      </div>
    </section>
  );
}
