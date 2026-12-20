import { useUiText } from "../context/LanguageContext";

import {
  useCallback,
  useRef,
  useState,
} from "react";

import type {
  DragEvent,
  FormEvent,
} from "react";

import { Link } from "react-router-dom";

import AriesWorkspace, {
  EnterpriseIcon,
} from "../components/layout/AriesWorkspace";

import Icon from "../components/common/Icon";

import DocumentTable from
  "../components/workspace/DocumentTable";

import {
  WorkspaceNotice,
  StatusPill,
  ResourceMessage,
  useWorkspaceResource,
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

const MAX_SIZE = 10 * 1024 * 1024;

const MIME_TYPES: Record<string, string> = {
  ".pdf": "application/pdf",
  ".jpg": "image/jpeg",
  ".jpeg": "image/jpeg",
  ".png": "image/png",
};

function DocumentTypeIcon({
  type,
}: {
  type: DocumentType;
}) {
  return (
    <svg
      width="17"
      height="17"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      {type === "INVOICE" ? (
        <path d="M6 3h9l4 4v14H6zM14 3v5h5M9 12h7M9 16h5" />
      ) : (
        <path d="M9 5H5v16h14V5h-4M9 3h6v4H9zM9 13l2 2 4-4M9 18h6" />
      )}
    </svg>
  );
}

export default function LocalUploadPage() {
  const uiText = useUiText();

  const input = useRef<HTMLInputElement>(null);

  const [type, setType] =
    useState<DocumentType>("INVOICE");

  const [file, setFile] =
    useState<File | null>(null);

  const [busy, setBusy] = useState(false);

  const [dragging, setDragging] = useState(false);

  const [error, setError] = useState("");

  const [result, setResult] =
    useState<LocalDocument | null>(null);

  const loadHistory = useCallback(
    (signal: AbortSignal) =>
      workspaceApi.list({
        page: 1,
        page_size: 10,
      }, signal),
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

    if (
      !expectedMime ||
      (selected.type && selected.type !== expectedMime)
    ) {
      setError("Choose a PDF, JPG, JPEG or PNG file.");
      return;
    }

    if (
      selected.size === 0 ||
      selected.size > MAX_SIZE
    ) {
      setError(
        "File size must be between 1 byte and 10 MB."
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
      const uploaded =
        await workspaceApi.upload(file, type);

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
      description="Upload financial documents."
    >

      <div className="df-upload-container">

        <WorkspaceNotice />

        <section className="df-card df-upload-card">

          <form onSubmit={submit}>

            <div className="df-upload-heading">

              <div>
                <h2>Upload Financial Document</h2>

                <p>
                  Supported: PDF, JPG, JPEG, PNG
                  · Max 10 MB · Max 10 PDF pages
                </p>
              </div>

              <div
                className="df-upload-switch"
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
                  <DocumentTypeIcon type="INVOICE" />{uiText("Invoice")}</button>

                <button
                  type="button"
                  className="df-upload-option"
                  aria-pressed={type === "PO"}
                  disabled={busy}
                  onClick={() => changeType("PO")}
                >
                  <DocumentTypeIcon type="PO" />{uiText("Purchase Order")}</button>

              </div>
            </div>

            <div
              className={`df-dropzone ${
                dragging ? "df-dropzone-active" : ""
              }`}
              onDragOver={event => {
                event.preventDefault();

                if (!busy) setDragging(true);
              }}
              onDragLeave={() => setDragging(false)}
              onDrop={onDrop}
            >

              <div className="df-upload-symbol">
                <EnterpriseIcon
                  name="arrow-up"
                  size={25}
                />
              </div>

              <h3>
                Drop your invoice or purchase order here,
                or{" "}
                <button
                  type="button"
                  className="df-browse-link"
                  disabled={busy}
                  onClick={() => input.current?.click()}
                >
                  browse files
                </button>
              </h3>

              <p>
                Upload documents for OCR,
                field extraction and financial validation.
              </p>

              <input
                ref={input}
                type="file"
                accept=".pdf,.jpg,.jpeg,.png"
                aria-label={uiText("Choose document")}
                disabled={busy}
                className="local-file-input"
                onChange={event => {
                  choose(event.target.files?.[0]);

                  event.target.value = "";
                }}
              />

              <div className="df-file-formats">
                <span>PDF</span>
                <span>JPG</span>
                <span>JPEG</span>
                <span>PNG</span>
              </div>

            </div>

            {file && (
              <div className="df-selected-document">

                <div className="df-file-icon">
                  <Icon name="file" size={23} />
                </div>

                <div className="df-selected-copy">

                  <strong>{file.name}</strong>

                  <small>
                    {sizeLabel(file.size)}
                    {" · "}
                    {type === "INVOICE"
                      ? uiText("Invoice")
                      : uiText("Purchase Order")}
                  </small>

                </div>

                <span className="df-ready-badge">
                  Ready to upload
                </span>

                <button
                  type="button"
                  className="df-icon-button"
                  disabled={busy}
                  onClick={remove}
                  aria-label={uiText("Remove file")}
                  title={uiText("Remove file")}
                >
                  <Icon name="x" size={19} />
                </button>

              </div>
            )}

            {error && (
              <div className="df-feedback df-feedback-error" role="alert">
                <Icon name="info" size={20} />

                <div>
                  <strong>Upload failed</strong>
                  <p>{error}</p>
                </div>
              </div>
            )}

            {busy && (
              <div className="df-feedback df-feedback-blue">

                <span className="local-spinner" />

                <div>
                  <strong>Uploading document...</strong>

                  <p>
                    Please keep this page open.
                  </p>
                </div>

              </div>
            )}

            <div className="df-upload-footer">

              <span>
                {file
                  ? "Your document is ready."
                  : "Select a document to continue."}
              </span>

              <button
                className="df-button df-button-primary"
                type="submit"
                disabled={!file || busy}
              >
                <EnterpriseIcon name="arrow-up" size={17} />

                {busy
                  ? "Uploading document..."
                  : "Upload document"}
              </button>

            </div>

          </form>

          {result && (
            <div
              className="df-feedback df-feedback-success"
              role="status"
            >

              <Icon name="check-circle" size={24} />

              <div className="df-upload-result">

                <strong>
                  Document uploaded successfully.
                </strong>

                <p>{result.file_name}</p>

                <StatusPill status={result.status} />

                <div className="df-actions">

                  <Link
                    className="df-button"
                    to={`/documents/${result.document_id}`}
                  >{uiText("Open document")}</Link>

                  {isLiveWorkspace && (
                    <Link
                      className="df-button df-button-primary"
                      to={`/documents/${result.document_id}/review`}
                    >
                      Track extraction & review
                    </Link>
                  )}

                </div>
              </div>
            </div>
          )}

        </section>

        <section className="df-card df-flush-card">

          <div className="df-section-heading df-padded-heading">

            <div>
              <h2>Recent Upload History</h2>
              <p>Latest 10 visible documents</p>
            </div>

            <Link className="df-text-link" to="/documents">{uiText("View all")}</Link>

          </div>

          <ResourceMessage
            loading={history.loading}
            error={history.error}
          >
            <DocumentTable
              documents={history.data?.items ?? []}
              compact
            />
          </ResourceMessage>

        </section>

      </div>
    </AriesWorkspace>
  );
}
