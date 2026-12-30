import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import ProtectedRoute from "../../components/auth/ProtectedRoute";
import { LanguageProvider } from "../../context/LanguageContext";
import type { User } from "../../types/auth";
import type { PlatformAnalyticsResponse, PlatformCompanyItem, PlatformFinanceResponse, PlatformOverviewData, PlatformStaffMember } from "../../types/platform";
import PlatformWorkspace from "./PlatformWorkspace";

const state = vi.hoisted(() => ({
  user: null as User | null,
  overview: vi.fn(),
  profile: vi.fn(),
  auditLogs: vi.fn(),
  companies: vi.fn(),
  companyProfile: vi.fn(),
  companyMembers: vi.fn(),
  globalUsers: vi.fn(),
  companyUser: vi.fn(),
  companyUserActivity: vi.fn(),
  changeCompanyUser: vi.fn(),
  notifications: vi.fn(),
  updateCompanyStatus: vi.fn(),
  finance: vi.fn(),
  analytics: vi.fn(),
  saveBillingRecord: vi.fn(),
  settings: vi.fn(),
  updateSettings: vi.fn(),
  staffList: vi.fn(),
  permissionCatalog: vi.fn(),
  createStaff: vi.fn(),
  updateStaff: vi.fn(),
  resetStaffPassword: vi.fn(),
  setStaffStatus: vi.fn(),
  revokeStaffSessions: vi.fn(),
  verifyAuditChain: vi.fn(),
  activeSessions: vi.fn(),
  revokeSession: vi.fn(),
  revokeOtherSessions: vi.fn(),
  updateProfile: vi.fn(),
  uploadAvatar: vi.fn(),
  refreshCurrentUser: vi.fn(),
}));

vi.mock("../../context/AuthContext", () => ({
  useAuth: () => ({ user: state.user, isAuthenticated: Boolean(state.user), isInitializing: false, logout: vi.fn(), refreshCurrentUser: state.refreshCurrentUser }),
}));

vi.mock("../../services/platformService", () => ({
  platformService: state,
  usePlatformAvatarUrl: () => null,
}));

vi.mock("../../services/api", async (importOriginal) => ({
  ...await importOriginal<typeof import("../../services/api")>(),
  apiRequest: state.notifications,
}));

const oversight = {
  companies: { total: 3, active: 2, suspended: 1 },
  users: { total: 22, active: 18 },
  company_growth: [{ month: "2026-12", new_companies: 3, cumulative_companies: 3 }],
  documents: { total: 105, approved: 80, pending_review: 20, processing: 5, failed: 0 },
  ai_processing: { total_runs: 105, success_runs: 101, partial_runs: 3, failed_runs: 1, success_rate_pct: 99 },
  operational_status: {
    status: "ATTENTION",
    storage_mode: "POSTGRESQL",
    queue: { queued_jobs: 2, running_jobs: 5, succeeded_jobs: 101, dead_jobs: 1, failed_jobs: 1, oldest_queued_seconds: 501 },
    sessions: { active_tenant_sessions: 15, active_platform_sessions: 2 },
    security: { failed_logins_1h: 4, locked_tenant_accounts: 1, locked_platform_accounts: 0 },
  },
  recent_activity: [],
  top_companies: [{
    company_id: "qa-company", name: "Finance QA", status: "ACTIVE", owner_name: null, owner_email: null,
    total_users: 15, total_documents: 70, created_at: "2026-12-10T12:00:00Z",
  }],
} satisfies PlatformOverviewData;

