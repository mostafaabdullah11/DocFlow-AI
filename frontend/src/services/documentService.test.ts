
import { describe, expect, it } from "vitest";

import { listDocuments } from "./documentService";

describe("Document Service", () => {
    it("returns five documents by default", () => {
        const result = listDocuments();

        expect(result.items).toHaveLength(5);
        expect(result.total).toBe(12);
        expect(result.page).toBe(1);
        expect(result.page_size).toBe(5);
    });

    it("sorts documents by newest first", () => {
        const result = listDocuments();

        expect(result.items[0].document_id).toBe("doc-001");
        expect(result.items[4].document_id).toBe("doc-005");
    });

    it("searches filenames case-insensitively", () => {
        const result = listDocuments({
            search: "INVOICE_OCTOBER",
        });

        expect(result.total).toBe(1);
        expect(result.items[0].document_id).toBe("doc-001");
    });

    it("ignores surrounding search whitespace", () => {
        const result = listDocuments({
            search: "  equipment_order  ",
        });

        expect(result.total).toBe(1);
        expect(result.items[0].document_id).toBe("doc-008");
    });

    it("filters documents by invoice type", () => {
        const result = listDocuments({
            documentType: "INVOICE",
        });

        expect(result.total).toBe(6);
        expect(
            result.items.every(
                (document) => document.document_type === "INVOICE"
            )
        ).toBe(true);
    });

    it("filters documents by purchase order type", () => {
        const result = listDocuments({
            documentType: "PO",
        });

        expect(result.total).toBe(6);
        expect(
            result.items.every(
                (document) => document.document_type === "PO"
            )
        ).toBe(true);
    });

    it("filters by document status", () => {
        const result = listDocuments({
            status: "APPROVED",
        });

        expect(result.total).toBe(3);
        expect(
            result.items.every(
                (document) => document.status === "APPROVED"
            )
        ).toBe(true);
    });

    it("combines search, type, and status filters", () => {
        const result = listDocuments({
            search: "purchase_order",
            documentType: "PO",
            status: "APPROVED",
        });

        expect(result.total).toBe(1);
        expect(result.items[0].document_id).toBe("doc-002");
    });

    it("supports pagination", () => {
        const page1 = listDocuments({ page: 1 });
        const page2 = listDocuments({ page: 2 });
        const page3 = listDocuments({ page: 3 });

        expect(page1.items).toHaveLength(5);
        expect(page2.items).toHaveLength(5);
        expect(page3.items).toHaveLength(2);

        expect(page2.items[0].document_id).toBe("doc-006");
        expect(page3.items[0].document_id).toBe("doc-011");
    });

    it("supports custom page sizes", () => {
        const result = listDocuments({
            page: 2,
            pageSize: 4,
        });

        expect(result.items).toHaveLength(4);
        expect(result.page_size).toBe(4);
        expect(result.items[0].document_id).toBe("doc-005");
    });

    it("clamps pages beyond the last page", () => {
        const result = listDocuments({
            page: 100,
        });

        expect(result.page).toBe(3);
        expect(result.items).toHaveLength(2);
    });

    it("handles invalid pagination values", () => {
        const result = listDocuments({
            page: -5,
            pageSize: 0,
        });

        expect(result.page).toBe(1);
        expect(result.page_size).toBe(5);
        expect(result.items).toHaveLength(5);
    });

    it("returns an empty result when nothing matches", () => {
        const result = listDocuments({
            search: "nonexistent_document_xyz",
        });

        expect(result.items).toHaveLength(0);
        expect(result.total).toBe(0);
        expect(result.page).toBe(1);
    });

    it("does not mutate the original mock records", () => {
        const first = listDocuments();
        first.items.pop();

        const second = listDocuments();

        expect(second.items).toHaveLength(5);
        expect(second.total).toBe(12);
    });
});
