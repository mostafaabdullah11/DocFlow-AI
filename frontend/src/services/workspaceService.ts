import {
  apiRequest,
  buildApiUrl,
  getAccessToken,
} from "./api";

import type {
  DocumentRecord,
  DocumentStatus,
  DocumentType,
} from "../types/documents";


export type LocalDocument = DocumentRecord & {
  page_count: number;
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


export const STATUS_OPTIONS: DocumentStatus[] = [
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


export function statusLabel(
  status: string
): string {

  return status
    .replaceAll("_", " ")
    .toLowerCase()
    .replace(/^./, value => value.toUpperCase());
}


export function sizeLabel(
  size: number
): string {

  if (size < 1024) {
    return `${size} B`;
  }

  if (size < 1048576) {
    return `${(size / 1024).toFixed(1)} KB`;
  }

  return `${(size / 1048576).toFixed(2)} MB`;
}


export function dateLabel(
  value: string
): string {

  const date = new Date(value);

  return Number.isNaN(date.getTime())
    ? "—"
    : date.toLocaleDateString("en-US");
}


export function errorMessage(
  error: unknown
): string {

  return error instanceof Error
    ? error.message
    : "The request could not be completed.";
}


async function requestBlob(
  path: string,
  options: {
    method?: "GET" | "POST";
    body?: unknown;
    signal?: AbortSignal;
  } = {},
): Promise<Blob> {

  const token = getAccessToken();

  if (!token) {
    throw new Error("Please sign in again.");
  }

  const controller = new AbortController();

  const abort = () => controller.abort();

  if (options.signal?.aborted) {
    controller.abort();
  } else {
    options.signal?.addEventListener(
      "abort",
      abort,
      { once: true },
    );
  }

  const timeout = setTimeout(
    abort,
    30000,
  );

  try {

    const headers = new Headers({
      Authorization: `Bearer ${token}`,
    });

    if (options.body !== undefined) {

      headers.set(
        "Content-Type",
        "application/json",
      );
    }

    const response = await fetch(
      buildApiUrl(path),
      {
        method: options.method ?? "GET",
        headers,
        body:
          options.body === undefined
            ? undefined
            : JSON.stringify(options.body),
        signal: controller.signal,
        cache: "no-store",
      },
    );

    if (!response.ok) {

      const error = await response
        .json()
        .catch(() => null);

      throw new Error(
        error?.error?.message
        || (
          typeof error?.detail === "string"
            ? error.detail
            : ""
        )
        || `Request failed (${response.status}).`,
      );
    }

    return await response.blob();

  } finally {

    clearTimeout(timeout);

    options.signal?.removeEventListener(
      "abort",
      abort,
    );
  }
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


export const workspaceApi = {

  upload(
    file: File,
    type: DocumentType,
  ): Promise<LocalDocument> {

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
  ): Promise<WorkspaceList> {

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
  ): Promise<LocalDocument> {

    return apiRequest<LocalDocument>(
      `/documents/${encodeURIComponent(id)}`,
      {
        requiresAuth: true,
        signal,
      },
    );
  },


  preview(
    id: string,
    page: number,
    signal?: AbortSignal,
  ): Promise<Blob> {

    return requestBlob(
      `/documents/${encodeURIComponent(id)}/preview/${page}`,
      { signal },
    );
  },


  original(
    id: string,
  ): Promise<Blob> {

    return requestBlob(
      `/documents/${encodeURIComponent(id)}/file`,
    );
  },


  checks(
    id: string,
    signal?: AbortSignal,
  ): Promise<DocumentChecks> {

    return apiRequest<DocumentChecks>(
      `/documents/${encodeURIComponent(id)}/checks`,
      {
        requiresAuth: true,
        signal,
      },
    );
  },


  acknowledge(
    id: string,
    note: string,
  ): Promise<ValidationIssue> {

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
  ): Promise<DuplicateFlag> {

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


  dashboard(
    signal?: AbortSignal,
  ): Promise<DashboardCounts> {

    return apiRequest<DashboardCounts>(
      "/dashboard",
      {
        requiresAuth: true,
        signal,
      },
    );
  },


  seed(): Promise<{
    created: number;
    temporary: boolean;
    message: string;
  }> {

    return apiRequest(
      "/dev/fixtures",
      {
        method: "POST",
        requiresAuth: true,
      },
    );
  },


  export(
    filters: ExportFilters,
  ): Promise<Blob> {

    return requestBlob(
      "/exports",
      {
        method: "POST",
        body: filters,
      },
    );
  },

};