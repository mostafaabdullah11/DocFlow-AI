import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import RoleDashboardPage from "./RoleDashboardPage";
import type { RoleDashboardData } from "./RoleDashboardPage";
import type { User, UserRole } from "../types/auth";
import type { ReactNode } from "react";

const mocks = vi.hoisted(() => ({ user: null as User | null, request: vi.fn() }));
vi.mock("../context/AuthContext", () => ({ useAuth: () => ({ user: mocks.user }) }));
vi.mock("../services/api", async (importOriginal) => ({
  ...await importOriginal<typeof import("../services/api")>(),
  apiRequest: mocks.request,
}));
vi.mock("../components/layout/AriesWorkspace", () => ({
  default: ({ title, children }: { title: string; children: ReactNode }) => <main><h1>{title}</h1>{children}</main>,
}));

const companyData: RoleDashboardData = {
  my_work: { processing: 3, awaiting_review: 4, rejected: 2, approved: 11 },
  unread_notifications: 9,
  permissions: ["analytics:view"],
  company_counts: {
    total_uploaded_documents: 40, total_processed_documents: 27, approved_documents: 18,
    rejected_documents: 4, unacknowledged_validation_errors: 5,
    low_confidence_warnings: 6, documents_with_open_anomalies: 7,
  },
  financial_orders: [
    { currency: "EGP", order_count: 3, ordered: "123456789.012345", invoiced: "1000.00", remaining: "123455789.012345" },
    { currency: "USD", order_count: 1, ordered: "90.00", invoiced: "30.00", remaining: "60.00" },
  ],
};

function user(role: UserRole, permissions: string[]): User {
  return { id: "user-1", company_id: "company-1", role, permissions, full_name: "Test User", email: "test@example.com", is_active: true, created_at: null };
}
function renderDashboard() {
  return render(<MemoryRouter><RoleDashboardPage /></MemoryRouter>);
}

describe("Live role dashboard", () => {
  beforeEach(() => {
    mocks.request.mockReset();
    mocks.request.mockResolvedValue(companyData);
  });

  it("shows real company metrics, preserves exact money values and exposes owner actions", async () => {
    mocks.user = user("OWNER", ["analytics:view", "users:manage", "company:settings", "audit:view"]);
    renderDashboard();
    expect(await screen.findByText("Company overview")).toBeInTheDocument();
    expect(screen.getByText("40")).toBeInTheDocument();
    expect(screen.getByText("123456789.012345")).toBeInTheDocument();
    const table = screen.getByRole("table");
    expect(within(table).getByText("EGP")).toBeInTheDocument();
    expect(within(table).getByText("USD")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Company settings" })).toHaveAttribute("href", "/settings?section=company");
    expect(mocks.request).toHaveBeenCalledWith("/dashboard/v2", expect.objectContaining({ requiresAuth: true }));
  });

  it.each(["EMPLOYEE", "MANAGER"] as const)("does not show unauthorized company statistics to %s", async role => {
    mocks.user = user(role, []);
    renderDashboard();
    expect(await screen.findByText("My work")).toBeInTheDocument();
    expect(screen.queryByText("Company overview")).not.toBeInTheDocument();
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Manage team" })).not.toBeInTheDocument();
  });

  it("shows manager analytics without administrative actions", async () => {
    mocks.user = user("MANAGER", ["analytics:view"]);
    renderDashboard();
    expect(await screen.findByText("Company overview")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Manager dashboard" })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Manage team" })).not.toBeInTheDocument();
  });

  it("shows exact invoice balances and calculates settlement per currency", async () => {
    mocks.user = user("OWNER", ["analytics:view"]);
    mocks.request.mockResolvedValue({
      ...companyData,
      financial_orders: [],
      financial_invoices: [
        { currency: "EGP", invoice_gross: "1200.000019", paid_gross: "600.00", credited_gross: "240.00", outstanding_gross: "360.000019" },
        { currency: "USD", invoice_gross: "0.00", paid_gross: "0.00", credited_gross: "0.00", outstanding_gross: "0.00" },
      ],
    });
    renderDashboard();
    expect(await screen.findByText("Approved invoice balances")).toBeInTheDocument();
    expect(screen.getByText("No balances available.")).toBeInTheDocument();
    const table = screen.getByRole("table");
    const egp = within(table).getByRole("row", { name: /^EGP/ });
    expect(within(egp).getByText("360.000019")).toBeInTheDocument();
    expect(within(egp).getByText("70%")).toBeInTheDocument();
    const usd = within(table).getByRole("row", { name: /^USD/ });
    expect(within(usd).getByText("0%")).toBeInTheDocument();
  });

  it("fails closed when the server omits analytics permission", async () => {
    mocks.user = user("ADMIN", ["analytics:view"]);
    mocks.request.mockResolvedValue({ ...companyData, permissions: [] });
    renderDashboard();
    expect(await screen.findByText("My work")).toBeInTheDocument();
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
  });

  it("offers retry on a failure without fabricating statistics", async () => {
    mocks.user = user("ADMIN", ["analytics:view"]);
    mocks.request.mockRejectedValueOnce(new Error("Offline"));
    renderDashboard();
    expect(await screen.findByRole("alert")).toHaveTextContent("Could not load dashboard statistics.");
    expect(screen.queryByText("Company overview")).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Retry" }));
    expect(await screen.findByText("Company overview")).toBeInTheDocument();
  });
});
