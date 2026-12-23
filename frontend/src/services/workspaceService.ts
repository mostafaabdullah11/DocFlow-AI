import {
  apiRequest,
  apiRequestBlob,
} from "./api";

import type {
  DocumentRecord,
  DocumentStatus,
  DocumentType,
  ExtractionResult,
  ExtractionMethod,
  ExtractionOutcome,
} from "../types/documents";


export type WorkspaceMode =
  | "demo"
  | "local"
  | "live";


export function resolveWorkspaceMode(
  configured: string | undefined,
  production: boolean,
): WorkspaceMode {

  if (production) {
    return "live";
  }

  return configured === "local"
    || configured === "live"
    || configured === "demo"
      ? configured
      : "demo";

}


export const workspaceMode = resolveWorkspaceMode(
  import.meta.env.VITE_DOCUMENTS_MODE,
  import.meta.env.PROD,
);

export const isLiveWorkspace =
  workspaceMode === "live";


export type WorkspaceExtraction =
  Omit<
    ExtractionResult,
    "method" | "outcome"
  > & {
    method: ExtractionMethod | null;
    outcome: ExtractionOutcome | null;
  };


export type LocalDocument =
  Omit<DocumentRecord, "extraction"> & {
    extraction: WorkspaceExtraction | null;
    page_count: number | null;
    is_fixture: boolean;
  };


export interface WorkspaceList {
  items: LocalDocument[];
  total: number;
  page: number;
  page_size: number;
}


export interface DashboardCounts {
  uploaded: number;
  processed: number;
  awaiting_review: number;
  approved: number;
  potential_duplicates: number;
  with_warnings: number;
}


export interface ValidationIssue {
  id: string;
  document_id: string;
  rule_code: string;
  severity: "ERROR" | "WARNING";
  field_key: string;
  line_no?: number | null;
  message: string;
  acknowledged: boolean;
  note: string | null;
  acknowledged_by: string | null;
  acknowledged_at: string | null;
}


export interface DuplicateFlag {
  id: string;
  document_id: string;
  matched_document_id: string;
  matched_file_name: string;
  basis: string[];

  resolution:
    | "UNRESOLVED"
    | "CONFIRMED"
    | "DISMISSED";

  note: string | null;
  resolved_by: string | null;
  resolved_at: string | null;
}


export interface DocumentChecks {
  issues: ValidationIssue[];
  duplicates: DuplicateFlag[];
}


export type Bucket =
  | "processed"
  | "review"
  | "duplicates"
  | "warnings";


export interface DocumentFilters {
  page?: number;
  page_size?: number;
  search?: string;
  document_type?: DocumentType;
  status?: DocumentStatus;
  date_from?: string;
  date_to?: string;
  bucket?: Bucket;
}


export interface ExportFilters {
  format: "csv" | "xlsx";
  date_from?: string;
  date_to?: string;
  supplier?: string;
  document_type?: DocumentType;
}


export const STATUS_OPTIONS: DocumentStatus[] =
  isLiveWorkspace
    ? [
        "UPLOADED",
        "PROCESSING",
        "PENDING_REVIEW",
        "REVIEWED",
        "APPROVED",
        "DUPLICATE",
        "FAILED",
      ]
    : [
        "UPLOADED",
        "PROCESSING",
        "PROCESSED",
        "REVIEW_REQUIRED",
        "PENDING_REVIEW",
        "REVIEWED",
        "APPROVED",
        "DUPLICATE",
        "FAILED",
      ];


export function statusLabel(status: string) {

  if (
    status === "FAILED"
    && isLiveWorkspace
  ) {
    return "Extraction failed";
  }

  return status
    .replaceAll("_", " ")
    .toLowerCase()
    .replace(
      /^./,
      value => value.toUpperCase(),
    );

}


export function sizeLabel(size: number) {

  if (size < 1024) {
    return `${size} B`;
  }

  if (size < 1048576) {
    return `${(size / 1024).toFixed(1)} KB`;
  }

  return `${(size / 1048576).toFixed(2)} MB`;

}


export function dateLabel(value: string) {

  const date = new Date(value);

  return Number.isNaN(date.getTime())
    ? "—"
    : date.toLocaleDateString("en-US");

}


// Approval policy reason codes returned by the backend, in plain language.
const REASON_MESSAGES: Record<string, string> = {
  DOCUMENT_ARCHIVED: "This document is archived and cannot be approved.",
  DOCUMENT_NOT_REVIEWED: "Mark the document as reviewed before approving it.",
  ANALYSIS_REQUIRED: "The automatic checks for this document have not finished. Wait a moment, refresh the page and try again.",
  APPROVAL_HISTORY_STALE: "The approval policy changed. Review the document again, then approve it.",
  SOD_UPLOADER: "You uploaded this document, and your company requires a different person to approve it. An admin can turn off \"Separation of duties\" in Settings > Company.",
  SOD_REVIEWER: "You reviewed this document, and your company requires a different person to approve it. An admin can turn off \"Separation of duties\" in Settings > Company.",
  LIMIT_EXCEEDED: "This amount is above your approval limit. An admin can raise your limit, or an Admin/Owner can approve it.",
  SECOND_APPROVER_MUST_DIFFER: "This document needs a second approval from a different person.",
  ADMIN_REQUIRED_HIGH_RISK: "High-risk documents must be approved by an Admin or the Owner.",
  ADMIN_REQUIRED_FINAL_STEP: "The final approval must be given by an Admin or the Owner.",
  ADMIN_REQUIRED_FOREIGN_CURRENCY: "Documents in a foreign currency must be approved by an Admin or the Owner.",
  PRECONDITIONS_FAILED: "Fill in the total amount and currency before approving.",
  APPROVAL_COMPLETE: "This document is already fully approved.",
  PERMISSION_DENIED: "Your role cannot approve documents.",
};


