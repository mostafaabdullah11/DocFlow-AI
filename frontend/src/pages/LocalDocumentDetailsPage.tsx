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

  const extraction =
    document.extraction;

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

  const businessDate =
    data && "invoice_date" in data
      ? data.invoice_date
      : data && "order_date" in data
        ? data.order_date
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
      value: sizeLabel(
        document.file_size,
      ),
    },

    {
      label: "Pages",
      value:
        document.page_count === null
          ? "Unknown"
          : String(document.page_count),
    },

    {
      label: "Uploaded",
      value: dateLabel(
        document.created_at,
      ),
    },

    {
      label: "Document number",
      value:
        number || "Not available",
    },

    {
      label: "Supplier",
      value:
        data?.supplier_name
        || "Not available",
    },

    {
      label: "Document date",
      value:
        businessDate
        || "Not available",
    },

    {
      label: "Total amount",
      value:
        data?.total_amount !== null
        && data?.total_amount !== undefined
          ? `${data.total_amount} ${data.currency ?? ""}`
          : "Not available",
    },

    {
      label: "Extraction outcome",
      value:
        extraction?.outcome
          ? statusLabel(
              extraction.outcome,
            )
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

        <StatusPill
          status={document.status}
        />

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

      {!data && (

        <div className="local-notice">

          <strong>

            {extraction?.outcome === "FAILED"
              ? "Extraction failed"
              : "Extraction pending"}

          </strong>

          <span>

            The original file is available.
            Structured document data has not
            been completed yet.

          </span>

        </div>

      )}

      {data && (

        <>

          <div className="aries-panel-header">

            <div>

              <span className="aries-eyebrow">
                STORED DATA
              </span>

              <h3>Line items</h3>

            </div>

          </div>

          {data.line_items.length ? (

            <div className="local-table-scroll">

              <table
                className="local-table"
                style={{
                  minWidth: 420,
                }}
              >

                <thead>

                  <tr>
                    <th>Description</th>
                    <th>Quantity</th>
                    <th>Unit price</th>
                    <th>Total</th>
                  </tr>

                </thead>

                <tbody>

                  {data.line_items.map(
                    (item, index) => (

                      <tr key={index}>

                        <td>
                          {item.description || "—"}
                        </td>

                        <td>
                          {item.quantity ?? "—"}
                        </td>

                        <td>
                          {item.unit_price ?? "—"}
                        </td>

                        <td>
                          {item.line_total ?? "—"}
                        </td>

                      </tr>

                    ),
                  )}

                </tbody>

              </table>

            </div>

          ) : (

            <div className="local-empty">
              No line items available.
            </div>

          )}

        </>

      )}

      {document.is_fixture && (

        <div className="local-notice">

          <strong>
            Sample data
          </strong>

          <span>

            This document contains development
            fixture data, not real AI results.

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
    document.status === "APPROVED"
    || document.status === "DUPLICATE";

  const hasExtractedData =
    Boolean(
      document.extraction?.invoice
      || document.extraction?.purchase_order,
    );


  async function recheck() {

    if (busy || locked) return;

    setBusy("refresh");
    setError("");

    try {

      await workspaceApi.refreshChecks(
        document.document_id,
      );

      refresh();

    } catch (reason) {

      setError(
        errorMessage(reason),
      );

    } finally {

      setBusy("");

    }
  }


  async function acknowledge(
    id: string,
    severity: string,
  ) {

    if (busy || locked) return;

    if (
      severity === "ERROR"
      && !note.trim()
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
    resolution:
      | "CONFIRMED"
      | "DISMISSED",
  ) {

    if (busy) return;

    if (!note.trim()) {

      setError(
        "Enter a duplicate resolution note.",
      );

      return;

    }

    if (
      resolution === "CONFIRMED"
      && document.status === "APPROVED"
    ) {

      setError(
        "Approved documents cannot be marked as duplicates.",
      );

      return;

    }

    if (
      resolution === "CONFIRMED"
      && !window.confirm(
        "Confirm that this invoice is a duplicate?",
      )
    ) {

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
              DOCUMENT CHECKS
            </span>

            <h3>Validation and duplicate checks</h3>

            <p>

              Run the business checks against the
              currently stored document data.

            </p>

          </div>

        </div>

        <button
          type="button"
          className="aries-btn aries-btn--outline"
          disabled={
            Boolean(busy)
            || locked
            || document.status === "PROCESSING"
          }
          onClick={recheck}
        >

          {busy === "refresh"
            ? "Checking document..."
            : "Run checks"}

        </button>

        <div
          className="local-form"
          style={{
            marginTop: 18,
          }}
        >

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
                setNote(
                  event.target.value,
                )
              }
            />

          </label>

        </div>

        <p className="local-muted">

          Acknowledging an issue does not
          correct the underlying financial value.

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

      <section className="aries-panel">

        <div className="aries-panel-header">

          <div>

            <span className="aries-eyebrow">
              FINANCIAL VALIDATION
            </span>

            <h3>Validation issues</h3>

          </div>

          <span className="aries-tag">
            {checks.issues.length} issues
          </span>

        </div>

        {!checks.issues.length ? (

          <div
            className={
              hasExtractedData
                ? "local-message local-message--success"
                : "local-empty"
            }
          >

            {hasExtractedData
              ? "No stored validation issues. Run checks to verify the current data."
              : "Financial validation requires extracted document data."}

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

                    {issue.line_no
                      ? ` · Line ${issue.line_no}`
                      : ""}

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

                <p>
                  {issue.message}
                </p>

                {issue.acknowledged ? (

                  <div>

                    <small>

                      Acknowledged

                      {issue.acknowledged_at
                        ? ` · ${dateLabel(issue.acknowledged_at)}`
                        : ""}

                    </small>

                    {issue.note && (

                      <p>
                        Note: {issue.note}
                      </p>

                    )}

                  </div>

                ) : (

                  <button
                    type="button"
                    className="aries-btn aries-btn--outline"
                    disabled={
                      locked
                      || Boolean(busy)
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

              Matching invoice numbers
              and original file hashes.

            </p>

          </div>

          <span className="aries-tag">
            {checks.duplicates.length} flags
          </span>

        </div>

        {checks.duplicates.length === 0 ? (

          <div className="local-empty">

            No stored duplicate flags
            for this document.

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
                        resolve(
                          flag.id,
                          "DISMISSED",
                        )
                      }
                    >
                      Dismiss
                    </button>

                    <button
                      type="button"
                      className="local-danger-button"
                      disabled={
                        Boolean(busy)
                        || document.status === "APPROVED"
                      }
                      onClick={() =>
                        resolve(
                          flag.id,
                          "CONFIRMED",
                        )
                      }
                    >
                      Confirm duplicate
                    </button>

                  </div>

                ) : (

                  <div>

                    <small>

                      Resolution:{" "}

                      {statusLabel(
                        flag.resolution,
                      )}

                    </small>

                    {flag.resolved_at && (

                      <small className="local-muted">

                        Resolved on{" "}

                        {dateLabel(
                          flag.resolved_at,
                        )}

                      </small>

                    )}

                    {flag.note && (

                      <p>
                        Note: {flag.note}
                      </p>

                    )}

                  </div>

                )}

              </article>

            ))}

          </div>

        )}

      </section>

    </>
  );
}


export default function LocalDocumentDetailsPage() {

  const { id } =
    useParams<{ id: string }>();

  const documentId =
    id ?? "";

  const load = useCallback(
    async (signal: AbortSignal) => {

      if (!documentId) {

        throw new Error(
          "Document ID is missing.",
        );

      }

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

  const resource =
    useWorkspaceResource(load);


  return (
    <AriesWorkspace
      active="documents"
      title="Document details"
      description="Inspect the original file and stored document checks."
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