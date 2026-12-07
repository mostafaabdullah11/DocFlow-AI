
import { mockDocuments } from "../mocks/documentMocks";

import type {
    DocumentListResponse,
    DocumentRecord,
    DocumentStatus,
    DocumentType,
} from "../types/documents";

export interface DocumentListFilters {
    search?: string;
    documentType?: DocumentType | "ALL";
    status?: DocumentStatus | "ALL";
    page?: number;
    pageSize?: number;
}

const DEFAULT_PAGE_SIZE = 5;

/**
 * Demo-only documents service.
 *
 * Uses mock records until the backend documents
 * API and its authentication rules are ready.
 */
export function listDocuments(
    filters: DocumentListFilters = {}
): DocumentListResponse {
    const {
        search = "",
        documentType = "ALL",
        status = "ALL",
        page = 1,
        pageSize = DEFAULT_PAGE_SIZE,
    } = filters;

    const normalizedSearch = search.trim().toLowerCase();

    const filteredDocuments: DocumentRecord[] =
        mockDocuments
            .filter((document) => {
                const matchesSearch =
                    normalizedSearch.length === 0 ||
                    document.file_name
                        .toLowerCase()
                        .includes(normalizedSearch);

                const matchesType =
                    documentType === "ALL" ||
                    document.document_type === documentType;

                const matchesStatus =
                    status === "ALL" ||
                    document.status === status;

                return (
                    matchesSearch &&
                    matchesType &&
                    matchesStatus
                );
            })
            .sort(
                (a, b) =>
                    new Date(b.created_at).getTime() -
                    new Date(a.created_at).getTime()
            );

    const safePageSize =
        Number.isSafeInteger(pageSize) && pageSize > 0
            ? pageSize
            : DEFAULT_PAGE_SIZE;

    const total = filteredDocuments.length;
    const totalPages = Math.max(
        1,
        Math.ceil(total / safePageSize)
    );

    const safePage =
        Number.isSafeInteger(page) && page > 0
            ? Math.min(page, totalPages)
            : 1;

    const startIndex = (safePage - 1) * safePageSize;

    return {
        items: filteredDocuments.slice(
            startIndex,
            startIndex + safePageSize
        ),
        total,
        page: safePage,
        page_size: safePageSize,
    };
}
