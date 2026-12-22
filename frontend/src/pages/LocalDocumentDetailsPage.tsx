import { useUiText } from "../context/LanguageContext";
import { useAuth } from "../context/AuthContext";
import { hasPermission } from "../types/auth";
import { useCallback, useState } from "react";

import { Link, useParams } from "react-router-dom";

import AriesWorkspace from "../components/layout/AriesWorkspace";
import DocumentViewer from "../components/workspace/DocumentViewer";

import {
  ResourceMessage,
  StatusPill,
  WorkspaceNotice,
  useWorkspaceResource,
} from "../components/workspace/WorkspaceUI";

import {
  DuplicateIdentity,
  fieldIssues,
  IssueHint,
  issueStyle,
} from "../components/workspace/ReviewExtras";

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
  checks,
}: {
  document: LocalDocument;
  checks: DocumentChecks;
}) {
  const uiText = useUiText();


  const extraction = document.extraction;

  const invoice = extraction?.invoice;

  const po = extraction?.purchase_order;

  const data = invoice ?? po;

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
      value:
        document.page_count === null
          ? "Unknown"
          : String(document.page_count),
    },

    {
      label: "Uploaded",
      value: dateLabel(document.created_at),
    },

    {
      label: "Document number",
      value:
        invoice?.invoice_number
        ?? po?.po_number
        ?? "Not available",
      key:
        document.document_type === "INVOICE"
          ? "invoice_number"
          : "po_number",
    },

    {
      label: "Supplier",
      value:
        data?.supplier_name || "Not available",
      key: "supplier_name",
    },

    {
      label: "Document date",
      value:
        invoice?.invoice_date
        ?? po?.order_date
        ?? "Not available",
      key:
        document.document_type === "INVOICE"
          ? "invoice_date"
          : "order_date",
    },

    {
      label: "Total amount",
      value:
        data?.total_amount != null
          ? `${data.total_amount} ${data.currency ?? ""}`
          : "Not available",
      key: "total_amount",
    },

    {
      label: "Extraction outcome",
      value:
        extraction?.outcome
          ? statusLabel(extraction.outcome)
          : "Not available",
    },

  ];

  const itemFields = [
    "description",
    "quantity",
    "unit_price",
    "line_total",
  ] as const;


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

        {fields.map(field => {

          const issues = field.key
            ? fieldIssues(checks.issues, field.key)
            : [];

          return (

            <div
              key={field.label}
              style={issueStyle(issues)}
            >

              <dt>{field.label}</dt>

              <dd>

                {field.value}

                <IssueHint issues={issues} />

              </dd>

            </div>

          );

        })}

      </dl>


      {!data && (

        <div className="local-notice">

          <strong>

            {extraction?.outcome === "FAILED"
              ? uiText("Extraction failed")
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

              <h3>{uiText("Line items")}</h3>

            </div>

          </div>

          {data.line_items.length ? (

            <div className="local-table-scroll">

              <table
                className="local-table"
                style={{ minWidth: 420 }}
              >

                <thead>

                  <tr>
                    <th>Description</th>
                    <th>Quantity</th>
                    <th>Unit price</th>
                    <th>{uiText("Total")}</th>
                  </tr>

                </thead>

                <tbody>

                  {data.line_items.map((item, index) => (

                    <tr key={index}>

                      {itemFields.map(field => {

                        const issues = fieldIssues(
                          checks.issues,
                          field,
                          index,
                        );

                        return (

                          <td
                            key={field}
                            style={issueStyle(issues)}
                          >

                            {item[field] ?? "—"}

                            <IssueHint issues={issues} />

                          </td>

                        );

                      })}

                    </tr>

                  ))}

                </tbody>

              </table>

            </div>

          ) : (

            <div className="local-empty">{uiText("No line items available.")}</div>

          )}

        </>

      )}


      {document.is_fixture && (

        <div className="local-notice">

          <strong>Sample data</strong>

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
  const uiText = useUiText();
  const { user } = useAuth();
  const canResolve = hasPermission(user, "flags:resolve");


  const [note, setNote] = useState("");

  const [busy, setBusy] = useState("");

  const [error, setError] = useState("");

  const locked =
    document.status === "APPROVED"
    || document.status === "DUPLICATE";

  const disabled =
    locked
    || document.status === "PROCESSING"
    || !!busy;

  const hasData = !!(
    document.extraction?.invoice
    || document.extraction?.purchase_order
  );


  async function execute(
    id: string,
    task: () => Promise<unknown>,
  ) {

    if (busy) return;

    setBusy(id);
    setError("");

    try {

      await task();

      setNote("");

      refresh();

    } catch (reason) {

      setError(errorMessage(reason));

    } finally {

      setBusy("");

    }

  }


  function acknowledge(
    id: string,
    severity: string,
  ) {

    if (
      severity === "ERROR"
      && !note.trim()
    ) {

      setError("Enter an acknowledgement note.");

      return;

    }

    void execute(
      id,
      () => workspaceApi.acknowledge(
        id,
        note,
      ),
    );

  }


  function resolve(
    id: string,
    resolution: "CONFIRMED" | "DISMISSED",
  ) {

    if (!note.trim()) {

      setError("Enter a duplicate resolution note.");

      return;

    }

    if (
      resolution === "CONFIRMED"
      && (
        locked
        || !window.confirm(
          "Confirm that this invoice is a duplicate?",
        )
      )
    ) {
      return;
    }

    void execute(
      id,
      () => workspaceApi.resolve(
        id,
        resolution,
        note,
      ),
    );

  }


  return (

    <>

      <section className="aries-panel">

        <div className="aries-panel-header">

          <div>

            <span className="aries-eyebrow">
              DOCUMENT CHECKS
            </span>

            <h3>
              Validation and duplicate checks
            </h3>

            <p>
              Run the business checks against the
              currently stored document data.
            </p>

          </div>

        </div>


        <button
          type="button"
          className="aries-btn aries-btn--outline"
          disabled={disabled}
          onClick={() => void execute(
            "refresh",
            () => workspaceApi.refreshChecks(
              document.document_id,
            ),
          )}
        >

          {busy === "refresh"
            ? "Checking document..."
            : "Run checks"}

        </button>


        <div
          className="local-form"
          style={{ marginTop: 18 }}
        >

          <label className="local-field">

            <span>
              Acknowledgement / resolution note
            </span>

            <textarea
              rows={3}
              value={note}
              maxLength={500}
              disabled={!!busy}
              placeholder="Enter the reason for your decision..."
              onChange={event =>
                setNote(event.target.value)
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
              hasData
                ? "local-message local-message--success"
                : "local-empty"
            }
          >

            {hasData
              ? "No stored validation issues. Run checks to verify the current data."
              : "Financial validation requires extracted document data."}

          </div>

        ) : (

          <div className="local-check-list">

            {checks.issues.map(issue => (

              <article
                key={issue.id}
                className={`local-check local-check--${issue.severity.toLowerCase()}`}
              >

                <div className="local-check-heading">

                  <strong>

                    {issue.rule_code} · {issue.field_key}

                    {issue.line_no
                      ? ` · Line ${issue.line_no}`
                      : ""}

                  </strong>

                  <span
                    className={`local-status ${
                      issue.severity === "ERROR"
                        ? "local-status--failed"
                        : "local-status--pending_review"
                    }`}
                  >
                    {issue.severity}
                  </span>

                </div>

                <p>{issue.message}</p>

                {issue.acknowledged ? (

                  <div>

                    <small>{uiText("Acknowledged")}{issue.acknowledged_at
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
                    disabled={disabled}
                    onClick={() => acknowledge(
                      issue.id,
                      issue.severity,
                    )}
                  >

                    {busy === issue.id
                      ? "Saving..."
                      : uiText("Acknowledge")}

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

        {!checks.duplicates.length ? (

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

                  <StatusPill status={flag.resolution} />

                </div>

                <DuplicateIdentity
                  id={flag.matched_document_id}
                />

                <p>

                  Detection basis:{" "}

                  {flag.basis.map(statusLabel).join(", ")}

                </p>

                <Link
                  className="local-document-link"
                  to={`/documents/${flag.matched_document_id}`}
                >{uiText("View matched document")}</Link>


                {flag.resolution === "UNRESOLVED" && canResolve ? (

                  <div className="local-actions">

                    <button
                      type="button"
                      className="aries-btn aries-btn--outline"
                      disabled={
                        !!busy
                        || document.status === "PROCESSING"
                      }
                      onClick={() => resolve(
                        flag.id,
                        "DISMISSED",
                      )}
                    >{uiText("Dismiss")}</button>

                    <button
                      type="button"
                      className="local-danger-button"
                      disabled={disabled}
                      onClick={() => resolve(
                        flag.id,
                        "CONFIRMED",
                      )}
                    >{uiText("Confirm duplicate")}</button>

                  </div>

                ) : (

                  <div>

                    <small>

                      Resolution:{" "}

                      {statusLabel(flag.resolution)}

                    </small>

                    {flag.resolved_at && (

                      <small className="local-muted">

                        {" "}Resolved on{" "}

                        {dateLabel(flag.resolved_at)}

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

  const {
    id = "",
  } = useParams<{ id: string }>();

  const load = useCallback(
    async (signal: AbortSignal) => {

      if (!id) {

        throw new Error(
          "Document ID is missing.",
        );

      }

      const [
        document,
        checks,
      ] = await Promise.all([

        workspaceApi.get(id, signal),

        workspaceApi.checks(id, signal),

      ]);

      return {
        document,
        checks,
      };

    },
    [id],
  );

  const resource = useWorkspaceResource(load);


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
                checks={resource.data.checks}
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