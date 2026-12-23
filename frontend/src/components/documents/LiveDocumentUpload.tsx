import { useUiText } from "../../context/LanguageContext";
import {
  useRef,
  useState,
} from "react";

import type {
  ChangeEvent,
  DragEvent,
} from "react";

import { Link } from "react-router-dom";

import {
  uploadStoredDocument,
} from "../../services/liveDocumentService";

import type {
  DocumentRecord,
  DocumentType,
} from "../../types/documents";


const MAX_BYTES = 10 * 1024 * 1024;

const EXTENSIONS = [
  ".pdf",
  ".jpg",
  ".jpeg",
  ".png",
];

const MIMES = [
  "application/pdf",
  "image/jpeg",
  "image/png",
];


export default function LiveDocumentUpload() {
  const uiText = useUiText();


  const input = useRef<HTMLInputElement>(null);

  const [file, setFile] = useState<File | null>(
    null
  );

  const [type, setType] = useState<DocumentType>(
    "INVOICE"
  );

  const [busy, setBusy] = useState(false);

  const [dragging, setDragging] = useState(false);

  const [error, setError] = useState("");

  const [stored, setStored] =
    useState<DocumentRecord | null>(null);


  // ======================================
  // FILE VALIDATION
  // ======================================

  function choose(selected?: File) {

    setStored(null);
    setError("");

    if (!selected) {
      return;
    }

    const ext = selected.name
      .slice(
        selected.name.lastIndexOf(".")
      )
      .toLowerCase();

    if (
      !EXTENSIONS.includes(ext) ||
      !MIMES.includes(selected.type)
    ) {

      setError(
        "Only PDF, JPG, JPEG, and PNG files are supported."
      );

      setFile(null);

      return;
    }

    if (
      selected.size === 0 ||
      selected.size > MAX_BYTES
    ) {

      setError(
        "Choose a non-empty file no larger than 10 MB."
      );

      setFile(null);

      return;
    }

    setFile(selected);
  }


  // ======================================
  // FILE INPUT
  // ======================================

  function onFileChange(
    event: ChangeEvent<HTMLInputElement>
  ) {

    choose(
      event.target.files?.[0]
    );

    event.target.value = "";
  }


  // ======================================
  // DRAG AND DROP
  // ======================================

  function onDrop(
    event: DragEvent<HTMLDivElement>
  ) {

    event.preventDefault();

    setDragging(false);

    choose(
      event.dataTransfer.files[0]
    );
  }


  // ======================================
  // SUBMIT
  // ======================================

  async function submit() {

    if (!file || busy) {
      return;
    }

    setBusy(true);
    setError("");
    setStored(null);

    try {

      const result = await uploadStoredDocument(
        file,
        type
      );

      setStored(result);
      setFile(null);

    } catch (caught) {

      setError(
        caught instanceof Error
          ? caught.message
          : "Upload failed."
      );

    } finally {

      setBusy(false);
    }
  }


  // ======================================
  // COMPONENT
  // ======================================

  return (
    <section className="aries-panel">

      <div className="aries-panel-header">
        <div>

          <span className="aries-eyebrow">{uiText("DOCUMENT UPLOAD")}</span>

          <h3>{uiText("Upload to your workspace")}</h3>

          <p>{uiText("Store an invoice or purchase order securely in PostgreSQL.")}</p>

        </div>
      </div>

      <div
        style={{
          display: "grid",
          gap: 18,
        }}
      >

        <label>

          <strong>{uiText("Document type")}</strong>

          <select
            aria-label={uiText("Document type")}
            value={type}
            onChange={event => {

              setType(
                event.target.value as DocumentType
              );

              setStored(null);
            }}
            disabled={busy}
            style={{
              display: "block",
              marginTop: 8,
              padding: 12,
              width: "100%",
              borderRadius: 10,
              border: "1px solid #d5dce5",
              background: "#fff",
            }}
          >
            <option value="INVOICE">{uiText("Invoice")}</option>

            <option value="PO">{uiText("Purchase Order")}</option>
          </select>

        </label>

        <div
          onDragOver={event => {
            event.preventDefault();
            setDragging(true);
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={onDrop}
          style={{
            border: (
              `2px dashed ${
                dragging
                  ? "#10a86d"
                  : "#cbd5e1"
              }`
            ),
            borderRadius: 16,
            background: (
              dragging
                ? "#edfaf4"
                : "#f8fafc"
            ),
            padding: 36,
            textAlign: "center",
          }}
        >

          <input
            ref={input}
            type="file"
            accept=".pdf,.jpg,.jpeg,.png"
            aria-label={uiText("Choose document")}
            style={{
              display: "none",
            }}
            onChange={onFileChange}
          />

          <p>
            <strong>{uiText("Drag and drop your document here")}</strong>
          </p>

          <p>{uiText("or select a file from your computer")}</p>

          <button
            className="aries-btn aries-btn--primary"
            type="button"
            disabled={busy}
            onClick={() => input.current?.click()}
          >{uiText("Browse files")}</button>

          <p
            style={{
              fontSize: 13,
              marginTop: 14,
            }}
          >{uiText("PDF, JPG, JPEG, PNG · Maximum 10 MB")}</p>

        </div>

        {file && (

          <div
            role="status"
            style={{
              display: "flex",
              alignItems: "center",
              gap: 12,
              flexWrap: "wrap",
            }}
          >

            <span>
              <strong>
                {file.name}
              </strong>

              {" — "}

              {(file.size / 1048576).toFixed(2)}{uiText(" MB")}</span>

            <button
              type="button"
              className="aries-btn"
              disabled={busy}
              onClick={() => {
                setFile(null);
                setStored(null);
              }}
            >{uiText("Remove file")}</button>

          </div>

        )}

        {error && (

          <p
            role="alert"
            style={{
              color: "#b42318",
            }}
          >
            {error}
          </p>

        )}

        <button
          type="button"
          className="aries-btn aries-btn--primary"
          disabled={!file || busy}
          onClick={submit}
        >
          {busy
            ? "Uploading..."
            : "Upload document"}
        </button>

        {stored && (

          <div
            role="status"
            style={{
              padding: 16,
              borderRadius: 12,
              background: "#eaf9f0",
            }}
          >

            <strong>{uiText("Document stored successfully.")}</strong>

            <p>
              {stored.file_name}{uiText(" was saved with status")}{" "}
              <strong>
                {stored.status}
              </strong>.
            </p>

            <p>{uiText("AI extraction has not started yet.")}</p>

            <Link to="/documents">{uiText("View your documents")}</Link>

          </div>

        )}

      </div>
    </section>
  );
}