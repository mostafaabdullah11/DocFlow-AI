import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { MemoryRouter } from "react-router-dom";
import DocumentViewer from "./DocumentViewer";
import ExtractionEvidencePanel from "./ExtractionEvidencePanel";
import { boxStyle, confidenceLabel, extractionApi } from "../../services/extractionEvidence";
import type { Evidence, ExtractionHistory } from "../../services/extractionEvidence";
import { workspaceApi } from "../../services/workspaceService";
import type { LocalDocument } from "../../services/workspaceService";

const source: Evidence = {
    id: "box-1", target: "FIELD", field_name: "supplier_name", page: 2,
    bbox: [0.25, 0.125, 0.75, 0.375], source_text: "شركة النور",
    method: "OCR", confidence: "0.94", raw_confidence: 0.87, reasons: ["OCR_QUALITY"],
};
const history = (language = "mixed"): ExtractionHistory => ({
    language, latest_attempt: 2,
    items: [{ attempt: 1, outcome: "FAILED" }, {
        attempt: 2, outcome: "SUCCESS", method: "OCR", is_mock: true,
        ai_payload: { items: [{ line_no: 7 }, { line_no: 2 }] },
        extraction_v2: {
            language, fields: {
                supplier_name: {
                    confidence: 0.94, raw_confidence: 0.87, reasons: ["OCR_QUALITY"],
                }
            }
        },
    }],
});
const doc: LocalDocument = {
    document_id: "doc-1", company_id: "company-1", uploaded_by: "user-1",
    document_type: "INVOICE", status: "PENDING_REVIEW", file_name: "invoice.pdf",
    content_type: "application/pdf", file_size: 100, page_count: 2,
    created_at: "2026-12-11T00:00:00Z", updated_at: "2026-12-11T00:00:00Z",
    is_fixture: false, extraction: null,
};
function panel() {
    const onSelect = vi.fn();
    const onEvidence = vi.fn();
    render(<ExtractionEvidencePanel id="doc-1" selected={null} onSelect={onSelect} onEvidence={onEvidence} />);
    return { onSelect, onEvidence };
}
beforeEach(() => {
    vi.spyOn(extractionApi, "history").mockResolvedValue(history());
    vi.spyOn(extractionApi, "evidence").mockResolvedValue({ items: [source] });
    vi.spyOn(extractionApi, "corrections").mockResolvedValue({ items: [] });
});
afterEach(() => { cleanup(); vi.restoreAllMocks(); vi.unstubAllGlobals(); });

describe("normalized extraction evidence", () => {
    it("uses normalized percentages independent of zoom", () => {
        expect(boxStyle(source.bbox)).toEqual({ left: "25%", top: "12.5%", width: "50%", height: "25%" });
    });
    it.each([[0, 0, 0, 1], [-1, 0, 1, 1], [0, 0, 2, 1], [0, 0, NaN, 1], [0, 1, 1, 0], [0, 1]].map(coords => ({ coords })))("rejects invalid box $coords", ({ coords }) => {
        expect(boxStyle(coords)).toBeUndefined();
    });
    it("distinguishes missing confidence from zero confidence", () => {
        expect(confidenceLabel(null)).toBe("Not scored");
        expect(confidenceLabel(0)).toBe("0%");
        expect(confidenceLabel("0.94")).toBe("94%");
        expect(confidenceLabel(1.2)).toBe("Not scored");
    });
});

