import {
  useCallback,
  useState,
} from "react";

import {
  Link,
  useParams,
} from "react-router-dom";

import AriesWorkspace from "../components/layout/AriesWorkspace";

import DocumentViewer from "../components/workspace/DocumentViewer";

import {
  ResourceMessage,
  StatusPill,
  WorkspaceNotice,
  useWorkspaceResource,
} from "../components/workspace/WorkspaceUI";

import {
  dateLabel,
  errorMessage,
  sizeLabel,
  statusLabel,
  workspaceApi,
} from "../services/workspaceService";

import type {
  LocalDocument,
  DocumentChecks,
} from "../services/workspaceService";


function DocumentMetadata({
  document,
}: {
  document: LocalDocument;
}) {

  const extraction = document.extraction;

  const data =
    document.document_type === "INVOICE"
      ? extraction?.invoice
      : extraction?.purchase_order;

  const number =
    data && "invoice_number" in data
      ? data.invoice_number
      : data && "po_number" in data
        ? data.po_number
        : null;

  const fields = [
    {
      label: "File name",
      value: document.file_name,
    },
    {
      label: "Document type",
      value:
        document.document_type === "INVOICE"
          ? "Invoice"
          : "Purchase Order",
    },
    {
      label: "File size",
      value: sizeLabel(document.file_size),
    },
    {
      label: "Pages",
      value: String(document.page_count),
    },
    {
      label: "Uploaded",
      value: dateLabel(document.created_at),
    },
    {
      label: "Document number",
      value: number || "Not available",
    },
    {
      label: "Supplier",
      value:
        data?.supplier_name || "Not available",
    },
    {
      label: "Total amount",
      value:
        data?.total_amount !== null &&
        data?.total_amount !== undefined
          ? `${data.total_amount} ${data.currency ?? ""}`
          : "Not available",
    },
  ];

  return (
    <section className="aries-panel">

      <div className="aries-panel-header">

        <div>
          <span className="aries-eyebrow">
            DOCUMENT INFORMATION
          </span>

          <h3>Details</h3>
        </div>

        <StatusPill status={document.status} />

      </div>

      <dl className="local-metadata">

        {fields.map(field => (

          <div key={field.label}>

            <dt>
              {field.label}
            </dt>

            <dd>
              {field.value}
            </dd>

          </div>

        ))}

      </dl>

      {!extraction && (

        <div className="local-notice">

          <strong>
            Extraction pending
          </strong>

          <span>
            The original file is available.
            AI-extracted information has not
            been attached yet.
          </span>

        </div>

      )}

      {document.is_fixture && (

        <div className="local-notice">

          <strong>Sample data</strong>

          <span>
            This document contains prepared development
            data, not real AI extraction results.
          </span>

        </div>

      )}

    </section>
  );
}


