import type { ReactNode } from "react";
import {
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { apiRequest, apiRequestBlob } from "../services/api";
import BusinessWorkspacePage from "../pages/BusinessWorkspacePage";
import BusinessExtendedPage from "../pages/BusinessExtendedPage";
import { AccountPanel, AuditPanel } from "../pages/LiveAccountPanel";
import SecurityPanel, { RecoveryCodes } from "../pages/SecurityPanel";
import type { UserRole } from "../types/auth";

const authState = vi.hoisted(() => ({
  isAdmin: true,
  role: "OWNER" as UserRole,
  refreshCurrentUser: vi.fn().mockResolvedValue(null),
  logout: vi.fn(),
}));

vi.mock("../context/AuthContext", () => ({
  useAuth: () => ({
    isAdmin: authState.isAdmin,
    isAuthenticated: true,
    isInitializing: false,
    user: {
      id: "user-1",
      company_id: "company-1",
      full_name: "Omar Hassan",
      email: "omar@nilehorizon.example",
      role: authState.role,
      is_active: true,
      created_at: null,
    },
    refreshCurrentUser: authState.refreshCurrentUser,
    logout: authState.logout,
  }),
}));

vi.mock("../components/layout/AriesWorkspace", () => ({
  default: ({ children }: { children: ReactNode }) => <main>{children}</main>,
}));

vi.mock("../services/api", async (original) => ({
  ...(await original<typeof import("../services/api")>()),
  apiRequest: vi.fn(),
  apiRequestBlob: vi.fn(),
}));

const api = vi.mocked(apiRequest);
const apiBlob = vi.mocked(apiRequestBlob);

beforeEach(() => {
  authState.isAdmin = true;
  authState.role = "OWNER";
  authState.refreshCurrentUser.mockClear();
  authState.logout.mockClear();
  api.mockReset();
  apiBlob.mockReset();
});

afterEach(() => {
  vi.restoreAllMocks();
});

describe("V22 BusinessWorkspacePage redesigned workflows", () => {
  it("manages work queue selection, comment editing, approval confirmation, and bulk archive", async () => {
    vi.spyOn(window, "confirm").mockReturnValue(true);

    const queueDoc = {
      id: "doc-101",
      name: "INV-2026-101.pdf",
      number: "INV-101",
      supplier: "Nile Logistics",
      date: "2026-12-24",
      amount: "18500.00",
      currency: "EGP",
      status: "REVIEWED",
      archived: false,
      revision: "rev-101",
      document_type: "INVOICE",
      can_review: true,
      can_approve: true,
      can_reject: true,
      denial: null,
      risk_level: "LOW",
      required_steps: 1,
      completed_steps: 0,
      next_step_roles: ["OWNER", "ADMIN"],
      validation_errors: 0,
      low_confidence: 0,
      comments: [
        {
          id: "c-1",
          body: "Initial check passed",
          author: "Omar Hassan",
          author_id: "user-1",
          at: "2026-12-24T09:00:00Z",
        },
      ],
      timeline: [{ step: "UPLOADED", actor: "Omar Hassan" }],
    };

    api.mockImplementation((path) => {
      if (path === "/operations/work-queue") {
        return Promise.resolve({
          items: [queueDoc],
          total: 1,
          size: 10,
          counters: { pending: 1, reviewed: 1 },
        });
      }
      if (path === "/operations/work-queue/bulk") {
        return Promise.resolve({
          results: [{ id: "doc-101", outcome: "ARCHIVED" }],
        });
      }
      return Promise.resolve({});
    });

    render(
      <MemoryRouter initialEntries={["/operations/business?tab=work"]}>
        <BusinessWorkspacePage />
      </MemoryRouter>,
    );

    const docBtn = await screen.findByRole("button", {
      name: "INV-2026-101.pdf",
    });
    fireEvent.click(docBtn);

    expect(
      await screen.findByText(/Omar Hassan: Initial check passed/),
    ).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Edit" }));
    fireEvent.change(screen.getByLabelText("Edit comment"), {
      target: { value: "Updated verified note" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save comment" }));

    await waitFor(() =>
      expect(api).toHaveBeenCalledWith(
        "/operations/comments/c-1",
        expect.objectContaining({ method: "PATCH" }),
      ),
    );

    fireEvent.click(await screen.findByRole("button", { name: "Approve" }));
    fireEvent.click(
      await screen.findByRole("button", { name: "Confirm approve" }),
    );

    await waitFor(() =>
      expect(api).toHaveBeenCalledWith(
        "/operations/documents/doc-101/actions",
        expect.objectContaining({
          method: "POST",
          body: expect.objectContaining({ action: "approve" }),
        }),
      ),
    );

    fireEvent.click(
      await screen.findByRole("checkbox", { name: "Select INV-2026-101.pdf" }),
    );
    fireEvent.change(screen.getByLabelText("Batch reason"), {
      target: { value: "End of quarter archive batch" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Archive selected" }));

    expect(await screen.findByText("Batch results")).toBeInTheDocument();
  });

  it("renders analytics charts, evaluates forecast, and downloads CSV report", async () => {
    vi.spyOn(URL, "createObjectURL").mockReturnValue("blob:report");
    vi.spyOn(URL, "revokeObjectURL").mockImplementation(() => undefined);

    api.mockImplementation((path) => {
      if (path === "/operations/analytics/overview") {
        return Promise.resolve({
          balances_as_of_now: {
            EGP: { total: "500000", invoiced: "350000", remaining: "150000" },
          },
          monthly: [{ currency: "EGP", month: "2026-12", gross: "350000" }],
          suppliers: [
            { currency: "EGP", supplier: "Nile Logistics", gross: "350000" },
          ],
          orders: [],
          outstanding: [{ po: "PO-001", remaining: "150000" }],
          verifications: [],
          source: "SYNTHETIC_LEDGER",
        });
      }
      if (path === "/operations/analytics/forecast") {
        return Promise.resolve({
          status: "READY",
          explanation: "Projected from 3 monthly intervals",
          forecast: [{ month: "2027-01", midpoint: "180000" }],
          references: ["PO-001"],
        });
      }
      return Promise.resolve({
        source: "WORKSPACE_DOCUMENTS",
        date_basis: "INVOICE_DATE",
        rows: [{ supplier: "Nile Logistics", spend: "350000" }],
        references: [],
      });
    });

    apiBlob.mockResolvedValue(new Blob(["supplier,spend\n"], { type: "text/csv" }));

    render(
      <MemoryRouter initialEntries={["/operations/business?tab=reports"]}>
        <BusinessWorkspacePage />
      </MemoryRouter>,
    );

    expect(
      await screen.findByText("Current ledger balances (not date filtered)"),
    ).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Currency"), {
      target: { value: "egp" },
    });
    fireEvent.click(
      screen.getByRole("button", {
        name: "Run forecast (all available months)",
      }),
    );

    expect(
      await screen.findByText(/READY: Projected from 3 monthly intervals/),
    ).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "CSV" }));
    await waitFor(() => expect(apiBlob).toHaveBeenCalledTimes(1));
  });

  it("previews, confirms, and posts a reviewed financial match in Verification Fixtures", async () => {
    api.mockImplementation((path) => {
      if (path === "/operations/reconciliation") {
        return Promise.resolve({
          balanced: true,
          rows: [{ order: "PO-001", remaining: "150000" }],
        });
      }
      if (path === "/operations/financial/match-preview") {
        return Promise.resolve({
          revision: "rev-match-1",
          before: { gross: "500000", remaining: "150000" },
          after: { gross: "500000", remaining: "100000" },
          allocation: { invoice: "INV-003", order: "PO-001", gross: "50000" },
        });
      }
      return Promise.resolve({});
    });

    render(
      <MemoryRouter initialEntries={["/operations/business?tab=fixtures"]}>
        <BusinessWorkspacePage />
      </MemoryRouter>,
    );

    expect(
      await screen.findByText("Reconciliation: Balanced"),
    ).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Invoice line ID"), {
      target: { value: "INV-003" },
    });
    fireEvent.change(screen.getByLabelText("PO line ID"), {
      target: { value: "PO-001" },
    });
    fireEvent.change(screen.getAllByLabelText("Quantity")[1], {
      target: { value: "5" },
    });
    fireEvent.change(screen.getByLabelText("Gross"), {
      target: { value: "50000" },
    });
    fireEvent.change(screen.getAllByLabelText("Reason")[1], {
      target: { value: "Verified against signed delivery note" },
    });

    fireEvent.click(screen.getByRole("button", { name: "Preview allocation" }));
    expect(await screen.findByText("Confirm match")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Confirm match" }));
    const postBtn = await screen.findByRole("button", {
      name: "Post confirmed allocation",
    });
    fireEvent.click(postBtn);

    await waitFor(() =>
      expect(api).toHaveBeenCalledWith(
        "/operations/financial/allocations",
        expect.objectContaining({ method: "POST" }),
      ),
    );
  });
});

describe("V22 BusinessExtendedPage redesigned views", () => {
  it("renders PO Matching workstation, candidate scores, and submits decision", async () => {
    vi.spyOn(window, "confirm").mockReturnValue(true);

    api.mockImplementation((path) => {
      if (path === "/operations/intelligence/documents") {
        return Promise.resolve([{ id: "inv-1", name: "INV-2026-500.pdf" }]);
      }
      if (path === "/operations/intelligence/documents/inv-1") {
        return Promise.resolve({
          revision: "rev-intel-1",
          candidates: [
            {
              po_id: "PO-500",
              candidate_score: 0.92,
              calibrated_confidence: 0.89,
              ambiguity_margin: 0.4,
              reasons: ["Supplier and currency match"],
              conflicts: [],
              proposed_line_links: [{ invoice_line: 1, po_line: 1 }],
            },
          ],
          duplicates: [
            {
              candidate_id: "dup-1",
              basis: "SAME_NUMBER",
              similarity_score: 0.98,
            },
          ],
          decisions: [],
        });
      }
      return Promise.resolve({});
    });

    render(
      <MemoryRouter
        initialEntries={["/operations/business/extended?view=matching"]}
      >
        <BusinessExtendedPage />
      </MemoryRouter>,
    );

    const select = await screen.findByLabelText("Invoice");
    fireEvent.change(select, { target: { value: "inv-1" } });

    expect(await screen.findByText("Score 92.0%")).toBeInTheDocument();
    expect(screen.getByText(/SAME_NUMBER/)).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Review reason"), {
      target: { value: "Verified exact PO line match" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Accept suggestion" }));

    await waitFor(() =>
      expect(api).toHaveBeenCalledWith(
        "/operations/intelligence/documents/inv-1/decisions",
        expect.objectContaining({ method: "POST" }),
      ),
    );
  });

  it("renders Financial Insights with truncated SHA digests, supplier profiles, and forecast", async () => {
    const sha = "0623bc96223344556677889900aabbccddeeff11223344556677889900aabbcc";

    api.mockImplementation((path) => {
      if (path === "/operations/extended/metrics") {
        return Promise.resolve({
          currencies: { EGP: { gross: "500000", remaining: "150000" } },
          exceptions: [{ order_digest: sha, issue: "OVER_INVOICED" }],
          receivables: [{ customer: "Cairo Trade", due: "40000" }],
        });
      }
      if (path === "/operations/extended/suppliers") {
        return Promise.resolve({
          profiles: [
            {
              supplier: "Nile Horizon",
              gross: "350000",
              share: 0.7,
              monthly: [{ month: "2026-12", gross: "350000" }],
              references: ["PO-001"],
            },
          ],
          forecast: {
            status: "AVAILABLE",
            explanation: "80% confidence band",
            forecast: [{ period: "2027-01", expected: "120000" }],
          },
        });
      }
      return Promise.resolve({});
    });

    render(
      <MemoryRouter
        initialEntries={["/operations/business/extended?view=insights"]}
      >
        <BusinessExtendedPage />
      </MemoryRouter>,
    );

    expect(await screen.findByText("0623bc962233…")).toBeInTheDocument();
    expect(await screen.findByText("Nile Horizon")).toBeInTheDocument();
    expect(screen.getByText(/70.0%/)).toBeInTheDocument();

    fireEvent.click(
      screen.getByRole("button", { name: "Evaluate financial alerts" }),
    );
    await waitFor(() =>
      expect(api).toHaveBeenCalledWith(
        "/operations/extended/alerts/evaluate",
        expect.objectContaining({ method: "POST" }),
      ),
    );
  });
});

describe("V22 Account, Security, and Audit panels", () => {
  it("saves profile, validates password rules, updates notifications, and saves company policies", async () => {
    api.mockImplementation((path, options) => {
      if (path === "/account/profile" && !options?.method) {
        return Promise.resolve({
          id: "user-1",
          full_name: "Omar Hassan",
          email: "omar@nilehorizon.example",
          role: "OWNER",
          phone: "+201000000000",
          theme_preference: "LIGHT",
          must_change_password: false,
        });
      }
      if (path === "/account/profile" && options?.method === "PATCH") {
        return Promise.resolve({
          id: "user-1",
          full_name: "Omar H. Updated",
          email: "omar@nilehorizon.example",
          role: "OWNER",
          phone: "+201000000000",
          theme_preference: "DARK",
          must_change_password: false,
        });
      }
      if (path === "/account/notification-preferences" && !options?.method) {
        return Promise.resolve([{ event_code: "N1", in_app_enabled: true }]);
      }
      if (path === "/account/notification-preferences" && options?.method === "PUT") {
        return Promise.resolve({ event_code: "N1", in_app_enabled: false });
      }
      if (path === "/auth/mfa/status") {
        return Promise.resolve({ enabled: false });
      }
      if (path === "/auth/sessions") {
        return Promise.resolve({ items: [] });
      }
      if (path === "/company" && !options?.method) {
        return Promise.resolve({ id: "company-1", name: "Nile Horizon" });
      }
      if (path === "/company/settings" && !options?.method) {
        return Promise.resolve({
          company_id: "company-1",
          default_currency: "EGP",
          dual_approval_threshold: "50000",
          enforce_separation_of_duties: true,
          require_2fa_for_privileged: false,
          duplicate_window_days: 30,
        });
      }
      return Promise.resolve({});
    });

    render(<AccountPanel section="all" />);

    const nameInput = await screen.findByLabelText("Full name");
    fireEvent.change(nameInput, { target: { value: "Omar H. Updated" } });
    fireEvent.change(screen.getByLabelText("Preferred theme"), {
      target: { value: "DARK" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save profile" }));

    expect(await screen.findByText("Profile saved.")).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Current password"), {
      target: { value: "CurrentValid#2026" },
    });
    fireEvent.change(
      screen.getByLabelText("New password (at least 12 characters)"),
      { target: { value: "DifferentPass#1" } },
    );
    fireEvent.change(screen.getByLabelText("Confirm new password"), {
      target: { value: "MismatchPass#2" },
    });
    fireEvent.click(
      screen.getByRole("button", { name: "Change password and sign out" }),
    );
    expect(
      await screen.findByText("Passwords do not match."),
    ).toBeInTheDocument();

    fireEvent.click(screen.getByLabelText("Processing completed"));
    expect(
      await screen.findByText("Notification preference saved."),
    ).toBeInTheDocument();

    const companyInput = await screen.findByLabelText("Company name");
    fireEvent.change(companyInput, {
      target: { value: "Nile Horizon Trading Co." },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save company name" }));
    expect(
      await screen.findByText("Company settings saved."),
    ).toBeInTheDocument();

    fireEvent.click(
      screen.getByRole("button", { name: "Save policy settings" }),
    );
    await waitFor(() =>
      expect(api).toHaveBeenCalledWith(
        "/company/settings",
        expect.objectContaining({ method: "PUT" }),
      ),
    );
  });

  it("uses the Settings enrollment URI even if the server also provides an SVG", async () => {
    api.mockImplementation(async (path) => {
      if (path === "/auth/mfa/status") return { enabled: false };
      if (path === "/auth/sessions") return { items: [] };
      if (path === "/auth/mfa/setup") return {
        secret: "JBSWY3DPEHPK3PXP",
        otpauth_uri: "otpauth://totp/Test?secret=JBSWY3DPEHPK3PXP",
        qr_svg: "<svg/>",
      };
      throw new Error("Unexpected request");
    });
    render(<SecurityPanel />);
    fireEvent.click(await screen.findByRole("button", { name: "Set up authenticator" }));
    const qr = await screen.findByRole("img", { name: "Scan this authenticator setup QR code" });
    expect(qr.tagName).toBe("svg");
    expect(qr).not.toHaveAttribute("src");
    fireEvent.click(screen.getByRole("button", { name: "Enable MFA" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Enter six ASCII digits.");
    fireEvent.click(screen.getByRole("button", { name: "Cancel setup" }));
    expect(qr).not.toBeInTheDocument();
    expect(screen.queryByDisplayValue("JBSWY3DPEHPK3PXP")).toBeNull();
  });

  it("enrolls MFA, displays recovery codes, and revokes active sessions", async () => {
    vi.spyOn(window, "confirm").mockReturnValue(true);

    api.mockImplementation((path, options) => {
      if (path === "/auth/mfa/status") {
        return Promise.resolve({ enabled: false });
      }
      if (path === "/auth/sessions" && !options?.method) {
        return Promise.resolve({
          items: [
            {
              id: "sess-other",
              user_agent: "Firefox Windows",
              ip_address: "192.0.2.10",
              last_used_at: "2026-12-24T10:00:00Z",
              is_current: false,
            },
          ],
        });
      }
      if (path === "/auth/mfa/setup") {
        return Promise.resolve({
          secret: "JBSWY3DPEHPK3PXP",
          qr_svg: "<svg xmlns='http://www.w3.org/2000/svg'></svg>",
        });
      }
      if (path === "/auth/mfa/enable") {
        return Promise.resolve({
          recovery_codes: ["ABCD-1234", "EFGH-5678"],
        });
      }
      return Promise.resolve({});
    });

    render(<SecurityPanel />);

    const setupBtn = await screen.findByRole("button", {
      name: "Set up authenticator",
    });
    fireEvent.click(setupBtn);

    expect(
      await screen.findByDisplayValue("JBSWY3DPEHPK3PXP"),
    ).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Verification code"), {
      target: { value: "123456" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Enable MFA" }));

    expect(
      await screen.findByText("Save your recovery codes"),
    ).toBeInTheDocument();
    expect(screen.getByText("ABCD-1234")).toBeInTheDocument();

    fireEvent.click(
      screen.getByLabelText("I saved my recovery codes securely."),
    );
    fireEvent.click(
      screen.getByRole("button", { name: "Continue to sign in" }),
    );
    expect(authState.logout).toHaveBeenCalledTimes(1);
  });

  it("handles RecoveryCodes clipboard notice and AuditPanel verification, details, and export", async () => {
    vi.spyOn(URL, "createObjectURL").mockReturnValue("blob:audit");
    vi.spyOn(URL, "revokeObjectURL").mockImplementation(() => undefined);

    const done = vi.fn();
    const { unmount } = render(
      <RecoveryCodes codes={["CODE-0001"]} done={done} />,
    );
    fireEvent.click(screen.getByRole("button", { name: "Copy codes" }));
    expect(await screen.findByRole("status")).toBeInTheDocument();
    unmount();

    api.mockImplementation((path) => {
      if (path === "/audit-logs") {
        return Promise.resolve({
          items: [
            {
              id: "aud-1",
              actor_user_id: "user-1",
              actor_role: "OWNER",
              action: "document.approved",
              entity_type: "document",
              entity_id: "doc-1",
              outcome: "SUCCESS",
              created_at: "2026-12-24T12:00:00Z",
              details: { note: "ok" },
              ip_address: "127.0.0.1",
              request_id: "req-1",
              user_agent: "Chrome",
            },
          ],
          total: 1,
          page: 1,
          size: 25,
        });
      }
      if (path === "/audit-logs/verify") {
        return Promise.resolve({
          valid: true,
          first_broken_id: null,
          checked: 42,
        });
      }
      return Promise.resolve({});
    });
    apiBlob.mockResolvedValue(new Blob(["id,action\n"], { type: "text/csv" }));

    render(<AuditPanel />);

    expect(await screen.findByText("document.approved")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "View" }));
    expect(await screen.findByText(/Audit entry aud-1/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Close details" }));

    fireEvent.click(screen.getByRole("button", { name: "Verify integrity" }));
    expect(
      await screen.findByText("Chain valid: 42 checked."),
    ).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Export CSV" }));
    await waitFor(() => expect(apiBlob).toHaveBeenCalledTimes(1));
  });
});