describe("AI evidence review", () => {
    it.each([["en", "English"], ["ar", "Arabic"], ["mixed", "Mixed Arabic / English"]])("shows %s language and mock provenance", async (code, label) => {
        vi.mocked(extractionApi.history).mockResolvedValue(history(code));
        panel();
        expect(await screen.findByText(`Language: ${label} · Mock extraction`)).toBeTruthy();
        const text = await screen.findByText("شركة النور");
        expect(text.getAttribute("dir")).toBe("auto");
        expect(screen.getAllByText("Calibrated: 94% · Raw: 87%").length).toBeGreaterThan(0);
    });
    it("selects a box with the keyboard", async () => {
        const { onSelect } = panel();
        const button = await screen.findByRole("button", { name: /supplier_name/ });
        button.focus();
        await userEvent.keyboard("{Enter}");
        expect(onSelect).toHaveBeenCalledWith(expect.objectContaining({ id: source.id, currentRun: true }));
    });
    it("filters malformed boxes and does not invent evidence", async () => {
        vi.mocked(extractionApi.evidence).mockResolvedValue({ items: [{ ...source, bbox: [0, 0, 0, 1] }] });
        const { onEvidence } = panel();
        expect(await screen.findByText("No valid source boxes available for this run.")).toBeTruthy();
        expect(onEvidence).toHaveBeenCalledWith([]);
    });
    it("shows an error instead of claiming evidence is absent", async () => {
        vi.mocked(extractionApi.evidence).mockRejectedValue(new Error("offline"));
        panel();
        expect(await screen.findByRole("alert")).toHaveTextContent("Evidence unavailable");
        expect(screen.queryByText("No valid source boxes available for this run.")).toBeNull();
    });
    it("requests the selected historical run without highlighting current fields", async () => {
        const { onSelect } = panel();
        await screen.findByText(/Mock extraction/);
        fireEvent.change(screen.getByLabelText("Extraction run"), { target: { value: "1" } });
        await waitFor(() => expect(extractionApi.evidence).toHaveBeenCalledWith("doc-1", 1, expect.anything()));
        fireEvent.click(await screen.findByRole("button", { name: /supplier_name/ }));
        expect(onSelect).toHaveBeenLastCalledWith(expect.objectContaining({ currentRun: false }));
    });
    it("maps non-contiguous line numbers to review rows", async () => {
        vi.mocked(extractionApi.evidence).mockResolvedValue({ items: [{ ...source, target: "LINE_ITEM", field_name: "items[7]" }] });
        const { onSelect } = panel();
        await screen.findByText(/Mock extraction/);
        fireEvent.click(await screen.findByRole("button", { name: /items\[7\]/ }));
        expect(onSelect).toHaveBeenCalledWith(expect.objectContaining({ reviewRow: 1 }));
    });
    it("displays the original AI value and the human correction", async () => {
        vi.mocked(extractionApi.corrections).mockResolvedValue({ items: [{ id: "c1", field_name: "po_reference", ai_value: "PO-1", human_value: "PO-2", corrected_at: "2026-12-11" }] });
        panel();
        fireEvent.click(screen.getByText("Field correction history"));
        expect(await screen.findByText("PO-1")).toBeTruthy();
        expect(screen.getByText("PO-2")).toBeTruthy();
    });
    it("navigates to the source page and keeps image and boxes in the same zoom container", async () => {
        vi.spyOn(workspaceApi, "preview").mockResolvedValue(new Blob(["preview"], { type: "image/png" }));
        vi.stubGlobal("URL", Object.assign(class extends URL { }, { createObjectURL: vi.fn(() => "blob:test"), revokeObjectURL: vi.fn() }));
        const { container } = render(<MemoryRouter><DocumentViewer document={doc} showEvidence /></MemoryRouter>);
        fireEvent.click(await screen.findByRole("button", { name: /supplier_name/ }));
        await screen.findByText("Page 2 of 2");
        await screen.findByAltText("invoice.pdf, page 2");
        const box = container.querySelector<HTMLElement>(".evidence-box--selected");
        expect(box?.style.left).toBe("25%");
        expect(box?.parentElement?.style.width).toBe("100%");
        fireEvent.click(screen.getByRole("button", { name: "Zoom in" }));
        expect(box?.parentElement?.style.width).toBe("125%");
        expect(box?.style.left).toBe("25%");
    });
});
