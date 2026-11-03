/**
 * PostgreSQL-backed documents service.
 *
 * The existing documentService.ts remains
 * available for Sprint 1 demo mode.
 */

import { apiRequest } from "./api";

import type {
  DocumentListResponse,
  DocumentRecord,
  DocumentStatus,
  DocumentType,
} from "../types/documents";


export type LiveFilters = {
  page?: number;
  pageSize?: number;
  search?: string;
  documentType?: DocumentType | "ALL";
  status?: DocumentStatus | "ALL";
};


export function fetchStoredDocuments(
  filters: LiveFilters = {}
): Promise<DocumentListResponse> {

  return apiRequest<DocumentListResponse>(
    "/documents",
    {
      requiresAuth: true,

      query: {
        page: filters.page ?? 1,

        page_size: filters.pageSize ?? 5,

        search: filters.search?.trim() ?? "",

        document_type:
          filters.documentType &&
          filters.documentType !== "ALL"
            ? filters.documentType
            : undefined,

        status:
          filters.status &&
          filters.status !== "ALL"
            ? filters.status
            : undefined,
      },
    }
  );
}


export function uploadStoredDocument(
  file: File,
  documentType: DocumentType
): Promise<DocumentRecord> {

  const body = new FormData();

  body.append(
    "document_type",
    documentType
  );

  body.append(
    "file",
    file
  );

  return apiRequest<DocumentRecord>(
    "/documents",
    {
      method: "POST",
      body,
      requiresAuth: true,
      timeoutMs: 60000,
    }
  );
}