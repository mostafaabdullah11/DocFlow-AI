
import { useCallback } from "react";

import { Link } from "react-router-dom";

import LiveDocumentActivity from "./LiveDocumentActivity";

import {
  useWorkspaceResource,
} from "./WorkspaceUI";

import {
  workspaceApi,
  isLiveWorkspace,
} from "../../services/workspaceService";

import type {
  ValidationIssue,
} from "../../services/workspaceService";


export function fieldIssues(
  issues: ValidationIssue[],
  field: string,
  index?: number,
): ValidationIssue[] {

  return issues.filter(issue => {

    const key =
      issue.field_key.replace(/^header\./, "");

    if (index === undefined) {

      return key === field

        || (
          field === "invoice_number"
          || field === "po_number"
        ) && key === "number"

        || (
          field === "invoice_date"
          || field === "order_date"
        ) && key === "date";
    }

    const match =
      /^(?:items|line_items)(?:\[(\d+)\]|\.(\d+))(?:\.(.+))?$/
        .exec(key);

    if (match) {

      return Number(
        match[1] ?? match[2]
      ) === index

        && (
          !match[3]
          || match[3] === field
        );
    }

    return issue.line_no === index + 1

      && (
        !key
        || key === "document"
        || key === "line_items"
        || key === "items"
        || key === field
      );
  });
}


export function issueStyle(
  issues: ValidationIssue[],
) {

  return issues.length

    ? {
        outline: `2px solid ${
          issues.some(i =>
            i.severity === "ERROR"
          )
            ? "#b42318"
            : "#a15c00"
        }`,

        outlineOffset: 2,
      }

    : undefined;
}


export function IssueHint({
  issues,
}: {
  issues: ValidationIssue[];
}) {

  if (!issues.length) {
    return null;
  }

  return (

    <span
      style={{
        color:
          issues.some(i =>
            i.severity === "ERROR"
          )
            ? "#b42318"
            : "#a15c00",
        fontSize: 12,
      }}
    >

      {issues.map(issue => (

        <small
          key={issue.id}
          style={{
            display: "block",
          }}
        >

          {issue.severity}: {issue.message}

          {
            issue.acknowledged
              ? " (acknowledged)"
              : ""
          }

        </small>

      ))}

    </span>
  );
}


export function OcrTextPanel({
  id,
  revision,
}: {
  id: string;
  revision: string;
}) {

  return (

    <>

      {isLiveWorkspace && (

        <section className="aries-panel">

          <div className="aries-panel-header">

            <div>

              <span className="aries-eyebrow">
                HUMAN AUTHORIZATION
              </span>

              <h3>
                Approval workflow
              </h3>

            </div>

          </div>

          <p className="local-muted">
            Review approval requirements, completed
            steps, risk restrictions and rejection
            reasons before authorizing this document.
          </p>

          <p className="local-muted">
            Save any pending corrections before
            opening the approval workspace.
          </p>

          <Link
            className="aries-btn aries-btn--primary"
            to={`/documents?approval=${encodeURIComponent(id)}`}
          >
            Open approval workflow
          </Link>

        </section>

      )}

      <OcrTextContent
        key={`${id}:${revision}`}
        id={id}
      />

      {isLiveWorkspace && (

        <LiveDocumentActivity
          key={id}
          id={id}
        />

      )}

    </>
  );
}


function OcrTextContent({
  id,
}: {
  id: string;
}) {

  const load = useCallback(
    (signal: AbortSignal) =>
      workspaceApi.ocrText(
        id,
        signal,
      ),
    [id],
  );

  const resource =
    useWorkspaceResource(load);

  return (

    <section className="aries-panel">

      <div className="aries-panel-header">

        <div>

          <span className="aries-eyebrow">
            AI OUTPUT
          </span>

          <h3>
            OCR / extracted text
          </h3>

        </div>

      </div>

      <p className="local-muted">

        Read-only source text from the latest
        extraction, including embedded PDF text
        when available.

      </p>

      {resource.loading ? (

        <p role="status">
          Loading extracted text...
        </p>

      ) : resource.error ? (

        <>

          <p
            className="local-message local-message--error"
            role="alert"
          >
            {resource.error}
          </p>

          <button
            type="button"
            className="aries-btn aries-btn--outline"
            onClick={resource.refresh}
          >
            Retry text
          </button>

        </>

      ) : resource.data?.text?.trim() ? (

        <pre
          tabIndex={0}
          dir="auto"
          aria-label="Extracted document text"
          style={{
            maxHeight: 360,
            overflow: "auto",
            whiteSpace: "pre-wrap",
            overflowWrap: "anywhere",
            padding: 12,
            border: "1px solid #dce4e1",
            borderRadius: 8,
            fontSize: 13,
          }}
        >
          {resource.data.text}
        </pre>

      ) : (

        <p className="local-muted">
          No extracted text is stored for this document.
        </p>
      )}

    </section>
  );
}


export function DuplicateIdentity({
  id,
}: {
  id: string;
}) {

  const load = useCallback(
    (signal: AbortSignal) =>
      workspaceApi.get(
        id,
        signal,
      ),
    [id],
  );

  const resource =
    useWorkspaceResource(load);

  if (resource.loading) {

    return (

      <p className="local-muted">
        Loading matched invoice details...
      </p>
    );
  }

  if (resource.error) {

    return (

      <div>

        <p className="local-muted">
          Matched invoice details unavailable.
        </p>

        <button
          type="button"
          className="aries-btn aries-btn--outline"
          onClick={resource.refresh}
        >
          Retry details
        </button>

      </div>
    );
  }

  const invoice =
    resource.data?.extraction?.invoice;

  return (

    <dl className="local-metadata">

      <div>

        <dt>
          Matched invoice number
        </dt>

        <dd>
          {
            invoice?.invoice_number
            || "Not available"
          }
        </dd>

      </div>

      <div>

        <dt>
          Matched supplier
        </dt>

        <dd dir="auto">
          {
            invoice?.supplier_name
            || "Not available"
          }
        </dd>

      </div>

    </dl>
  );
}