const date = "2026-12-10T12:00:00Z";
const company = {
  ...oversight.top_companies[0], registration_pending: false, suspended_at: null,
  suspended_reason: null, active_users: 13, approved_documents: 57, pending_review_documents: 8,
  failed_documents: 2, processing_documents: 3, extraction_success_runs: 70,
  extraction_partial_runs: 1, extraction_failed_runs: 1, last_activity_at: date,
} satisfies PlatformCompanyItem;
const member = {
  user_id: "member", company_id: company.company_id, company_name: company.name, company_status: "ACTIVE",
  full_name: "Company Reviewer", email: "reviewer@example.test", role: "MANAGER",
  is_active: true, mfa_enabled: true, registration_pending: false, created_at: date, last_login_at: date,
};
const staffMember = {
  id: "staff-member", full_name: "Platform Reviewer", email: "reviewer@example.test",
  role: "PLATFORM_STAFF", permissions: [], is_active: true, mfa_enabled: false,
  must_change_password: true, last_login_at: null, has_avatar: false, created_at: date,
} satisfies PlatformStaffMember;

function workspace(path: string) {
  return render(
    <LanguageProvider>
      <MemoryRouter initialEntries={[path]}>
        <Routes>
          <Route element={<ProtectedRoute scope="platform" />}>
            <Route path="/platform/*" element={<PlatformWorkspace />} />
          </Route>
        </Routes>
      </MemoryRouter>
    </LanguageProvider>,
  );
}

