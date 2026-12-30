import { useCallback } from "react";
import { Link, useSearchParams } from "react-router-dom";
import AriesWorkspace from "../components/layout/AriesWorkspace";
import DocumentTable, {
  documentInfo,
  EmptyDocuments,
} from "../components/workspace/DocumentTable";
import ApprovalWorkflowPanel, {
  ApprovalQueuePanel,
} from "../components/workspace/ApprovalWorkflowPanel";
import {
  LifecycleBadge,
  RiskBadge,
  TonedIcon,
  V22Accordion,
  V22Icon,
} from "../components/ui";
import { useUiText } from "../context/LanguageContext";
import {
  ResourceMessage,
  WorkspaceNotice,
  useWorkspaceResource,
} from "../components/workspace/WorkspaceUI";
import {
  statusLabel,
  STATUS_OPTIONS,
  workspaceApi,
  isLiveWorkspace,
} from "../services/workspaceService";
import type { Bucket, LocalDocument } from "../services/workspaceService";
import type { DocumentType, DocumentStatus } from "../types/documents";
import { apiRequest } from "../services/api";
import { useAuth } from "../context/AuthContext";
import { hasPermission } from "../types/auth";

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

const BUCKETS: Bucket[] = ["processed", "review", "duplicates", "warnings"];

const BUCKET_LABELS: Record<Bucket, string> = {
  processed: "Processed documents",
  review: "Awaiting review",
  duplicates: "Potential duplicates",
  warnings: "Validation warnings",
};

const STATES: DocumentStatus[] = [
  ...new Set<DocumentStatus>([...STATUS_OPTIONS, "REJECTED"]),
];

