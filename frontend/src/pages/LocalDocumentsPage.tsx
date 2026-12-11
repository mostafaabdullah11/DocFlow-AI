
import { useCallback } from "react";

import {
  Link,
  useSearchParams,
} from "react-router-dom";

import AriesWorkspace from
  "../components/layout/AriesWorkspace";

import Icon from "../components/common/Icon";

import DocumentTable, {
  documentInfo,
  EmptyDocuments,
} from "../components/workspace/DocumentTable";

import ApprovalWorkflowPanel, {
  ApprovalQueuePanel,
} from "../components/workspace/ApprovalWorkflowPanel";

import {
  ResourceMessage,
  WorkspaceNotice,
  StatusPill,
  useWorkspaceResource,
} from "../components/workspace/WorkspaceUI";

import {
  statusLabel,
  STATUS_OPTIONS,
  workspaceApi,
  isLiveWorkspace,
} from "../services/workspaceService";

import type {
  Bucket,
  LocalDocument,
} from "../services/workspaceService";

import type {
  DocumentType,
  DocumentStatus,
} from "../types/documents";

import { apiRequest } from "../services/api";
import { useAuth } from "../context/AuthContext";


type AdvancedDocument = LocalDocument & {
  risk_level?: string | null;
  language?: string | null;
  archived_at?: string | null;
  has_open_flags?: boolean;
};

type AdvancedList = {
  items: AdvancedDocument[];
  total: number;
  page: number;
  page_size: number;
};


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

const STATES: DocumentStatus[] = [
  ...new Set<DocumentStatus>([
    ...STATUS_OPTIONS,
    "REJECTED",
  ]),
];