describe("platform workspace", () => {
  beforeEach(() => {
    localStorage.clear();
    state.user = {
      id: "platform-user", company_id: null, full_name: "QA Owner", email: "owner@example.test",
      role: "SUPER_ADMIN", is_active: true, created_at: null, account_scope: "platform",
      permissions: [
        "platform:overview:view", "platform:companies:view", "platform:companies:manage_status",
        "platform:users:view", "platform:finance:view", "platform:finance:manage", "platform:audit:view", "platform:analytics:view",
        "platform:users:activity", "platform:users:manage",
        "platform:staff:manage", "platform:settings:manage", "profile:self",
      ],
    };
    state.overview.mockReset().mockResolvedValue(oversight);
    state.profile.mockReset().mockResolvedValue(state.user);
    state.auditLogs.mockReset().mockResolvedValue({ items: [], total: 0 });
    state.notifications.mockReset().mockResolvedValue({ items: [], unread: 0 });
  });

  it("renders operational values and recent notifications from the platform APIs", async () => {
    workspace("/platform");
    expect(await screen.findByRole("link", { name: "Finance QA" })).toHaveAttribute("href", "/platform/companies/qa-company");
    fireEvent.click(screen.getByRole("button", { name: /Notifications/ }));
    const popup = screen.getByRole("dialog", { name: "Notifications" });
    expect(await within(popup).findByText("No notifications.")).toBeVisible();
    fireEvent.keyDown(within(popup).getByRole("button", { name: "Close panel" }), { key: "Escape" });
    expect(screen.queryByRole("dialog", { name: "Notifications" })).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("link", { name: "System monitoring" }));
    expect(await screen.findByText("Oldest queued job (seconds)")).toBeVisible();
    expect(screen.getByText("501")).toBeVisible();
    fireEvent.click(screen.getByText("العربية"));
    await waitFor(() => expect(document.documentElement.dir).toBe("rtl"));
    expect(screen.getByRole("heading", { name: "مراقبة النظام" })).toBeVisible();
  });

  it("denies tenant accounts and staff without the requested permission", async () => {
    state.user = { ...state.user!, role: "PLATFORM_STAFF", permissions: ["profile:self"] };
    const staff = workspace("/platform/staff");
    expect(screen.getByRole("heading", { name: "Access Denied" })).toBeVisible();
    expect(screen.getByRole("link", { name: "Return to Platform Workspace" })).toHaveAttribute("href", "/platform/profile");
    expect(screen.queryByRole("link", { name: "Platform Staff" })).not.toBeInTheDocument();
    staff.unmount();

    state.profile.mockClear();
    state.user = { ...state.user!, role: "OWNER", account_scope: "tenant", company_id: "tenant" };
    workspace("/platform");
    expect(screen.getByRole("heading", { name: "Access Denied" })).toBeVisible();
    expect(state.profile).not.toHaveBeenCalled();
    expect(state.overview).not.toHaveBeenCalled();
  });

  it("omits restricted data from overview-only staff and recovers a failed request", async () => {
    state.user = { ...state.user!, role: "PLATFORM_STAFF", permissions: ["platform:overview:view", "profile:self"] };
    state.overview.mockRejectedValueOnce(new Error("Overview could not load"));
    workspace("/platform");
    expect(await screen.findByText("Overview could not load")).toBeVisible();
    fireEvent.click(screen.getByRole("button", { name: "Retry" }));
    expect(await screen.findByText("Company growth")).toBeVisible();
    expect(screen.queryByRole("link", { name: "Finance QA" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Notifications/ })).not.toBeInTheDocument();
  });

  it("loads user details and activity, and requires confirmation before deletion", async () => {
    state.globalUsers.mockReset().mockResolvedValue({ items: [member], total: 1, read_only: false });
    state.companyUser.mockReset().mockResolvedValue(member);
    state.companyUserActivity.mockReset().mockResolvedValue({ items: [
      { source: "LOGIN", action: "auth.session_created", outcome: "SUCCESS", occurred_at: date },
    ] });
    state.changeCompanyUser.mockReset().mockResolvedValue({ id: member.user_id, revoked_sessions: 1 });
    workspace("/platform/users");
    fireEvent.change(screen.getByLabelText("Filter by company"), { target: { value: company.name } });
    await waitFor(() => expect(state.globalUsers).toHaveBeenLastCalledWith(expect.objectContaining({ company_name: company.name }), expect.any(AbortSignal)));
    fireEvent.click(await screen.findByRole("button", { name: "View details" }));
    expect(await within(screen.getByRole("dialog")).findByText("Enrolled")).toBeVisible();
    fireEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Close dialog" }));
    fireEvent.click(screen.getByRole("button", { name: "View activity" }));
    expect(await within(screen.getByRole("dialog")).findByText("Successful sign-in")).toBeVisible();
    fireEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Close dialog" }));
    fireEvent.click(screen.getByRole("button", { name: "Manage account" }));
    fireEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Delete user" }));
    expect(state.changeCompanyUser).not.toHaveBeenCalled();
    fireEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Delete user" }));
    await waitFor(() => expect(state.changeCompanyUser).toHaveBeenCalledWith(member.user_id, "remove"));
  });

  it("filters the company directory and confirms suspension with an audit reason", async () => {
    state.companies.mockReset().mockResolvedValue({ items: [company], total: 21 });
    state.companyProfile.mockReset().mockResolvedValue({ company, owners: [], members_count: 1, billing_history: [], administrative_activity: [] });
    state.companyMembers.mockReset().mockResolvedValue({ items: [member], total: 1 });
    state.updateCompanyStatus.mockReset().mockResolvedValue({ status: "SUSPENDED" });
    workspace("/platform/companies");
    await screen.findByRole("link", { name: company.name });
    fireEvent.change(screen.getByLabelText("Search companies"), { target: { value: "finance" } });
    fireEvent.change(screen.getByLabelText("Sort by"), { target: { value: "name" } });
    await waitFor(() => expect(state.companies).toHaveBeenLastCalledWith(expect.objectContaining({ search: "finance", sort: "name" }), expect.any(AbortSignal)));

    fireEvent.click(await screen.findByRole("button", { name: "Next" }));
    await waitFor(() => expect(state.companies).toHaveBeenLastCalledWith(expect.objectContaining({ page: 2 }), expect.any(AbortSignal)));
    fireEvent.click(await screen.findByRole("link", { name: company.name }));
    expect(await screen.findByText(member.full_name)).toBeVisible();
    fireEvent.click(screen.getByRole("button", { name: "Suspend company" }));
    const dialog = screen.getByRole("dialog");
    const confirm = within(dialog).getByRole("button", { name: "Suspend company" });
    expect(confirm).toBeDisabled();
    fireEvent.change(within(dialog).getByLabelText("Reason"), { target: { value: "Support request confirmed" } });
    fireEvent.click(confirm);
    await waitFor(() => expect(state.updateCompanyStatus).toHaveBeenCalledWith(company.company_id, {
      status: "SUSPENDED", confirm: true, reason: "Support request confirmed",
    }));
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    fireEvent.change(await screen.findByLabelText("Role"), { target: { value: "MANAGER" } });
    await waitFor(() => expect(state.companyMembers).toHaveBeenLastCalledWith(company.company_id, expect.objectContaining({ role: "MANAGER" }), expect.any(AbortSignal)));
  });

  it("saves a billing record and renders backend totals for the selected period", async () => {
    const amounts = { billed: "120.00", collected: "90.00", outstanding: "30.00", allocated_cost: "12.00", operating_profit: "78.00" };
    const finance = {
      has_records: true, currency: "EGP", available_currencies: ["EGP", "USD"], available_years: [2026],
      companies: [{ company_id: company.company_id, name: company.name }],
      summary: { total_billed: "120.00", total_collected: "90.00", total_outstanding: "30.00", total_allocated_cost: "12.00", estimated_operating_profit: "78.00", records_count: 1, collection_rate_pct: 75, profit_margin_pct: 86.6 },
      period_breakdown: [{ ...amounts, period_key: "2026-12", label: "December" }],
      company_breakdown: [{ ...amounts, company_id: company.company_id, company_name: company.name, company_status: "ACTIVE", plan_name: "Business", currency: "EGP", months_billed: 1, last_billing_month: "2026-12", payment_status: "PARTIAL" }],
      yearly_comparison: [{ ...amounts, year: 2026, yoy_collected_growth_pct: 30 }], records: [],
    } satisfies PlatformFinanceResponse;
    state.finance.mockReset().mockResolvedValue(finance);
    state.saveBillingRecord.mockReset().mockResolvedValue({});
    workspace("/platform/finance");
    expect(await screen.findByRole("cell", { name: company.name })).toBeVisible();
    fireEvent.change(screen.getByLabelText("Period"), { target: { value: "quarter" } });
    await waitFor(() => expect(state.finance).toHaveBeenLastCalledWith(expect.objectContaining({ period: "quarter" }), expect.any(AbortSignal)));
    fireEvent.click(await screen.findByRole("button", { name: "Record billing" }));
    const dialog = within(screen.getByRole("dialog"));
    for (const [label, value] of Object.entries({
      Company: company.company_id, "Billing month": "2026-12", Plan: "Business",
      Billed: "120", Collected: "90", "Allocated cost": "12", Notes: "Monthly statement",
    })) fireEvent.change(dialog.getByLabelText(label), { target: { value } });
    fireEvent.click(dialog.getByRole("button", { name: "Save billing record" }));
    await waitFor(() => expect(state.saveBillingRecord).toHaveBeenCalledWith({
      company_id: company.company_id, billing_month: "2026-12", plan_name: "Business", currency: "EGP",
      billed_amount: "120", collected_amount: "90", allocated_cost: "12", notes: "Monthly statement",
    }));
  });

  it("creates granular staff accounts and corrects email before enrollment", async () => {
    state.staffList.mockReset().mockResolvedValue({ items: [staffMember] });
    state.permissionCatalog.mockReset().mockResolvedValue({ items: [
      { key: "platform:companies:view", label: "View company directory", description: "Read company information." },
    ] });
    state.createStaff.mockReset().mockResolvedValue(staffMember);
    state.updateStaff.mockReset().mockResolvedValue(staffMember);
    state.resetStaffPassword.mockReset().mockResolvedValue(undefined);
    state.setStaffStatus.mockReset().mockResolvedValue(undefined);
    state.revokeStaffSessions.mockReset().mockResolvedValue(undefined);
    const confirm = vi.spyOn(window, "confirm").mockReturnValue(true);
    workspace("/platform/staff");
    await screen.findByText(staffMember.full_name);
    fireEvent.click(screen.getByRole("button", { name: "Create Platform Staff" }));
    let dialog = within(screen.getByRole("dialog"));
    fireEvent.change(dialog.getByLabelText("Full Name"), { target: { value: "QA New Staff" } });
    fireEvent.change(dialog.getByLabelText("Email Address"), { target: { value: "new-staff@example.test" } });
    fireEvent.change(dialog.getByLabelText("Temporary password"), { target: { value: "Disposable-Temporary-42!" } });
    fireEvent.click(dialog.getByRole("checkbox", { name: /View company directory/ }));
    fireEvent.click(dialog.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(state.createStaff).toHaveBeenCalledWith(expect.objectContaining({
      email: "new-staff@example.test", permissions: ["platform:companies:view"], require_password_change: true,
    })));

    fireEvent.click(await screen.findByRole("button", { name: "Edit permissions" }));
    dialog = within(screen.getByRole("dialog"));
    fireEvent.change(dialog.getByLabelText("Change email before activation"), { target: { value: "corrected@example.test" } });
    fireEvent.click(dialog.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(state.updateStaff).toHaveBeenCalledWith(staffMember.id, expect.objectContaining({ email: "corrected@example.test" })));

    fireEvent.click(await screen.findByRole("button", { name: "Reset password" }));
    dialog = within(screen.getByRole("dialog"));
    fireEvent.change(dialog.getByLabelText("Temporary password"), { target: { value: "Disposable-Reset-42!" } });
    fireEvent.click(dialog.getByRole("checkbox", { name: "Require authenticator enrollment again" }));
    fireEvent.click(dialog.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(state.resetStaffPassword).toHaveBeenCalledWith(staffMember.id, { temporary_password: "Disposable-Reset-42!", reset_mfa: true }));

    fireEvent.click(await screen.findByRole("button", { name: "Revoke sessions" }));
    await waitFor(() => expect(state.revokeStaffSessions).toHaveBeenCalledWith(staffMember.id));
    await waitFor(() => expect(screen.getByRole("button", { name: "Deactivate" })).toBeEnabled());
    fireEvent.click(screen.getByRole("button", { name: "Deactivate" }));
    await waitFor(() => expect(state.setStaffStatus).toHaveBeenCalledWith(staffMember.id, false));
    confirm.mockRestore();
  });

  it("saves registration and inactivity settings and verifies the audit chain", async () => {
    state.settings.mockReset().mockResolvedValue({
      platform_name: "DocFlow AI", support_email: "help@example.test", default_trial_plan: "Business",
      allow_public_registration: true, audit_retention_days: 365, session_idle_minutes: 30,
    });
    state.updateSettings.mockReset().mockResolvedValue({});
    state.auditLogs.mockResolvedValue({ items: [{
      id: "entry", actor_email: "owner@example.test", action: "platform.settings.updated",
      target_label: "DocFlow AI", outcome: "SUCCESS", created_at: date,
    }], total: 1 });
    state.verifyAuditChain.mockReset().mockResolvedValue({ is_valid: true, checked_rows: 1 });
    workspace("/platform/settings");
    fireEvent.click(await screen.findByLabelText("Allow public company registration"));
    fireEvent.change(screen.getByLabelText("Platform idle timeout (minutes)"), { target: { value: "15" } });
    fireEvent.click(screen.getByRole("button", { name: "Save settings" }));
    expect(await screen.findByText("Settings saved")).toBeVisible();
    expect(state.updateSettings).toHaveBeenCalledWith(expect.objectContaining({
      allow_public_registration: false, session_idle_minutes: 15,
    }));

    fireEvent.click(screen.getByRole("link", { name: "Activity Log" }));
    expect(await screen.findByText("platform.settings.updated")).toBeVisible();
    fireEvent.change(screen.getByLabelText("Category"), { target: { value: "SETTINGS" } });
    await waitFor(() => expect(state.auditLogs).toHaveBeenLastCalledWith(expect.objectContaining({ category: "SETTINGS" }), expect.any(AbortSignal)));
    fireEvent.click(screen.getByRole("button", { name: "Verify integrity" }));
    expect(await screen.findByText(/Audit log verified/)).toBeVisible();
  });

  it("filters analytics by company and presents extracted usage metrics", async () => {
    const analytics = {
      companies: [{ company_id: company.company_id, name: company.name }],
      summary: {
        total_documents: 32, approved_documents: 23, pending_review_documents: 5, processing_documents: 2,
        failed_documents: 2, total_ai_runs: 31, ai_success_runs: 28, ai_partial_runs: 1,
        ai_failed_runs: 2, ai_success_rate_pct: 93.5,
      },
      monthly_series: [{
        month_key: "2026-12", uploaded_documents: 32, approved_documents: 23, rejected_documents: 1,
        failed_documents: 2, ai_success_runs: 28, ai_partial_runs: 1, ai_failed_runs: 2,
      }],
      company_usage: [{
        company_id: company.company_id, company_name: company.name, status: "ACTIVE",
        total_users: 3, total_documents: 32, approved_documents: 23, pending_review_documents: 5,
        failed_documents: 2, ai_success_runs: 28, ai_partial_runs: 1, ai_failed_runs: 2,
        ai_success_rate_pct: 93.5,
      }],
      ai_methods: [{ method: "OCR", field_count: 157, avg_confidence: 0.92 }],
      queue_health: oversight.operational_status.queue,
    } satisfies PlatformAnalyticsResponse;
    state.analytics.mockReset().mockResolvedValue(analytics);
    workspace("/platform/analytics");
    expect(await screen.findByRole("cell", { name: "OCR" })).toBeVisible();
    expect(screen.getByRole("cell", { name: "92%" })).toBeVisible();
    fireEvent.change(screen.getByLabelText("Company"), { target: { value: company.company_id } });
    await waitFor(() => expect(state.analytics).toHaveBeenLastCalledWith({ company_id: company.company_id }, expect.any(AbortSignal)));
    expect(await screen.findByRole("cell", { name: company.name })).toBeVisible();
  });

  it("updates the platform profile and handles individual session revocation", async () => {
    const current = { ...state.user, has_avatar: false };
    state.profile.mockResolvedValue(current);
    state.activeSessions.mockReset().mockResolvedValue({ items: [
      { id: "current", user_agent: "Desktop", last_used_at: date, is_current: true },
      { id: "other", user_agent: "Mobile", last_used_at: date, is_current: false },
    ] });
    state.uploadAvatar.mockReset().mockResolvedValue(undefined);
    state.updateProfile.mockReset().mockResolvedValue(current);
    state.revokeSession.mockReset().mockResolvedValue(undefined);
    state.revokeOtherSessions.mockReset().mockResolvedValue(undefined);
    workspace("/platform/profile");
    const file = new File(["photo"], "avatar.png", { type: "image/png" });
    fireEvent.change(await screen.findByLabelText("Upload profile picture"), { target: { files: [file] } });
    await waitFor(() => expect(state.uploadAvatar).toHaveBeenCalledWith(file));
    fireEvent.change(await screen.findByLabelText("Full Name"), { target: { value: "Updated Owner" } });
    fireEvent.click(screen.getByRole("button", { name: "Save profile" }));
    await waitFor(() => expect(state.updateProfile).toHaveBeenCalledWith({ full_name: "Updated Owner" }));
    fireEvent.click(await screen.findByRole("button", { name: "Revoke session" }));
    await waitFor(() => expect(state.revokeSession).toHaveBeenCalledWith("other"));
    await waitFor(() => expect(screen.getByRole("button", { name: "Sign out of other devices" })).toBeEnabled());
    fireEvent.click(screen.getByRole("button", { name: "Sign out of other devices" }));
    await waitFor(() => expect(state.revokeOtherSessions).toHaveBeenCalled());
  });
});
