import {
  useRef,
  useState,
} from "react";

import type {
  DragEvent,
  FormEvent,
} from "react";

import { Link } from "react-router-dom";

import AriesWorkspace from "../components/layout/AriesWorkspace";

import {
  WorkspaceNotice,
  StatusPill,
} from "../components/workspace/WorkspaceUI";

import {
  errorMessage,
  isLiveWorkspace,
  sizeLabel,
  workspaceApi,
} from "../services/workspaceService";

import type {
  LocalDocument,
} from "../services/workspaceService";

import type {
  DocumentType,
} from "../types/documents";


const MAX_SIZE =
  10 * 1024 * 1024;


const MIME_TYPES: Record<string, string> = {
  ".pdf": "application/pdf",
  ".jpg": "image/jpeg",
  ".jpeg": "image/jpeg",
  ".png": "image/png",
};


export default function LocalUploadPage() {

  const input =
    useRef<HTMLInputElement>(null);

  const [type, setType] =
    useState<DocumentType>("INVOICE");

  const [file, setFile] =
    useState<File | null>(null);

  const [busy, setBusy] =
    useState(false);

  const [dragging, setDragging] =
    useState(false);

  const [error, setError] =
    useState("");

  const [result, setResult] =
    useState<LocalDocument | null>(null);


  function choose(
    selected?: File,
  ) {

    if (busy || !selected) return;

    setError("");
    setResult(null);
    setFile(null);

    const extension = selected.name
      .slice(
        selected.name.lastIndexOf("."),
      )
      .toLowerCase();

    const expectedMime =
      MIME_TYPES[extension];

    if (
      !expectedMime
      || (
        selected.type
        && selected.type !== expectedMime
      )
    ) {

      setError(
        "Choose a PDF, JPG, JPEG or PNG file.",
      );

      return;

    }

    if (
      selected.size === 0
      || selected.size > MAX_SIZE
    ) {

      setError(
        "File size must be between 1 byte and 10 MB.",
      );

      return;

    }

    setFile(

      selected.type
        ? selected
        : new File(
            [selected],
            selected.name,
            {
              type: expectedMime,
              lastModified: selected.lastModified,
            },
          ),

    );

  }


  function onDrop(
    event: DragEvent<HTMLDivElement>,
  ) {

    event.preventDefault();

    setDragging(false);

    if (!busy) {

      choose(
        event.dataTransfer.files[0],
      );

    }

  }


  function remove() {

    setFile(null);
    setError("");

    if (input.current) {

      input.current.value = "";

    }

  }


  async function submit(
    event: FormEvent<HTMLFormElement>,
  ) {

    event.preventDefault();

    if (
      !file
      || busy
    ) return;

    setBusy(true);
    setError("");
    setResult(null);

    try {

      const uploaded =
        await workspaceApi.upload(
          file,
          type,
        );

      setResult(uploaded);

      remove();

    } catch (reason) {

      setError(
        errorMessage(reason),
      );

    } finally {

      setBusy(false);

    }

  }


  return (
    <AriesWorkspace
      active="upload"
      title="Upload Document"
      description="Add invoices and purchase orders to your workspace."
    >

      <WorkspaceNotice />

      <section className="aries-panel">

        <div className="aries-panel-header">

          <div>

            <span className="aries-eyebrow">
              DOCUMENT UPLOAD
            </span>

            <h3>Select a document</h3>

            <p>

              {isLiveWorkspace

                ? "Files are stored in PostgreSQL and scheduled for background extraction."

                : "Files are stored temporarily for development."}

            </p>

          </div>

        </div>

        <form
          className="local-form"
          onSubmit={submit}
        >

          <label className="local-field">

            <span>
              Document type
            </span>

            <select
              value={type}
              disabled={busy}
              onChange={event => {

                setType(
                  event.target.value as DocumentType,
                );

                setResult(null);

              }}
            >

              <option value="INVOICE">
                Invoice
              </option>

              <option value="PO">
                Purchase Order
              </option>

            </select>

          </label>

          <div
            className={
              `local-dropzone ${
                dragging
                  ? "local-dropzone--active"
                  : ""
              }`
            }
            onDragOver={event => {

              event.preventDefault();

              if (!busy) {
                setDragging(true);
              }

            }}
            onDragLeave={() =>
              setDragging(false)
            }
            onDrop={onDrop}
          >

            <div className="local-upload-icon">
              ↑
            </div>

            <h3>

              Drag and drop your document here

            </h3>

            <p>

              Or select a file from your computer.

            </p>

            <input
              ref={input}
              type="file"
              accept=".pdf,.jpg,.jpeg,.png"
              aria-label="Choose document"
              disabled={busy}
              className="local-file-input"
              onChange={event => {

                choose(
                  event.target.files?.[0],
                );

                event.target.value = "";

              }}
            />

            <button
              type="button"
              className="aries-btn aries-btn--primary"
              disabled={busy}
              onClick={() =>
                input.current?.click()
              }
            >
              Browse files
            </button>

            <small>

              PDF, JPG, JPEG, PNG · 10 MB maximum
              · 10 PDF pages maximum

            </small>

          </div>

          {file && (

            <div className="local-selected-file">

              <div>

                <strong>
                  {file.name}
                </strong>

                <small>
                  {sizeLabel(file.size)}
                </small>

              </div>

              <button
                type="button"
                className="aries-btn aries-btn--outline"
                disabled={busy}
                onClick={remove}
              >
                Remove file
              </button>

            </div>

          )}

          {error && (

            <div
              className="local-message local-message--error"
              role="alert"
            >
              {error}
            </div>

          )}

          <button
            type="submit"
            className="aries-btn aries-btn--primary aries-btn--full"
            disabled={!file || busy}
          >

            {busy
              ? "Uploading document..."
              : "Upload document"}

          </button>

        </form>

        {result && (

          <div
            className="local-message local-message--success"
            role="status"
          >

            <strong>
              Document uploaded successfully.
            </strong>

            <p>
              {result.file_name}
            </p>

            <StatusPill
              status={result.status}
            />

            <p>

              {isLiveWorkspace

                ? "Your file is stored in PostgreSQL. Open the review workspace to track extraction or start it manually if needed."

                : "The original file is stored temporarily in memory."}

            </p>

            <div className="local-actions">

              <Link
                to={`/documents/${result.document_id}`}
                className="aries-btn aries-btn--outline"
              >
                Open document
              </Link>

              {isLiveWorkspace && (

                <Link
                  to={`/documents/${result.document_id}/review`}
                  className="aries-btn aries-btn--primary"
                >
                  Track extraction & review
                </Link>

              )}

            </div>

          </div>

        )}

      </section>

    </AriesWorkspace>
  );

}