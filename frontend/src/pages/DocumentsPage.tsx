
import { useState } from "react";
import { Link } from "react-router-dom";

import AriesWorkspace from "../components/layout/AriesWorkspace";
import { listDocuments } from "../services/documentService";

import type {
    DocumentStatus,
    DocumentType,
} from "../types/documents";

const STATUSES: DocumentStatus[] = [
    "UPLOADED",
    "PROCESSING",
    "PROCESSED",
    "REVIEW_REQUIRED",
    "FAILED",
    "APPROVED",
];

const PAGE_SIZE = 5;

function formatDate(value: string): string {
    const date = new Date(value);

    if (Number.isNaN(date.getTime())) {
        return "Unknown";
    }

    return date.toLocaleDateString("en-US", {
        year: "numeric",
        month: "short",
        day: "numeric",
    });
}

function formatFileSize(bytes: number): string {
    if (bytes < 1024) {
        return `${bytes} B`;
    }

    if (bytes < 1024 * 1024) {
        return `${(bytes / 1024).toFixed(1)} KB`;
    }

    return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function formatStatus(status: DocumentStatus): string {
    return status
        .split("_")
        .map((word) =>
            word.charAt(0) + word.slice(1).toLowerCase()
        )
        .join(" ");
}

export default function DocumentsPage() {
    const [search, setSearch] = useState("");
    const [documentType, setDocumentType] =
        useState<DocumentType | "ALL">("ALL");
    const [status, setStatus] =
        useState<DocumentStatus | "ALL">("ALL");
    const [page, setPage] = useState(1);

    const result = listDocuments({
        search,
        documentType,
        status,
        page,
        pageSize: PAGE_SIZE,
    });

    const totalPages = Math.max(
        1,
        Math.ceil(result.total / PAGE_SIZE)
    );

    const firstItem =
        result.total === 0
            ? 0
            : (result.page - 1) * PAGE_SIZE + 1;

    const lastItem = Math.min(
        result.page * PAGE_SIZE,
        result.total
    );

    function resetFilters() {
        setSearch("");
        setDocumentType("ALL");
        setStatus("ALL");
        setPage(1);
    }

    return (
        <AriesWorkspace
            active="documents"
            title="Documents"
            description="Browse and organize your workspace documents."
            action={
                <Link
                    to="/upload"
                    className="aries-btn aries-btn--primary"
                >
                    Upload Document
                </Link>
            }
        >
            <section className="aries-panel">
                <div className="aries-panel-header">
                    <div>
                        <span className="aries-eyebrow">
                            DOCUMENT LIBRARY
                        </span>
                        <h3>All Documents</h3>
                        <p>
                            Explore sample invoices and purchase orders.
                        </p>
                    </div>
                    <span className="aries-tag">
                        Demo data
                    </span>
                </div>

                <div
                    style={{
                        display: "flex",
                        gap: "12px",
                        flexWrap: "wrap",
                        marginBottom: "24px",
                    }}
                >
                    <input
                        aria-label="Search documents"
                        placeholder="Search by filename..."
                        value={search}
                        onChange={(event) => {
                            setSearch(event.target.value);
                            setPage(1);
                        }}
                        style={{
                            flex: "2 1 220px",
                            padding: "12px",
                            border: "1px solid #d9dce5",
                            borderRadius: "10px",
                            font: "inherit",
                        }}
                    />

                    <select
                        aria-label="Filter by document type"
                        value={documentType}
                        onChange={(event) => {
                            setDocumentType(
                                event.target.value as DocumentType | "ALL"
                            );
                            setPage(1);
                        }}
                        style={{
                            flex: "1 1 160px",
                            padding: "12px",
                            border: "1px solid #d9dce5",
                            borderRadius: "10px",
                            font: "inherit",
                        }}
                    >
                        <option value="ALL">All types</option>
                        <option value="INVOICE">Invoices</option>
                        <option value="PO">Purchase Orders</option>
                    </select>

                    <select
                        aria-label="Filter by document status"
                        value={status}
                        onChange={(event) => {
                            setStatus(
                                event.target.value as DocumentStatus | "ALL"
                            );
                            setPage(1);
                        }}
                        style={{
                            flex: "1 1 175px",
                            padding: "12px",
                            border: "1px solid #d9dce5",
                            borderRadius: "10px",
                            font: "inherit",
                        }}
                    >
                        <option value="ALL">All statuses</option>
                        {STATUSES.map((item) => (
                            <option value={item} key={item}>
                                {formatStatus(item)}
                            </option>
                        ))}
                    </select>

                    <button
                        type="button"
                        onClick={resetFilters}
                        className="aries-btn"
                    >
                        Reset
                    </button>
                </div>

                <div style={{ overflowX: "auto" }}>
                    <table
                        aria-label="Documents table"
                        style={{
                            width: "100%",
                            borderCollapse: "collapse",
                            textAlign: "left",
                        }}
                    >
                        <thead>
                            <tr>
                                {[
                                    "File Name",
                                    "Type",
                                    "Status",
                                    "Size",
                                    "Uploaded",
                                ].map((heading) => (
                                    <th
                                        key={heading}
                                        scope="col"
                                        style={{
                                            padding: "14px 12px",
                                            borderBottom:
                                                "1px solid #e6e8ef",
                                        }}
                                    >
                                        {heading}
                                    </th>
                                ))}
                            </tr>
                        </thead>

                        <tbody>
                            {result.items.map((document) => (
                                <tr key={document.document_id}>
                                    <td
                                        style={{
                                            padding: "15px 12px",
                                            borderBottom:
                                                "1px solid #eef0f5",
                                            overflowWrap: "anywhere",
                                        }}
                                    >
                                        <strong>{document.file_name}</strong>
                                    </td>

                                    <td
                                        style={{
                                            padding: "15px 12px",
                                            borderBottom:
                                                "1px solid #eef0f5",
                                        }}
                                    >
                                        {document.document_type === "INVOICE"
                                            ? "Invoice"
                                            : "Purchase Order"}
                                    </td>

                                    <td
                                        style={{
                                            padding: "15px 12px",
                                            borderBottom:
                                                "1px solid #eef0f5",
                                        }}
                                    >
                                        <span className="aries-tag">
                                            {formatStatus(document.status)}
                                        </span>
                                    </td>

                                    <td
                                        style={{
                                            padding: "15px 12px",
                                            borderBottom:
                                                "1px solid #eef0f5",
                                        }}
                                    >
                                        {formatFileSize(document.file_size)}
                                    </td>

                                    <td
                                        style={{
                                            padding: "15px 12px",
                                            borderBottom:
                                                "1px solid #eef0f5",
                                        }}
                                    >
                                        {formatDate(document.created_at)}
                                    </td>
                                </tr>
                            ))}
                        </tbody>
                    </table>

                    {result.items.length === 0 && (
                        <p
                            role="status"
                            style={{
                                textAlign: "center",
                                padding: "32px 16px",
                            }}
                        >
                            No documents match your filters.
                        </p>
                    )}
                </div>

                <div
                    style={{
                        display: "flex",
                        justifyContent: "space-between",
                        alignItems: "center",
                        flexWrap: "wrap",
                        gap: "12px",
                        marginTop: "24px",
                    }}
                >
                    <p style={{ margin: 0 }}>
                        Showing {firstItem}–{lastItem} of{" "}
                        {result.total} documents
                    </p>

                    <nav
                        aria-label="Document pagination"
                        style={{
                            display: "flex",
                            gap: "10px",
                            alignItems: "center",
                        }}
                    >
                        <button
                            type="button"
                            className="aries-btn"
                            disabled={result.page <= 1}
                            onClick={() =>
                                setPage(result.page - 1)
                            }
                        >
                            Previous
                        </button>

                        <span>
                            Page {result.page} of {totalPages}
                        </span>

                        <button
                            type="button"
                            className="aries-btn"
                            disabled={result.page >= totalPages}
                            onClick={() =>
                                setPage(result.page + 1)
                            }
                        >
                            Next
                        </button>
                    </nav>
                </div>

                <p style={{ marginTop: "20px", opacity: 0.7 }}>
                    Demo mode: These documents are sample records
                    only. No documents are retrieved from the server.
                </p>
            </section>
        </AriesWorkspace>
    );
}