export function errorMessage(error: unknown) {

  if (
    error instanceof Error
    && error.name === "AbortError"
  ) {

    return "The request timed out or was cancelled.";

  }

  if (!(error instanceof Error)) {

    return "The request could not be completed.";

  }

  return REASON_MESSAGES[error.message.trim()] ?? error.message;

}


export function downloadBlob(
  blob: Blob,
  filename: string,
): void {

  const url = URL.createObjectURL(blob);

  const link = document.createElement("a");

  link.href = url;
  link.download = filename;

  document.body.appendChild(link);

  link.click();
  link.remove();

  window.setTimeout(
    () => URL.revokeObjectURL(url),
    1000,
  );

}


const documentPath = (id: string) =>
  `/documents/${encodeURIComponent(id)}`;


export const workspaceApi = {

  upload(
    file: File,
    type: DocumentType,
  ) {

    const body = new FormData();

    body.append("file", file);
    body.append("document_type", type);

    return apiRequest<LocalDocument>(
      "/documents",
      {
        method: "POST",
        body,
        requiresAuth: true,
        timeoutMs: 60000,
      },
    );

  },


  list(
    filters: DocumentFilters = {},
    signal?: AbortSignal,
  ) {

    return apiRequest<WorkspaceList>(
      "/documents",
      {
        requiresAuth: true,
        signal,

        query: {
          page: filters.page ?? 1,
          page_size: filters.page_size ?? 5,
          search: filters.search,
          document_type: filters.document_type,
          status: filters.status,
          date_from: filters.date_from,
          date_to: filters.date_to,
          bucket: filters.bucket,
        },
      },
    );

  },


  get(
    id: string,
    signal?: AbortSignal,
  ) {

    return apiRequest<LocalDocument>(
      documentPath(id),
      {
        requiresAuth: true,
        signal,
      },
    );

  },


  ocrText(
    id: string,
    signal?: AbortSignal,
  ) {

    return apiRequest<{
      document_id: string;
      text: string | null;
    }>(
      `${documentPath(id)}/ocr-text`,
      {
        requiresAuth: true,
        signal,
        cache: "no-store",
      },
    );

  },


  preview(
    id: string,
    page: number,
    signal?: AbortSignal,
  ) {

    return apiRequestBlob(
      `${documentPath(id)}/preview/${page}`,
      {
        requiresAuth: true,
        signal,
        timeoutMs: 60000,
        cache: "no-store",
      },
    );

  },


  original(id: string) {

    return apiRequestBlob(
      `${documentPath(id)}/file`,
      {
        requiresAuth: true,
        timeoutMs: 60000,
        cache: "no-store",
      },
    );

  },


  checks(
    id: string,
    signal?: AbortSignal,
  ) {

    return apiRequest<DocumentChecks>(
      `${documentPath(id)}/checks`,
      {
        requiresAuth: true,
        signal,
      },
    );

  },


  refreshChecks(id: string) {

    return apiRequest<DocumentChecks>(
      `${documentPath(id)}/checks/refresh`,
      {
        method: "POST",
        requiresAuth: true,
        timeoutMs: 60000,
      },
    );

  },


  acknowledge(
    id: string,
    note: string,
  ) {

    return apiRequest<ValidationIssue>(
      `/issues/${encodeURIComponent(id)}/acknowledge`,
      {
        method: "POST",
        requiresAuth: true,
        body: { note },
      },
    );

  },


  resolve(
    id: string,
    resolution: "CONFIRMED" | "DISMISSED",
    note: string,
  ) {

    return apiRequest<DuplicateFlag>(
      `/duplicate-flags/${encodeURIComponent(id)}/resolve`,
      {
        method: "POST",
        requiresAuth: true,
        body: {
          resolution,
          note,
        },
      },
    );

  },


  dashboard(signal?: AbortSignal) {

    return apiRequest<DashboardCounts>(
      "/dashboard",
      {
        requiresAuth: true,
        signal,
      },
    );

  },


  seed() {

    return apiRequest<{
      created: number;
      temporary: boolean;
      message: string;
    }>(
      "/dev/fixtures",
      {
        method: "POST",
        requiresAuth: true,
      },
    );

  },


  export(filters: ExportFilters) {

    return apiRequestBlob(
      "/exports",
      {
        method: "POST",
        body: filters,
        requiresAuth: true,
        timeoutMs: 60000,
        cache: "no-store",
      },
    );

  },

};