function ChecksPanel({
  document,
  checks,
  refresh,
}: {
  document: LocalDocument;
  checks: DocumentChecks;
  refresh: () => void;
}) {

  const [note, setNote] =
    useState("");

  const [busy, setBusy] =
    useState("");

  const [error, setError] =
    useState("");

  const locked =
    document.status === "APPROVED" ||
    document.status === "DUPLICATE";


  async function acknowledge(
    id: string,
    severity: string,
  ) {

    if (busy) return;

    if (
      severity === "ERROR" &&
      !note.trim()
    ) {

      setError(
        "Enter an acknowledgement note.",
      );

      return;
    }

    setBusy(id);
    setError("");

    try {

      await workspaceApi.acknowledge(
        id,
        note,
      );

      setNote("");

      refresh();

    } catch (reason) {

      setError(
        errorMessage(reason),
      );

    } finally {

      setBusy("");

    }
  }


  async function resolve(
    id: string,
    resolution: "CONFIRMED" | "DISMISSED",
  ) {

    if (busy) return;

    if (!note.trim()) {

      setError(
        "Enter a duplicate resolution note.",
      );

      return;
    }

    setBusy(id);
    setError("");

    try {

      await workspaceApi.resolve(
        id,
        resolution,
        note,
      );

      setNote("");

      refresh();

    } catch (reason) {

      setError(
        errorMessage(reason),
      );

    } finally {

      setBusy("");

    }
  }


  return (
    <>

      <section className="aries-panel">

        <div className="aries-panel-header">

          <div>
            <span className="aries-eyebrow">
              FINANCIAL VALIDATION
            </span>

            <h3>Validation issues</h3>

            <p>
              Financial calculation checks
              and extraction warnings.
            </p>
          </div>

          <span className="aries-tag">
            {checks.issues.length} issues
          </span>

        </div>

        {!document.extraction ? (

          <div className="local-empty">
            Validation requires extracted document data.
          </div>

        ) : checks.issues.length === 0 ? (

          <div className="local-message local-message--success">
            No financial validation issues detected.
          </div>

        ) : (

          <div className="local-check-list">

            {checks.issues.map(issue => (

              <article
                key={issue.id}
                className={
                  `local-check local-check--${issue.severity.toLowerCase()}`
                }
              >

                <div className="local-check-heading">

                  <strong>
                    {issue.rule_code} · {issue.field_key}
                  </strong>

                  <span
                    className={
                      `local-status ${
                        issue.severity === "ERROR"
                          ? "local-status--failed"
                          : "local-status--pending_review"
                      }`
                    }
                  >
                    {issue.severity}
                  </span>

                </div>

                <p>{issue.message}</p>

                {issue.acknowledged ? (

                  <div>

                    <small>
                      Acknowledged
                      {issue.acknowledged_at
                        ? ` · ${dateLabel(issue.acknowledged_at)}`
                        : ""}
                    </small>

                    {issue.note && (
                      <p>Note: {issue.note}</p>
                    )}

                  </div>

                ) : (

                  <button
                    type="button"
                    className="aries-btn aries-btn--outline"
                    disabled={
                      locked || Boolean(busy)
                    }
                    onClick={() =>
                      acknowledge(
                        issue.id,
                        issue.severity,
                      )
                    }
                  >
                    {busy === issue.id
                      ? "Saving..."
                      : "Acknowledge"}
                  </button>

                )}

              </article>

            ))}

          </div>

        )}

      </section>

      <section className="aries-panel">

        <div className="aries-panel-header">

          <div>
            <span className="aries-eyebrow">
              DUPLICATE DETECTION
            </span>

            <h3>Potential duplicates</h3>

            <p>
              Matching invoice numbers and file hashes.
            </p>
          </div>

          <span className="aries-tag">
            {checks.duplicates.length} flags
          </span>

        </div>

        {checks.duplicates.length === 0 ? (

          <div className="local-empty">
            No potential duplicates detected.
          </div>

        ) : (

          <div className="local-check-list">

            {checks.duplicates.map(flag => (

              <article
                key={flag.id}
                className="local-check local-check--warning"
              >

                <div className="local-check-heading">

                  <strong>
                    {flag.matched_file_name}
                  </strong>

                  <StatusPill
                    status={flag.resolution}
                  />

                </div>

                <p>
                  Detection basis:{" "}
                  {flag.basis
                    .map(statusLabel)
                    .join(", ")}
                </p>

                <Link
                  className="local-document-link"
                  to={`/documents/${flag.matched_document_id}`}
                >
                  View matched document
                </Link>

                {flag.resolution === "UNRESOLVED" ? (

                  <div className="local-actions">

                    <button
                      type="button"
                      className="aries-btn aries-btn--outline"
                      disabled={Boolean(busy)}
                      onClick={() =>
                        resolve(flag.id, "DISMISSED")
                      }
                    >
                      Dismiss
                    </button>

                    <button
                      type="button"
                      className="local-danger-button"
                      disabled={
                        Boolean(busy) ||
                        document.status === "APPROVED"
                      }
                      onClick={() => {

                        if (
                          window.confirm(
                            "Confirm that this invoice is a duplicate?",
                          )
                        ) {

                          void resolve(
                            flag.id,
                            "CONFIRMED",
                          );

                        }

                      }}
                    >
                      Confirm duplicate
                    </button>

                  </div>

                ) : (

                  <div>
                    <small>
                      Resolution:{" "}
                      {statusLabel(flag.resolution)}
                    </small>

                    {flag.note && (
                      <p>Note: {flag.note}</p>
                    )}
                  </div>

                )}

              </article>

            ))}

          </div>

        )}

      </section>

      <section className="aries-panel">

        <label className="local-field">

          <span>
            Acknowledgement / resolution note
          </span>

          <textarea
            rows={3}
            value={note}
            maxLength={500}
            disabled={Boolean(busy)}
            placeholder="Enter the reason for your decision..."
            onChange={event =>
              setNote(event.target.value)
            }
          />

        </label>

        <p className="local-muted">
          Acknowledging an issue records your decision.
          It does not correct the underlying financial value.
        </p>

        {error && (

          <div
            className="local-message local-message--error"
            role="alert"
          >
            {error}
          </div>

        )}

      </section>

    </>
  );
}


export default function LocalDocumentDetailsPage() {

  const { id } = useParams<{
    id: string;
  }>();

  const documentId = id ?? "";

  const load = useCallback(
    async (signal: AbortSignal) => {

      const [document, checks] =
        await Promise.all([

          workspaceApi.get(
            documentId,
            signal,
          ),

          workspaceApi.checks(
            documentId,
            signal,
          ),

        ]);

      return {
        document,
        checks,
      };

    },

    [documentId],
  );

  const resource = useWorkspaceResource(load);


  return (
    <AriesWorkspace
      active="documents"
      title="Document details"
      description="Inspect the original file and document checks."
      action={
        <Link
          to="/documents"
          className="aries-btn aries-btn--outline"
        >
          Back to documents
        </Link>
      }
    >

      <WorkspaceNotice />

      <ResourceMessage
        loading={resource.loading}
        error={resource.error}
      >

        {resource.data && (

          <div className="local-details-grid">

            <DocumentViewer
              key={resource.data.document.document_id}
              document={resource.data.document}
            />

            <div className="local-details-column">

              <DocumentMetadata
                document={resource.data.document}
              />

              <ChecksPanel
                key={resource.data.document.document_id}
                document={resource.data.document}
                checks={resource.data.checks}
                refresh={resource.refresh}
              />

            </div>

          </div>

        )}

      </ResourceMessage>

    </AriesWorkspace>
  );
}