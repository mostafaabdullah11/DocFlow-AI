import { useCallback } from "react";

import {
  Link,
  useSearchParams,
} from "react-router-dom";

import AriesWorkspace from "../components/layout/AriesWorkspace";

import {
  ResourceMessage,
  StatusPill,
  WorkspaceNotice,
  useWorkspaceResource,
} from "../components/workspace/WorkspaceUI";

import {
  dateLabel,
  sizeLabel,
  statusLabel,
  STATUS_OPTIONS,
  workspaceApi,
} from "../services/workspaceService";

import type {
  Bucket,
} from "../services/workspaceService";

import type {
  DocumentType,
  DocumentStatus,
} from "../types/documents";


const PAGE_SIZE = 5;

const BUCKETS: Bucket[] = [
  "processed",
  "review",
  "duplicates",
  "warnings",
];


const BUCKET_LABELS: Record<Bucket, string> = {
  processed: "Processed documents",
  review: "Awaiting review",
  duplicates: "Potential duplicates",
  warnings: "Validation warnings",
};


export default function LocalDocumentsPage() {

  const [params, setParams] =
    useSearchParams();

  const search =
    params.get("search") ?? "";

  const rawType =
    params.get("type");

  const rawStatus =
    params.get("status");

  const rawBucket =
    params.get("bucket");

  const type =
    rawType === "INVOICE" ||
    rawType === "PO"
      ? rawType as DocumentType
      : undefined;

  const status =
    STATUS_OPTIONS.includes(
      rawStatus as DocumentStatus,
    )
      ? rawStatus as DocumentStatus
      : undefined;

  const bucket =
    BUCKETS.includes(
      rawBucket as Bucket,
    )
      ? rawBucket as Bucket
      : undefined;

  const from =
    params.get("from") ?? "";

  const to =
    params.get("to") ?? "";

  const page = Math.min(
    1000000,
    Math.max(
      1,
      Number.parseInt(
        params.get("page") ?? "1",
        10,
      ) || 1,
    ),
  );


  function update(
    key: string,
    value: string,
  ) {

    setParams(
      current => {

        const next =
          new URLSearchParams(current);

        if (value) {

          next.set(key, value);

        } else {

          next.delete(key);

        }

        if (key !== "page") {

          next.delete("page");

        }

        return next;

      },
      {
        replace: key === "search",
      },
    );
  }


  const load = useCallback(
    (signal: AbortSignal) =>

      workspaceApi.list(
        {
          page,
          page_size: PAGE_SIZE,
          search,
          document_type: type,
          status,
          bucket,
          date_from: from || undefined,
          date_to: to || undefined,
        },
        signal,
      ),

    [
      page,
      search,
      type,
      status,
      bucket,
      from,
      to,
    ],
  );


  const resource =
    useWorkspaceResource(load);

  const total =
    resource.data?.total ?? 0;

  const pages = Math.max(
    1,
    Math.ceil(
      total / PAGE_SIZE,
    ),
  );

  const first =
    resource.data?.items.length
      ? (page - 1) * PAGE_SIZE + 1
      : 0;

  const last =
    resource.data?.items.length
      ? first + resource.data.items.length - 1
      : 0;


  return (
    <AriesWorkspace
      active="documents"
      title="Documents"
      description="Search, organize and view your workspace documents."
      action={
        <Link
          to="/upload"
          className="aries-btn aries-btn--primary"
        >
          Upload Document
        </Link>
      }
    >

      <WorkspaceNotice />

      <section className="aries-panel">

        <div className="aries-panel-header">

          <div>

            <span className="aries-eyebrow">
              DOCUMENT LIBRARY
            </span>

            <h3>All documents</h3>

            <p>
              Search files, document numbers
              and suppliers.
            </p>

          </div>

          <div className="local-actions">

            <button
              type="button"
              className="aries-btn aries-btn--outline"
              onClick={resource.refresh}
              disabled={resource.loading}
            >
              Refresh
            </button>

            <Link
              to="/export"
              className="aries-btn aries-btn--outline"
            >
              Export
            </Link>

          </div>

        </div>

        {bucket && (

          <div className="local-notice">

            <strong>
              {BUCKET_LABELS[bucket]}
            </strong>

            <button
              type="button"
              className="aries-btn aries-btn--outline"
              onClick={() =>
                update("bucket", "")
              }
            >
              Clear filter
            </button>

          </div>

        )}

        <div className="local-filters">

          <label className="local-field">

            <span>Search</span>

            <input
              value={search}
              maxLength={255}
              placeholder="Filename, number or supplier..."
              onChange={event =>
                update(
                  "search",
                  event.target.value,
                )
              }
            />

          </label>

          <label className="local-field">

            <span>Document type</span>

            <select
              value={type ?? ""}
              onChange={event =>
                update(
                  "type",
                  event.target.value,
                )
              }
            >

              <option value="">
                All types
              </option>

              <option value="INVOICE">
                Invoice
              </option>

              <option value="PO">
                Purchase Order
              </option>

            </select>

          </label>

          <label className="local-field">

            <span>Status</span>

            <select
              value={status ?? ""}
              onChange={event =>
                update(
                  "status",
                  event.target.value,
                )
              }
            >

              <option value="">
                All statuses
              </option>

              {STATUS_OPTIONS.map(item => (

                <option
                  key={item}
                  value={item}
                >
                  {statusLabel(item)}
                </option>

              ))}

            </select>

          </label>

          <label className="local-field">

            <span>Uploaded from</span>

            <input
              type="date"
              value={from}
              max={to || undefined}
              onChange={event =>
                update(
                  "from",
                  event.target.value,
                )
              }
            />

          </label>

          <label className="local-field">

            <span>Uploaded to</span>

            <input
              type="date"
              value={to}
              min={from || undefined}
              onChange={event =>
                update(
                  "to",
                  event.target.value,
                )
              }
            />

          </label>

          <button
            type="button"
            className="aries-btn aries-btn--outline"
            onClick={() =>
              setParams(
                new URLSearchParams(),
              )
            }
          >
            Reset filters
          </button>

        </div>

        <ResourceMessage
          loading={resource.loading}
          error={resource.error}
        >

          <div className="local-table-scroll">

            <table className="local-table">

              <thead>

                <tr>
                  <th>File name</th>
                  <th>Type</th>
                  <th>Status</th>
                  <th>Size</th>
                  <th>Uploaded</th>
                  <th>Action</th>
                </tr>

              </thead>

              <tbody>

                {resource.data?.items.map(document => (

                  <tr key={document.document_id}>

                    <td>

                      <Link
                        className="local-document-link"
                        to={`/documents/${document.document_id}`}
                      >
                        {document.file_name}
                      </Link>

                      {document.is_fixture && (

                        <small className="local-muted">
                          Sample document
                        </small>

                      )}

                    </td>

                    <td>

                      {document.document_type === "INVOICE"
                        ? "Invoice"
                        : "Purchase Order"}

                    </td>

                    <td>

                      <StatusPill
                        status={document.status}
                      />

                      {document.extraction?.outcome === "FAILED" && (
                        <small
                          className="local-muted"
                          style={{
                            color: "#b83b35",
                          }}
                        >
                          Extraction failed
                        </small>
                      )}

                      {document.extraction?.outcome === "PARTIAL" && (
                        <small className="local-muted">
                          Partial extraction
                        </small>
                      )}

                    </td>

                    <td>

                      {sizeLabel(
                        document.file_size,
                      )}

                    </td>

                    <td>

                      {dateLabel(
                        document.created_at,
                      )}

                    </td>

                    <td>

                      <Link
                        className="aries-btn aries-btn--outline"
                        to={`/documents/${document.document_id}`}
                      >
                        View
                      </Link>

                    </td>

                  </tr>

                ))}

              </tbody>

            </table>

          </div>

          {!resource.data?.items.length && (

            <div className="local-empty">

              <div>

                <p>
                  No documents match your filters.
                </p>

                {page > pages && (

                  <button
                    type="button"
                    className="aries-btn aries-btn--outline"
                    onClick={() =>
                      update(
                        "page",
                        String(pages),
                      )
                    }
                  >
                    Return to available page
                  </button>

                )}

              </div>

            </div>

          )}

          <div className="local-pagination">

            <span>

              Showing {first}–{last} of {total} documents

            </span>

            <div className="local-actions">

              <button
                type="button"
                className="aries-btn aries-btn--outline"
                disabled={page <= 1}
                onClick={() =>
                  update(
                    "page",
                    String(page - 1),
                  )
                }
              >
                Previous
              </button>

              <span>
                Page {page} of {pages}
              </span>

              <button
                type="button"
                className="aries-btn aries-btn--outline"
                disabled={page >= pages}
                onClick={() =>
                  update(
                    "page",
                    String(page + 1),
                  )
                }
              >
                Next
              </button>

            </div>

          </div>

        </ResourceMessage>

      </section>

    </AriesWorkspace>
  );
}