export default function LocalDocumentsPage() {

  const { user } = useAuth();

  const [params, setParams] = useSearchParams();

  const get = (key: string) =>
    params.get(key) ?? "";

  const search = get("search");
  const rawType = get("type");
  const rawStatus = get("status");
  const rawBucket = get("bucket");

  const type =
    rawType === "INVOICE" || rawType === "PO"
      ? rawType as DocumentType
      : undefined;

  const status =
    STATES.includes(rawStatus as DocumentStatus)
      ? rawStatus as DocumentStatus
      : undefined;

  const bucket =
    BUCKETS.includes(rawBucket as Bucket)
      ? rawBucket as Bucket
      : undefined;

  const from = get("from");
  const to = get("to");
  const supplier = get("supplier");
  const minimum = get("minimum");
  const maximum = get("maximum");
  const currency = get("currency");
  const risk = get("risk");
  const language = get("language");
  const flags = get("flags");
  const uploader = get("uploader");
  const archived = get("archived") || "active";
  const sort = get("sort") || "date";
  const direction = get("direction") || "desc";

  const approvalId = get("approval");
  const queueOpen = get("queue") === "1";

  const page = Math.min(
    1000000,
    Math.max(
      1,
      Number.parseInt(
        get("page") || "1",
        10,
      ) || 1,
    ),
  );

  const permissionList =
    user && "permissions" in user
      ? user.permissions
      : undefined;

  const canApprove =
    Array.isArray(permissionList)
      ? permissionList.includes("documents:approve")
      : !!user && [
          "OWNER",
          "ADMIN",
          "MANAGER",
        ].includes(user.role);


  function update(key: string, value: string) {

    setParams(
      current => {

        const next = new URLSearchParams(current);

        if (value) {
          next.set(key, value);
        } else {
          next.delete(key);
        }

        if (
          !["page", "queue", "approval"].includes(key)
        ) {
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
    (signal: AbortSignal): Promise<AdvancedList> => {

      if (!isLiveWorkspace) {

        return workspaceApi.list(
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
        );
      }

      return apiRequest<AdvancedList>(
        "/operations/live/documents",
        {
          requiresAuth: true,
          signal,
          query: {
            page,
            page_size: PAGE_SIZE,
            search,
            document_type: type,
            status,
            bucket,
            date_from: from || undefined,
            date_to: to || undefined,
            supplier: supplier || undefined,
            amount_from: minimum || undefined,
            amount_to: maximum || undefined,
            currency: currency || undefined,
            risk_level: risk || undefined,
            language: language || undefined,
            has_open_flags:
              flags === ""
                ? undefined
                : flags === "true",
            uploader: uploader || undefined,
            archived,
            sort,
            direction,
          },
        },
      );
    },
    [
      page,
      search,
      type,
      status,
      bucket,
      from,
      to,
      supplier,
      minimum,
      maximum,
      currency,
      risk,
      language,
      flags,
      uploader,
      archived,
      sort,
      direction,
    ],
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

  const filterInput = (
    label: string,
    key: string,
    value: string,
    inputType = "text",
  ) => (

    <label className="df-date-filter">

      <span>{label}</span>

      <input
        aria-label={label}
        type={inputType}
        value={value}
        min={inputType === "number" ? "0" : undefined}
        step={inputType === "number" ? "0.01" : undefined}
        onChange={event =>
          update(key, event.target.value)
        }
      />

    </label>
  );

  const filterSelect = (
    label: string,
    key: string,
    value: string,
    options: [string, string][],
  ) => (

    <label className="df-date-filter">

      <span>{label}</span>

      <select
        aria-label={label}
        value={value}
        onChange={event =>
          update(key, event.target.value)
        }
      >

        {options.map(([v, name]) => (
          <option key={v} value={v}>
            {name}
          </option>
        ))}

      </select>

    </label>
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

      {isLiveWorkspace && approvalId && (

        <section className="df-card">

          <div className="df-padded-heading df-actions">

            <Link
              to={`/documents/${approvalId}/review`}
              className="df-button"
            >
              Open document review
            </Link>

            <button
              type="button"
              className="df-button"
              onClick={() => update("approval", "")}
            >
              Close approval panel
            </button>

          </div>

          <ApprovalWorkflowPanel
            key={approvalId}
            id={approvalId}
            disabled={false}
            onChanged={resource.refresh}
          />

        </section>
      )}

      {isLiveWorkspace && canApprove && queueOpen && (

        <section className="df-card">

          <div className="df-padded-heading">

            <button
              type="button"
              className="df-button"
              onClick={() => update("queue", "")}
            >
              Close approval queue
            </button>

          </div>

          <ApprovalQueuePanel />

        </section>
      )}

      <section className="df-card df-flush-card">

        <div className="df-padded-heading df-section-heading">

          <div>

            <h2>
              {bucket ? BUCKET_LABELS[bucket] : "All Documents"}
            </h2>

            <p>Search and manage financial documents.</p>

          </div>

          <div className="df-actions">

            {isLiveWorkspace && canApprove && (

              <button
                type="button"
                className="df-button"
                onClick={() =>
                  update("queue", queueOpen ? "" : "1")
                }
              >
                Approval Queue
              </button>
            )}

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

            {filterSelect(
              "Document type",
              "type",
              type ?? "",
              [
                ["", "All Types"],
                ["INVOICE", "Invoice"],
                ["PO", "Purchase Order"],
              ],
            )}

            {filterSelect(
              "Status",
              "status",
              status ?? "",
              [
                ["", "All Lifecycle Statuses"],
                ...STATES.map(
                  (item): [string, string] =>
                    [item, statusLabel(item)]
                ),
              ],
            )}

            <button
              type="button"
              className="df-text-link"
              onClick={() =>
                setParams(new URLSearchParams())
              }
            >
              Reset filters
            </button>

          </div>

          <div className="df-toolbar-second">

            {filterInput(
              "Uploaded from",
              "from",
              from,
              "date",
            )}

            {filterInput(
              "Uploaded to",
              "to",
              to,
              "date",
            )}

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

          {isLiveWorkspace && (

            <details>

              <summary>
                Advanced filters
              </summary>

              <div
                className="df-toolbar-second"
                style={{
                  display: "flex",
                  flexWrap: "wrap",
                  gap: 12,
                  padding: "16px 0",
                }}
              >

                {filterInput(
                  "Supplier",
                  "supplier",
                  supplier,
                )}

                {filterInput(
                  "Minimum amount",
                  "minimum",
                  minimum,
                  "number",
                )}

                {filterInput(
                  "Maximum amount",
                  "maximum",
                  maximum,
                  "number",
                )}

                {filterInput(
                  "Currency code",
                  "currency",
                  currency,
                )}

                {filterSelect(
                  "Risk level",
                  "risk",
                  risk,
                  [
                    ["", "All risk levels"],
                    ["LOW", "Low"],
                    ["MEDIUM", "Medium"],
                    ["HIGH", "High"],
                    ["CRITICAL", "Critical"],
                  ],
                )}

                {filterSelect(
                  "Language",
                  "language",
                  language,
                  [
                    ["", "All languages"],
                    ["en", "English"],
                    ["ar", "Arabic"],
                    ["mixed", "Mixed"],
                  ],
                )}

                {filterSelect(
                  "Open flags",
                  "flags",
                  flags,
                  [
                    ["", "All documents"],
                    ["true", "Has open flags"],
                    ["false", "No open flags"],
                  ],
                )}

                {filterInput(
                  "Uploader ID",
                  "uploader",
                  uploader,
                )}

                {filterSelect(
                  "Archive state",
                  "archived",
                  archived,
                  [
                    ["active", "Active"],
                    ["archived", "Archived"],
                    ["all", "All"],
                  ],
                )}

                {filterSelect(
                  "Sort by",
                  "sort",
                  sort,
                  [
                    ["date", "Date"],
                    ["amount", "Amount"],
                    ["risk", "Risk"],
                    ["status", "Status"],
                    ["supplier", "Supplier"],
                  ],
                )}

                {filterSelect(
                  "Sort direction",
                  "direction",
                  direction,
                  [
                    ["desc", "Descending"],
                    ["asc", "Ascending"],
                  ],
                )}

              </div>

            </details>
          )}

        </div>

        <ResourceMessage
          loading={resource.loading}
          error={resource.error}
        >

          {!isLiveWorkspace ? (

            <DocumentTable documents={documents} />

          ) : (

            <div className="df-table-scroll">

              <table className="df-document-table">

                <thead>
                  <tr>
                    <th>Document</th>
                    <th>Supplier</th>
                    <th>Amount</th>
                    <th>Status</th>
                    <th>Risk</th>
                    <th>Language</th>
                    <th>Flags</th>
                    <th>Actions</th>
                  </tr>
                </thead>

                <tbody>

                  {!documents.length && (

                    <tr>
                      <td colSpan={8}>
                        <EmptyDocuments />
                      </td>
                    </tr>
                  )}

                  {documents.map(doc => {

                    const info = documentInfo(doc);
                    const base = `/documents/${doc.document_id}`;

                    return (

                      <tr key={doc.document_id}>

                        <td>

                          <div className="df-document-cell">

                            <div className="df-file-icon">

                              <Icon
                                name="file"
                                size={19}
                              />

                            </div>

                            <div className="df-document-copy">

                              <Link
                                to={base}
                                className="df-document-title"
                              >
                                {info.number}
                              </Link>

                              <div className="df-document-meta">
                                {doc.file_name}
                              </div>

                              <span className="df-type-badge">
                                {doc.document_type}
                              </span>

                              {doc.archived_at && (
                                <span className="df-muted">
                                  {" "}Archived
                                </span>
                              )}

                            </div>

                          </div>

                        </td>

                        <td dir="auto">
                          {info.supplier}
                        </td>

                        <td className="df-money">
                          {info.amount !== null
                            ? `${info.amount} ${info.currency}`
                            : "—"}
                        </td>

                        <td>
                          <StatusPill status={doc.status} />
                        </td>

                        <td>
                          {doc.risk_level ?? "Not assessed"}
                        </td>

                        <td>
                          {doc.language === "ar"
                            ? "Arabic"
                            : doc.language === "en"
                              ? "English"
                              : doc.language === "mixed"
                                ? "Mixed"
                                : "—"}
                        </td>

                        <td>
                          {doc.has_open_flags
                            ? "Open flags"
                            : "No open flags"}
                        </td>

                        <td>

                          <div className="df-actions">

                            <Link
                              to={`${base}/review`}
                              className="df-review-button"
                            >
                              Review
                            </Link>

                            <button
                              type="button"
                              className="df-button"
                              onClick={() =>
                                update(
                                  "approval",
                                  doc.document_id,
                                )
                              }
                            >
                              Approval
                            </button>

                          </div>

                        </td>

                      </tr>
                    );
                  })}

                </tbody>

              </table>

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

              <span>
                Page {page} of {pages}
              </span>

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
