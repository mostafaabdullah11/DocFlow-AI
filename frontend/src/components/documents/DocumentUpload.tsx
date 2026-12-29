import { useRef, useState } from "react";
import type { ChangeEvent, DragEvent } from "react";
import { useUiText } from "../../context/LanguageContext";
import { TonedIcon, V22Icon } from "../ui";
import type { DocumentType } from "../../types/documents";

const MAX_FILE_SIZE = 10 * 1024 * 1024;
const ALLOWED_EXTENSIONS = [".pdf", ".jpg", ".jpeg", ".png"];
const ALLOWED_TYPES = ["application/pdf", "image/jpeg", "image/png"];

export default function DocumentUpload() {
  const uiText = useUiText();
  const fileInputRef = useRef<HTMLInputElement>(null);

  const [file, setFile] = useState<File | null>(null);
  const [documentType, setDocumentType] = useState<DocumentType>("INVOICE");
  const [error, setError] = useState("");
  const [isDragging, setIsDragging] = useState(false);
  const [submitted, setSubmitted] = useState(false);

  function validateFile(selected: File): string | null {
    const extension = selected.name
      .toLowerCase()
      .slice(selected.name.lastIndexOf("."));

    if (
      !ALLOWED_EXTENSIONS.includes(extension) ||
      !ALLOWED_TYPES.includes(selected.type)
    ) {
      return "Only PDF, JPG, JPEG, and PNG files are supported.";
    }

    if (selected.size === 0) {
      return "The selected file is empty.";
    }

    if (selected.size > MAX_FILE_SIZE) {
      return "File size must not exceed 10 MB.";
    }

    return null;
  }

  function handleFile(selected?: File) {
    setSubmitted(false);
    if (!selected) return;

    const validationError = validateFile(selected);
    if (validationError) {
      setFile(null);
      setError(validationError);
      return;
    }

    setFile(selected);
    setError("");
  }

  function handleChange(event: ChangeEvent<HTMLInputElement>) {
    handleFile(event.target.files?.[0]);
    event.target.value = "";
  }

  function handleDrop(event: DragEvent<HTMLDivElement>) {
    event.preventDefault();
    setIsDragging(false);
    handleFile(event.dataTransfer.files[0]);
  }

  function handleSubmit() {
    if (!file) {
      setError("Please select a document first.");
      return;
    }
    setSubmitted(true);
    setError("");
  }

  return (
    <section className="card-crisp p-6 sm:p-7 max-w-3xl mx-auto">
      <div className="mb-5">
        <span className="text-[11px] font-bold uppercase tracking-wider text-[#1D63ED]">
          {uiText("DOCUMENT UPLOAD")}
        </span>
        <h3 className="text-[17px] font-bold text-[#101828] mt-0.5">
          {uiText("Select a document")}
        </h3>
        <p className="text-[13px] text-[#667085] mt-0.5">
          {uiText(
            "Choose an invoice or purchase order to prepare for processing.",
          )}
        </p>
      </div>

      <div className="space-y-5">
        <label className="block">
          <span className="block text-[12.5px] font-semibold text-[#344054] mb-1.5">
            {uiText("Document type")}
          </span>
          <select
            value={documentType}
            onChange={(event) => {
              setDocumentType(event.target.value as DocumentType);
              setSubmitted(false);
            }}
            className="w-full h-10 rounded-xl border border-[#D0D5DD] bg-white px-3.5 text-[13.5px] font-medium text-[#101828] focus:outline-none focus:border-[#1D63ED]"
          >
            <option value="INVOICE">{uiText("Invoice")}</option>
            <option value="PO">{uiText("Purchase Order")}</option>
          </select>
        </label>

        <div
          onDragOver={(event) => {
            event.preventDefault();
            setIsDragging(true);
          }}
          onDragLeave={() => setIsDragging(false)}
          onDrop={handleDrop}
          className={`rounded-2xl border-2 border-dashed p-9 text-center transition-colors ${
            isDragging
              ? "border-[#1D63ED] bg-[#EFF6FF]"
              : "border-[#D0D5DD] bg-[#F8FAFC]"
          }`}
        >
          <input
            ref={fileInputRef}
            type="file"
            accept=".pdf,.jpg,.jpeg,.png"
            onChange={handleChange}
            className="sr-only"
            aria-label={uiText("Choose document")}
          />

          <div className="mx-auto w-12 h-12 rounded-2xl bg-[#EFF6FF] border border-blue-200 flex items-center justify-center text-[#1D63ED] mb-3">
            <V22Icon name="upload" size={22} />
          </div>

          <p className="text-[14.5px] font-semibold text-[#101828]">
            {uiText("Drag and drop your document here")}
          </p>
          <p className="mt-0.5 text-[12.5px] text-[#667085] mb-4">
            {uiText("or select a file from your computer")}
          </p>

          <button
            type="button"
            className="df-btn df-btn--primary"
            onClick={() => fileInputRef.current?.click()}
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
            <div className="flex items-center gap-3">
              <TonedIcon name="file" tone="blue" />
              <div className="text-[13px]">
                <strong className="font-semibold text-[#101828]">
                  {uiText("Selected file:")}
                </strong>{" "}
                <span className="text-[#344054] font-medium">{file.name}</span>
                <p className="text-[12px] text-[#667085]">
                  {uiText("Size: ")}
                  {(file.size / 1024 / 1024).toFixed(2)}
                  {uiText(" MB")}
                </p>
              </div>
            </div>

            <button
              type="button"
              className="df-btn !min-h-[34px] !px-3 !text-[12px]"
              onClick={() => {
                setFile(null);
                setSubmitted(false);
              }}
            >
              {uiText("Remove file")}
            </button>
          </div>
        )}

        {error && (
          <p
            role="alert"
            className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-[13px] font-medium text-rose-800"
          >
            {error}
          </p>
        )}

        <div className="flex justify-end">
          <button
            type="button"
            className="df-btn df-btn--primary"
            onClick={handleSubmit}
            disabled={!file}
          >
            {uiText("Prepare document")}
          </button>
        </div>

        {submitted && file && (
          <div
            role="status"
            className="rounded-xl border border-emerald-200 bg-emerald-50/70 p-4 text-[13px] text-emerald-900"
          >
            <strong className="font-bold block">
              {uiText("Document ready for integration.")}
            </strong>
            <p className="mt-1 text-emerald-800">
              {file.name} ({documentType}) passed local validation. No file has
              been uploaded to the server yet.
            </p>
          </div>
        )}
      </div>
    </section>
  );
}
