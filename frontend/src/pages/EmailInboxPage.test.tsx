import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import EmailInboxPage from "./EmailInboxPage";
import { canManageEmail, emailService, groupEmailThreads } from "../services/emailService";
import type { EmailConnection, EmailMessage, EmailAttachment } from "../types/email";

const state = vi.hoisted(() => ({ role: "ADMIN" }));
vi.mock("../context/AuthContext", () => ({ useAuth: () => ({ user: { id: "user-1", role: state.role } }) }));
vi.mock("../components/layout/AriesWorkspace", () => ({ default: ({ children }: { children: import("react").ReactNode }) => <main>{children}</main> }));
const connection: EmailConnection = { id: "c1", provider: "GMAIL", account_label: "Company Gmail", readiness: "MOCK_VERIFIED", scopes: [], connected_at: null, disconnected_at: null, last_error_category: null };
const message: EmailMessage = { id: "m1", thread_id: "t1", subject: "Invoice December", sender_address: "supplier@example.com", received_at: null, classification: "INVOICE" };
const attachment: EmailAttachment = { id: "a1", normalized_filename: "invoice.pdf", mime_type: "application/pdf", size_bytes: 100, processing_result: "PENDING_REVIEW", document_id: null };
function openInbox() { return render(<MemoryRouter><EmailInboxPage /></MemoryRouter>); }
async function openMessage() { openInbox(); fireEvent.click(await screen.findByRole("button", { name: /Invoice December/ })); await screen.findByText("invoice.pdf"); }
beforeEach(() => {
    state.role = "ADMIN";
    vi.spyOn(emailService, "connections").mockResolvedValue([connection]);
    vi.spyOn(emailService, "messages").mockResolvedValue([message]);
    vi.spyOn(emailService, "attachments").mockResolvedValue([attachment]);
    vi.spyOn(emailService, "importAttachment").mockResolvedValue({ processing_result: "IMPORTED", document_id: "d1" });
    vi.spyOn(emailService, "sync").mockResolvedValue({ messages: 1, documents: 1, duplicates: 0, review: 0, rejected: 0, has_more: false });
});
afterEach(() => { cleanup(); vi.restoreAllMocks(); });
describe("email permissions and grouping", () => {
    it.each(["ADMIN", "OWNER"])("allows %s", role => expect(canManageEmail(role)).toBe(true));
    it.each(["EMPLOYEE", "VIEWER", undefined])("denies %s", role => expect(canManageEmail(role)).toBe(false));
    it("groups threads without merging unrelated missing thread IDs", () => {
        expect(groupEmailThreads([message, { ...message, id: "m2" }, { ...message, id: "m3", thread_id: null }, { ...message, id: "m4", thread_id: null }]).map(g => g.length)).toEqual([2, 1, 1]);
    });
});
describe("email inbox", () => {
    it("denies unauthorized access before fetching accounts", () => { state.role = "EMPLOYEE"; openInbox(); expect(screen.getByRole("alert")).toHaveTextContent("Access denied"); expect(emailService.connections).not.toHaveBeenCalled(); });
    it("shows empty accounts", async () => { vi.mocked(emailService.connections).mockResolvedValue([]); openInbox(); expect(await screen.findByText(/No email accounts connected/)).toBeInTheDocument(); });
    it("shows account fetch failures", async () => { vi.mocked(emailService.connections).mockRejectedValue(new Error("failure")); openInbox(); expect(await screen.findByRole("alert")).toHaveTextContent("Unable to load email accounts"); });
    it("shows metadata and honest preview limitations", async () => { await openMessage(); expect(screen.getByText(/Email body preview/)).toBeInTheDocument(); expect(screen.getByText(/Attachment content preview is unavailable/)).toBeInTheDocument(); expect(screen.getByText(/Message classification: INVOICE/)).toBeInTheDocument(); });
    it("requires explicit classification before import and links the result", async () => {
        await openMessage(); const button = screen.getByRole("button", { name: "Confirm type and import" }); expect(button).toBeDisabled();
        fireEvent.change(screen.getByLabelText("Review document type"), { target: { value: "PO" } }); fireEvent.click(button);
        expect(await screen.findByRole("link", { name: /Open linked document/ })).toHaveAttribute("href", "/documents/d1");
        expect(emailService.importAttachment).toHaveBeenCalledWith("c1", "m1", "a1", "PO");
    });
    it("reports failed import without inventing a link", async () => { vi.mocked(emailService.importAttachment).mockRejectedValue(new Error("failure")); await openMessage(); fireEvent.change(screen.getByLabelText("Review document type"), { target: { value: "INVOICE" } }); fireEvent.click(screen.getByRole("button", { name: "Confirm type and import" })); expect(await screen.findByText(/operation could not be confirmed/)).toBeInTheDocument(); expect(screen.queryByRole("link", { name: /Open linked document/ })).not.toBeInTheDocument(); });
    it("does not offer import for an already linked attachment", async () => { vi.mocked(emailService.attachments).mockResolvedValue([{ ...attachment, processing_result: "IMPORTED", document_id: "existing" }]); await openMessage(); expect(screen.getByRole("link", { name: /Open linked document/ })).toHaveAttribute("href", "/documents/existing"); expect(screen.queryByRole("button", { name: "Confirm type and import" })).not.toBeInTheDocument(); });
    it("disables sync and import for disconnected accounts", async () => { vi.mocked(emailService.connections).mockResolvedValue([{ ...connection, disconnected_at: "2026-12-01" }]); await openMessage(); expect(screen.getByRole("button", { name: "Sync email" })).toBeDisabled(); expect(screen.queryByRole("button", { name: "Confirm type and import" })).not.toBeInTheDocument(); });
    it("renders untrusted subject as literal text", async () => { const subject = '<img src=x onerror="alert(1)">'; vi.mocked(emailService.messages).mockResolvedValue([{ ...message, subject }]); const { container } = openInbox(); expect(await screen.findByRole("button", { name: /<img src=x/ })).toBeInTheDocument(); expect(container.querySelector("img")).toBeNull(); });
    it("shows bounded sync summary", async () => { openInbox(); fireEvent.click(await screen.findByRole("button", { name: "Sync email" })); expect(await screen.findByText(/Sync batch finished/)).toBeInTheDocument(); expect(emailService.sync).toHaveBeenCalledWith("c1"); });
    it("expands Manage email connection accordion, switches providers, and creates consent record", async () => {
        vi.spyOn(emailService, "connect").mockResolvedValue(connection);
        vi.spyOn(emailService, "disconnect").mockResolvedValue(undefined);
        const { container } = openInbox();
        expect(container.querySelector("details")).toBeNull();
        const toggle = await screen.findByRole("button", { name: /Manage email connection/i });
        fireEvent.click(toggle);
        expect(toggle).toHaveAttribute("aria-expanded", "true");
        fireEvent.click(screen.getByRole("button", { name: /Authorized business IMAP/i }));
        fireEvent.change(screen.getByPlaceholderText("invoices@company.com"), { target: { value: "ap@company.com" } });
        fireEvent.click(screen.getByRole("checkbox", { name: /I authorize read-only access/i }));
        fireEvent.click(screen.getByRole("button", { name: /Create consent record/i }));
        expect(await screen.findByText(/Consent record created/i)).toBeInTheDocument();
        expect(emailService.connect).toHaveBeenCalledWith("IMAP", "ap@company.com");
    });
});