export default function LocalDocumentsPage() {
  const uiText = useUiText();
  const { user } = useAuth();
  const canExport = hasPermission(user, "exports:create");
  const canApprove = hasPermission(user, "documents:approve");

  const [params, setParams] = useSearchParams();
  const get = (key: string) => params.get(key) ?? "";

  const search = get("search");
  const rawType = get("type");
  const rawStatus = get("status");
  const rawBucket = get("bucket");

  const type =
    rawType === "INVOICE" || rawType === "PO"
      ? (rawType as DocumentType)
      : undefined;

  const status = STATES.includes(rawStatus as DocumentStatus)
    ? (rawStatus as DocumentStatus)
    : undefined;

  const bucket = BUCKETS.includes(rawBucket as Bucket)
    ? (rawBucket as Bucket)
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
    Math.max(1, Number.parseInt(get("page") || "1", 10) || 1),
  );

  function update(key: string, value: string) {
    setParams(
      (current) => {
        const next = new URLSearchParams(current);
        if (value) {
          next.set(key, value);
        } else {
          next.delete(key);
        }
        if (!["page", "queue", "approval"].includes(key)) {
          next.delete("page");
        }
        return next;
      },
      { replace: key === "search" },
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

      return apiRequest<AdvancedList>("/operations/live/documents", {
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
          has_open_flags: flags === "" ? undefined : flags === "true",
          uploader: uploader || undefined,
          archived,
          sort,
          direction,
        },
      });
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
  const pages = Math.max(1, Math.ceil(total / PAGE_SIZE));
  const first = documents.length ? (page - 1) * PAGE_SIZE + 1 : 0;
  const last = documents.length ? first + documents.length - 1 : 0;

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
    <label className="flex flex-col gap-1 min-w-[140px]">
      <span className="text-[11.5px] font-semibold text-[#667085]">
        {uiText(label)}
      </span>
      <input
        aria-label={uiText(label)}
        type={inputType}
        value={value}
        min={inputType === "number" ? "0" : undefined}
        step={inputType === "number" ? "0.01" : undefined}
        onChange={(event) => update(key, event.target.value)}
        className="h-9 rounded-lg border border-[#D0D5DD] bg-white px-3 text-[13px] text-[#101828] focus:outline-none focus:border-[#1D63ED]"
      />
    </label>
  );

  const filterSelect = (
    label: string,
    key: string,
    value: string,
    options: [string, string][],
  ) => (
    <label className="flex flex-col gap-1 min-w-[155px]">
      <span className="text-[11.5px] font-semibold text-[#667085]">
        {uiText(label)}
      </span>
      <select
        aria-label={uiText(label)}
        value={value}
        onChange={(event) => update(key, event.target.value)}
        className="h-9 rounded-lg border border-[#D0D5DD] bg-white px-3 text-[13px] font-medium text-[#101828] focus:outline-none focus:border-[#1D63ED]"
      >
        {options.map(([v, name]) => (
          <option key={v} value={v}>
            {uiText(name)}
          </option>
        ))}
      </select>
    </label>
  );

  return (
    <AriesWorkspace
      active="documents"
      title={uiText(title)}
      action={
        <Link
          to="/upload"
          className="inline-flex items-center gap-1.5 bg-[#1D63ED] hover:bg-[#164FC4] text-white text-[13px] font-semibold px-3.5 py-2 rounded-xl shadow-xs"
        >
          <V22Icon name="plus" size={16} />
          <span>{uiText("Upload Document")}</span>
        </Link>
      }
    >
      <WorkspaceNotice />

      {/* BUCKET FOCUS STRIP (V22 Validation / Duplicate / Review Queue Header) */}
      {bucket && (
        <div className="mb-5 grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-3">
          {BUCKETS.map((b) => {
            const activeBucket = bucket === b;
            const iconMap = {
              processed: "validation" as const,
              review: "review" as const,
              duplicates: "duplicates" as const,
              warnings: "alert" as const,
            };
            const toneMap = {
              processed: "green" as const,
              review: "blue" as const,
              duplicates: "purple" as const,
              warnings: "amber" as const,
            };
            return (
              <button
                key={b}
                aria-pressed={activeBucket}
                type="button"
                onClick={() => update("bucket", activeBucket ? "" : b)}
                className={`card-crisp p-4 text-start flex items-center justify-between gap-3 transition-all ${
                  activeBucket
                    ? "ring-2 ring-[#1D63ED] border-[#1D63ED]"
                    : "hover:border-[#D0D5DD]"
                }`}
              >
                <div>
                  <span className="text-[12px] font-semibold text-[#667085] block">
                    {uiText(BUCKET_LABELS[b])}
                  </span>
                  <span className="mt-1 inline-block text-[12px] font-bold text-[#1D63ED]">
                    {activeBucket ? `${total} ${uiText("matched")}` : uiText("Filter queue")}
                  </span>
                </div>
                <TonedIcon name={iconMap[b]} tone={toneMap[b]} />
              </button>
            );
          })}
        </div>
      )}

      {isLiveWorkspace && approvalId && (
        <section className="mb-5 card-crisp p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2 pb-3 border-b border-[#EAECF0]">
            <h3 className="text-[14.5px] font-bold text-[#101828]">
              {uiText("Document Approval Workflow")}
            </h3>
            <div className="flex flex-wrap items-center gap-2">
              <Link
                to={`/documents/${approvalId}/review`}
                className="df-btn !min-h-[34px] !text-[12.5px]"
              >
                {uiText("Open document review")}
              </Link>
              <button
                type="button"
                className="df-btn !min-h-[34px] !text-[12.5px]"
                onClick={() => update("approval", "")}
              >
                {uiText("Close approval panel")}
              </button>
            </div>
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
        <section className="mb-5 card-crisp p-5 space-y-4">
          <div className="flex items-center justify-between gap-2 pb-3 border-b border-[#EAECF0]">
            <h3 className="text-[14.5px] font-bold text-[#101828]">
              {uiText("Pending Approval Queue")}
            </h3>
            <button
              type="button"
              className="df-btn !min-h-[34px] !text-[12.5px]"
              onClick={() => update("queue", "")}
            >
              {uiText("Close approval queue")}
            </button>
          </div>
          <ApprovalQueuePanel />
        </section>
      )}

      <section className="card-crisp overflow-hidden">
        {/* HEADER */}
        <div className="px-6 py-4 border-b border-[#EAECF0] flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-[15.5px] font-bold text-[#101828]">
              {bucket ? uiText(BUCKET_LABELS[bucket]) : uiText("All Documents")}
            </h2>
            <p className="text-[12.5px] text-[#667085] mt-0.5">
              {uiText("Search and manage financial documents.")}
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {isLiveWorkspace && canApprove && (
              <button
                type="button"
                className={`df-btn !min-h-[36px] ${
                  queueOpen ? "df-btn--primary" : ""
                }`}
                onClick={() => update("queue", queueOpen ? "" : "1")}
              >
                <V22Icon name="approval-queue" size={15} />
                <span>{uiText("Approval Queue")}</span>
              </button>
            )}

            <button
              className="df-btn !min-h-[36px]"
              type="button"
              disabled={resource.loading}
              onClick={resource.refresh}
            >
              <V22Icon name="refresh" size={15} />
              <span>{uiText("Refresh")}</span>
            </button>

            {canExport && (
              <Link to="/export" className="df-btn !min-h-[36px]">
                <V22Icon name="export" size={15} />
                <span>{uiText("Export")}</span>
              </Link>
            )}
          </div>
        </div>

        {/* FILTER TOOLBAR */}
        <div className="px-6 py-4 bg-[#FCFCFD] border-b border-[#EAECF0] space-y-3.5">
          <div className="flex flex-wrap items-end gap-3">
            <label className="flex-1 min-w-[230px] flex flex-col gap-1">
              <span className="text-[11.5px] font-semibold text-[#667085]">
                {uiText("Search")}
              </span>
              <div className="relative">
                <span className="absolute inset-y-0 start-3 flex items-center text-[#98A2B3] pointer-events-none">
                  <V22Icon name="search" size={15} />
                </span>
                <input
                  aria-label={uiText("Search")}
                  value={search}
                  maxLength={255}
                  placeholder={uiText(
                    "Search documents, invoices, suppliers...",
                  )}
                  onChange={(event) => update("search", event.target.value)}
                  className="w-full h-9 rounded-lg border border-[#D0D5DD] bg-white ps-9 pe-3 text-[13px] text-[#101828] placeholder:text-[#98A2B3] focus:outline-none focus:border-[#1D63ED]"
                />
              </div>
            </label>

            {filterSelect("Document type", "type", type ?? "", [
              ["", "All Types"],
              ["INVOICE", "Invoice"],
              ["PO", "Purchase Order"],
            ])}

            {filterSelect("Status", "status", status ?? "", [
              ["", "All Lifecycle Statuses"],
              ...STATES.map(
                (item): [string, string] => [item, statusLabel(item)],
              ),
            ])}

            <button
              type="button"
              className="h-9 px-3 rounded-lg text-[12.5px] font-semibold text-[#1D63ED] hover:bg-[#EFF6FF]"
              onClick={() => setParams(new URLSearchParams())}
            >
              {uiText("Reset filters")}
            </button>
          </div>

          <div className="flex flex-wrap items-end justify-between gap-3">
            <div className="flex flex-wrap items-end gap-3">
              {filterInput("Uploaded from", "from", from, "date")}
              {filterInput("Uploaded to", "to", to, "date")}

              {bucket && (
                <button
                  className="h-9 inline-flex items-center gap-1.5 px-3 rounded-lg bg-[#EFF6FF] border border-blue-200 text-[#1D63ED] text-[12px] font-semibold"
                  type="button"
                  onClick={() => update("bucket", "")}
                >
                  <span>{uiText(BUCKET_LABELS[bucket])}</span>
                  <V22Icon name="close" size={13} />
                </button>
              )}
            </div>

            <span className="text-[12.5px] text-[#667085]">
              {uiText("Showing ")}{" "}
              <strong className="font-bold text-[#101828] tabular-nums">
                {total}
              </strong>{" "}
              {uiText(" documents")}
            </span>
          </div>

          {isLiveWorkspace && (
            <V22Accordion title={uiText("Advanced filters")}>
              <div className="pt-1 grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 lg:grid-cols-4 gap-3">
                {filterInput("Supplier", "supplier", supplier)}
                {filterInput("Minimum amount", "minimum", minimum, "number")}
                {filterInput("Maximum amount", "maximum", maximum, "number")}
                {filterInput("Currency code", "currency", currency)}
                {filterSelect("Risk level", "risk", risk, [
                  ["", "All risk levels"],
                  ["LOW", "Low"],
                  ["MEDIUM", "Medium"],
                  ["HIGH", "High"],
                  ["CRITICAL", "Critical"],
                ])}
                {filterSelect("Language", "language", language, [
                  ["", "All languages"],
                  ["en", "English"],
                  ["ar", "Arabic"],
                  ["mixed", "Mixed"],
                ])}
                {filterSelect("Open flags", "flags", flags, [
                  ["", "All documents"],
                  ["true", "Has open flags"],
                  ["false", "No open flags"],
                ])}
                {filterInput("Uploader ID", "uploader", uploader)}
                {filterSelect("Archive state", "archived", archived, [
                  ["active", "Active"],
                  ["archived", "Archived"],
                  ["all", "All"],
                ])}
                {filterSelect("Sort by", "sort", sort, [
                  ["date", "Date"],
                  ["amount", "Amount"],
                  ["risk", "Risk"],
                  ["status", "Status"],
                  ["supplier", "Supplier"],
                ])}
                {filterSelect("Sort direction", "direction", direction, [
                  ["desc", "Descending"],
                  ["asc", "Ascending"],
                ])}
              </div>
            </V22Accordion>
          )}
        </div>

        {/* RESULTS TABLE */}
        <ResourceMessage loading={resource.loading} error={resource.error}>
          {!isLiveWorkspace ? (
            <DocumentTable documents={documents} />
          ) : (
            <div className="overflow-x-auto" role="region" aria-label={uiText("Document Library")} tabIndex={0}>
              <table className="df-doc-table text-start">
                <thead className="bg-[#F8FAFC] border-b border-[#EAECF0] text-[#667085] uppercase">
                  <tr>
                    <th className="py-3 text-start">{uiText("Document")}</th>
                    <th className="py-3 text-start">{uiText("Supplier")}</th>
                    <th className="py-3 text-end">{uiText("Amount")}</th>
                    <th className="py-3 text-start">{uiText("Status")}</th>
                    <th className="py-3 text-start">{uiText("Risk")}</th>
                    <th className="py-3 text-start">{uiText("Language")}</th>
                    <th className="py-3 text-start">{uiText("Flags")}</th>
                    <th className="py-3 text-center">{uiText("Actions")}</th>
                  </tr>
                </thead>

                <tbody className="divide-y divide-[#F2F4F7] text-[13px]">
                  {!documents.length && (
                    <tr data-empty-row="true">
                      <td colSpan={8} className="p-0">
                        <EmptyDocuments />
                      </td>
                    </tr>
                  )}

                  {documents.map((doc) => {
                    const info = documentInfo(doc);
                    const base = `/documents/${doc.document_id}`;
                    const isPo = doc.document_type === "PO";

                    return (
                      <tr
                        key={doc.document_id}
                        className="hover:bg-[#F8FAFC] transition-colors"
                      >
                        <td className="py-3.5">
                          <div className="flex items-start gap-3">
                            <TonedIcon
                              name={isPo ? "approval-queue" : "file"}
                              tone={isPo ? "purple" : "blue"}
                              className="mt-0.5"
                            />
                            <div className="min-w-0">
                              <div className="flex flex-wrap items-center gap-2">
                                <Link
                                  dir="auto"
                                  title={info.number}
                                  to={base}
                                  className="font-semibold text-[#101828] hover:text-[#1D63ED] truncate max-w-[220px]"
                                >
                                  {info.number}
                                </Link>
                                <span className="px-2 py-0.5 rounded-md text-[10.5px] font-semibold bg-blue-50 text-[#1D63ED] border border-blue-200">
                                  {uiText(isPo ? "Purchase Order" : "Invoice")}
                                </span>
                                {doc.archived_at && (
                                  <span className="px-1.5 py-0.5 rounded text-[10.5px] font-medium bg-[#F2F4F7] text-[#667085]">
                                    {uiText("Archived")}
                                  </span>
                                )}
                              </div>
                              <div
                                dir="auto"
                                title={doc.file_name}
                                className="text-[12px] text-[#667085] mt-0.5 truncate max-w-[240px]"
                              >
                                {doc.file_name}
                              </div>
                            </div>
                          </div>
                        </td>

                        <td
                          className="py-3.5 font-medium text-[#101828] max-w-[200px] truncate"
                          dir="auto"
                          title={info.supplier !== "—" ? info.supplier : undefined}
                        >
                          {info.supplier}
                        </td>

                        <td className="py-3.5 text-end font-semibold text-[#101828] tabular-nums whitespace-nowrap">
                          {info.amount !== null ? (
                            <bdi>{`${info.amount} ${info.currency}`.trim()}</bdi>
                          ) : (
                            "—"
                          )}
                        </td>

                        <td className="py-3.5">
                          <LifecycleBadge status={doc.status} />
                        </td>

                        <td className="py-3.5">
                          <RiskBadge level={doc.risk_level} />
                        </td>

                        <td className="py-3.5 text-[#475467]">
                          {uiText(doc.language === "ar"
                            ? "Arabic"
                            : doc.language === "en"
                              ? "English"
                              : doc.language === "mixed"
                                ? "Mixed"
                                : "—")}
                        </td>

                        <td className="py-3.5">
                          <span
                            className={`inline-flex items-center px-2 py-0.5 rounded-full text-[11px] font-semibold ${
                              doc.has_open_flags
                                ? "bg-amber-50 text-amber-700 border border-amber-200"
                                : "bg-slate-100 text-slate-600"
                            }`}
                          >
                            {uiText(doc.has_open_flags ? "Open flags" : "No open flags")}
                          </span>
                        </td>

                        <td className="py-3.5 text-center">
                          <div className="df-row-actions">
                            <Link
                              to={`${base}/review`}
                              className="px-3 py-1.5 rounded-lg border border-[#EAECF0] bg-white hover:border-[#1D63ED] hover:bg-[#EFF6FF] hover:text-[#1D63ED] text-[#344054] text-[12px] font-semibold"
                            >
                              {uiText("Review")}
                            </Link>
                            {doc.status !== "APPROVED" && (
                              <button
                                type="button"
                                className="px-3 py-1.5 rounded-lg border border-[#EAECF0] bg-white hover:border-[#1D63ED] hover:text-[#1D63ED] text-[#344054] text-[12px] font-semibold"
                                onClick={() => update("approval", doc.document_id)}
                              >
                                {uiText("Approval")}
                              </button>
                            )}
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}

          {/* PAGINATION FOOTER */}
          <footer className="px-6 py-3.5 border-t border-[#EAECF0] bg-[#FCFCFD] flex flex-wrap items-center justify-between gap-3 text-[12.5px] text-[#667085]">
            <span className="tabular-nums">
              {uiText("Showing ")}
              {first}–{last}
              {uiText(" of ")}
              {total}
              {uiText(" documents")}
            </span>

            <div className="flex items-center gap-2">
              <button
                type="button"
                className="df-btn !min-h-[34px] !px-3 !text-[12.5px]"
                disabled={page <= 1}
                onClick={() => update("page", String(page - 1))}
              >
                <V22Icon
                  name="chevron-left"
                  size={14}
                  className="rtl:rotate-180"
                />
                <span>{uiText("Previous")}</span>
              </button>

              <span className="px-2 font-medium text-[#344054] tabular-nums">
                {uiText("Page ")}
                {page}
                {uiText(" of ")}
                {pages}
              </span>

              <button
                type="button"
                className="df-btn !min-h-[34px] !px-3 !text-[12.5px]"
                disabled={page >= pages}
                onClick={() => update("page", String(page + 1))}
              >
                <span>{uiText("Next")}</span>
                <V22Icon
                  name="chevron-right"
                  size={14}
                  className="rtl:rotate-180"
                />
              </button>
            </div>
          </footer>
        </ResourceMessage>
      </section>
    </AriesWorkspace>
  );
}
