
import { useCallback } from "react";

import {
  Link,
  useSearchParams,
} from "react-router-dom";

import AriesWorkspace from
  "../components/layout/AriesWorkspace";

import Icon from "../components/common/Icon";

import DocumentTable from
  "../components/workspace/DocumentTable";

import {
  ResourceMessage,
  WorkspaceNotice,
  useWorkspaceResource,
} from "../components/workspace/WorkspaceUI";

import {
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
  const [params, setParams] = useSearchParams();

  const search = params.get("search") ?? "";

  const rawType = params.get("type");

  const rawStatus = params.get("status");

  const rawBucket = params.get("bucket");

  const type =
    rawType === "INVOICE" || rawType === "PO"
      ? rawType as DocumentType
      : undefined;

  const status =
    STATUS_OPTIONS.includes(rawStatus as DocumentStatus)
      ? rawStatus as DocumentStatus
      : undefined;

  const bucket =
    BUCKETS.includes(rawBucket as Bucket)
      ? rawBucket as Bucket
      : undefined;

  const from = params.get("from") ?? "";

  const to = params.get("to") ?? "";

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

  function update(key: string, value: string) {
    setParams(
      current => {
        const next = new URLSearchParams(current);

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
    [page, search, type, status, bucket, from, to],
  );

  const resource = useWorkspaceResource(load);

  const documents = resource.data?.items ?? [];

  const total = resource.data?.total ?? 0;

  const pages = Math.max(
    1,
    Math.ceil(total / PAGE_SIZE),
  );

  const first = documents.length
    ? (page - 1) * PAGE_SIZE + 1
    : 0;

  const last = documents.length
    ? first + documents.length - 1
    : 0;

  const title =
    bucket === "review"
      ? "AI Review Queue"
      : bucket === "duplicates"
        ? "Duplicate Detection"
        : bucket === "warnings"
          ? "Validation Center"
          : "Document Library";

  const filtered = Boolean(
    search || type || status || bucket || from || to
  );

  return (
    <AriesWorkspace
      active="documents"
      title={title}
      action={
        <Link
          to="/upload"
          className="df-button df-button-primary"
        >
          <Icon name="plus" size={17} />
          Upload Document
        </Link>
      }
    >

      <WorkspaceNotice />

      <section className="df-card df-flush-card">

        <div className="df-padded-heading df-section-heading">

          <div>
            <h2>{bucket ? BUCKET_LABELS[bucket] : "All Documents"}</h2>

            <p>
              Search and manage financial documents.
            </p>
          </div>

          <div className="df-actions">

            <button
              className="df-button"
              type="button"
              disabled={resource.loading}
              onClick={resource.refresh}
            >
              <Icon name="refresh" size={15} />
              Refresh
            </button>

            <Link
              to="/export"
              className="df-button"
            >
              <Icon name="arrow-down" size={15} />
              Export
            </Link>

          </div>
        </div>

        <div className="df-library-toolbar">

          <div className="df-toolbar-first">

            <label className="df-search-field">

              <Icon name="search" size={17} />

              <input
                aria-label="Search"
                value={search}
                maxLength={255}
                placeholder="Search documents, invoices, suppliers..."
                onChange={event =>
                  update("search", event.target.value)
                }
              />

            </label>

            <select
              aria-label="Document type"
              value={type ?? ""}
              onChange={event =>
                update("type", event.target.value)
              }
            >
              <option value="">All Types</option>
              <option value="INVOICE">Invoice</option>
              <option value="PO">Purchase Order</option>
            </select>

            <select
              aria-label="Status"
              value={status ?? ""}
              onChange={event =>
                update("status", event.target.value)
              }
            >
              <option value="">
                All Lifecycle Statuses
              </option>

              {STATUS_OPTIONS.map(item => (
                <option value={item} key={item}>
                  {statusLabel(item)}
                </option>
              ))}
            </select>

            {filtered && (
              <button
                type="button"
                className="df-text-link"
                onClick={() => setParams(new URLSearchParams())}
              >
                Reset filters
              </button>
            )}

          </div>

          <div className="df-toolbar-second">

            <label className="df-date-filter">
              <span>Uploaded from</span>

              <input
                aria-label="Uploaded from"
                type="date"
                value={from}
                max={to || undefined}
                onChange={event =>
                  update("from", event.target.value)
                }
              />
            </label>

            <label className="df-date-filter">
              <span>Uploaded to</span>

              <input
                aria-label="Uploaded to"
                type="date"
                value={to}
                min={from || undefined}
                onChange={event =>
                  update("to", event.target.value)
                }
              />
            </label>

            {bucket && (
              <button
                className="df-filter-chip"
                type="button"
                onClick={() => update("bucket", "")}
              >
                {BUCKET_LABELS[bucket]}
                <Icon name="x" size={13} />
              </button>
            )}

            <span className="df-results-count">
              Showing <strong>{total}</strong> documents
            </span>

          </div>
        </div>

        <ResourceMessage
          loading={resource.loading}
          error={resource.error}
        >

          <DocumentTable documents={documents} />

          {!documents.length && page > pages && (
            <div className="df-actions df-padded-heading">

              <button
                className="df-button"
                type="button"
                onClick={() =>
                  update("page", String(pages))
                }
              >
                Return to available page
              </button>

            </div>
          )}

          <footer className="df-table-pagination">

            <span>
              Showing {first}–{last} of {total} documents
            </span>

            <div className="df-actions">

              <button
                type="button"
                className="df-button"
                disabled={page <= 1}
                onClick={() =>
                  update("page", String(page - 1))
                }
              >
                <Icon name="chevron-left" size={15} />
                Previous
              </button>

              <span>Page {page} of {pages}</span>

              <button
                type="button"
                className="df-button"
                disabled={page >= pages}
                onClick={() =>
                  update("page", String(page + 1))
                }
              >
                Next
                <Icon name="chevron-right" size={15} />
              </button>

            </div>
          </footer>

        </ResourceMessage>

      </section>
    </AriesWorkspace>
  );
}
