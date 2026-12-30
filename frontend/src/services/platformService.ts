import { useEffect, useState } from "react";
import api, { apiRequest, apiRequestBlob } from "./api";
import type {
  CompanyUserAction,
  CompanyUserActivity,
  PlatformAnalyticsResponse,
  PlatformAuditEntry,
  PlatformCompanyItem,
  PlatformCompanyMember,
  PlatformCompanyProfile,
  PlatformFinanceResponse,
  PlatformOverviewData,
  PlatformPermissionCatalogItem,
  PlatformProfileData,
  PlatformSettingsData,
  PlatformStaffMember,
} from "../types/platform";

const authOpts = { requiresAuth: true } as const;

let avatarRevision = 0;
const avatarListeners = new Set<() => void>();

export function notifyPlatformAvatarChanged(): void {
  avatarRevision += 1;
  avatarListeners.forEach((fn) => fn());
}

export function usePlatformAvatarUrl(
  userId: string | undefined,
  hasAvatar: boolean | undefined,
): string | null {
  const [revision, setRevision] = useState(avatarRevision);
  const [objectUrl, setObjectUrl] = useState<string | null>(null);

  useEffect(() => {
    const listener = () => setRevision(avatarRevision);
    avatarListeners.add(listener);
    return () => {
      avatarListeners.delete(listener);
    };
  }, []);

  useEffect(() => {
    if (!userId || !hasAvatar) {
      setObjectUrl(null);
      return;
    }
    const controller = new AbortController();
    let createdUrl: string | null = null;

    apiRequestBlob("/platform/profile/avatar", {
      requiresAuth: true,
      cache: "no-store",
      signal: controller.signal,
    })
      .then((blob) => {
        if (controller.signal.aborted) return;
        createdUrl = URL.createObjectURL(blob);
        setObjectUrl(createdUrl);
      })
      .catch(() => {
        if (!controller.signal.aborted) {
          setObjectUrl(null);
        }
      });

    return () => {
      controller.abort();
      if (createdUrl) {
        URL.revokeObjectURL(createdUrl);
      }
    };
  }, [userId, hasAvatar, revision]);

  return objectUrl;
}

export const platformService = {
  overview: (signal?: AbortSignal) =>
    api.get<PlatformOverviewData>("/platform/overview", {
      ...authOpts,
      signal,
    }),

  companies: (
    params: {
      search?: string;
      status?: "ALL" | "ACTIVE" | "SUSPENDED";
      sort?: "newest" | "oldest" | "name" | "users" | "documents";
      page?: number;
      page_size?: number;
    } = {},
    signal?: AbortSignal,
  ) =>
    api.get<{
      items: PlatformCompanyItem[];
      total: number;
      page: number;
      page_size: number;
      summary: { total: number; active: number; suspended: number };
    }>("/platform/companies", {
      ...authOpts,
      query: params,
      signal,
    }),

  companyProfile: (companyId: string, signal?: AbortSignal) =>
    api.get<PlatformCompanyProfile>(
      `/platform/companies/${encodeURIComponent(companyId)}`,
      {
        ...authOpts,
        signal,
      },
    ),

  companyMembers: (
    companyId: string,
    params: {
      search?: string;
      status?: "ALL" | "ACTIVE" | "INACTIVE";
      role?: string;
      page?: number;
      page_size?: number;
    } = {},
    signal?: AbortSignal,
  ) =>
    api.get<{
      company_id: string;
      company_name: string;
      items: PlatformCompanyMember[];
      total: number;
      page: number;
      page_size: number;
    }>(`/platform/companies/${encodeURIComponent(companyId)}/users`, {
      ...authOpts,
      query: params,
      signal,
    }),

  updateCompanyStatus: (
    companyId: string,
    body: {
      status: "ACTIVE" | "SUSPENDED";
      confirm: true;
      reason: string;
    },
  ) =>
    api.post<{
      company_id: string;
      name: string;
      previous_status: string;
      status: "ACTIVE" | "SUSPENDED";
      suspended_at: string | null;
      revoked_sessions: number;
    }>(
      `/platform/companies/${encodeURIComponent(companyId)}/status`,
      body,
      authOpts,
    ),

  globalUsers: (
    params: {
      search?: string;
      company_id?: string;
      company_name?: string;
      role?: string;
      status?: "ALL" | "ACTIVE" | "INACTIVE";
      page?: number;
      page_size?: number;
    } = {},
    signal?: AbortSignal,
  ) =>
    api.get<{
      read_only: boolean;
      items: PlatformCompanyMember[];
      total: number;
      page: number;
      page_size: number;
      summary: {
        total_users: number;
        active_users: number;
        inactive_users: number;
        companies_represented: number;
      };
    }>("/platform/users", {
      ...authOpts,
      query: params,
      signal,
    }),

  companyUser: (userId: string, companyId: string, signal?: AbortSignal) =>
    api.get<PlatformCompanyMember>(`/platform/users/${encodeURIComponent(userId)}`, {
      ...authOpts, query: { company_id: companyId }, signal,
    }),

  companyUserActivity: (userId: string, companyId: string, signal?: AbortSignal) =>
    api.get<{ items: CompanyUserActivity[] }>(`/platform/users/${encodeURIComponent(userId)}/activity`, {
      ...authOpts, query: { company_id: companyId }, signal,
    }),

  changeCompanyUser: (userId: string, action: CompanyUserAction) =>
    api.post<{ id: string; revoked_sessions: number }>(
      `/platform/users/${encodeURIComponent(userId)}/actions`, { action, confirm: true }, authOpts,
    ),

  finance: (
    params: {
      year?: number;
      company_id?: string;
      period?: "month" | "quarter" | "year";
      currency?: string;
    } = {},
    signal?: AbortSignal,
  ) =>
    api.get<PlatformFinanceResponse>("/platform/finance", {
      ...authOpts,
      query: params,
      signal,
    }),

  saveBillingRecord: (body: {
    company_id: string;
    billing_month: string;
    plan_name: string;
    currency: string;
    billed_amount: string;
    collected_amount: string;
    allocated_cost: string;
    notes?: string;
  }) => api.post("/platform/finance/records", body, authOpts),

  analytics: (
    params: { company_id?: string } = {},
    signal?: AbortSignal,
  ) =>
    api.get<PlatformAnalyticsResponse>("/platform/analytics", {
      ...authOpts,
      query: params,
      signal,
    }),

  auditLogs: (
    params: {
      category?: string;
      outcome?: string;
      search?: string;
      page?: number;
      page_size?: number;
    } = {},
    signal?: AbortSignal,
  ) =>
    api.get<{
      items: PlatformAuditEntry[];
      total: number;
      page: number;
      page_size: number;
      category_counts: Record<string, number>;
    }>("/platform/audit-logs", {
      ...authOpts,
      query: params,
      signal,
    }),

  verifyAuditChain: () =>
    api.get<{
      is_valid: boolean;
      broken_at_id: string | null;
      checked_rows: number;
    }>("/platform/audit-logs/verify", authOpts),

  profile: (signal?: AbortSignal) =>
    api.get<PlatformProfileData>("/platform/profile", {
      ...authOpts,
      signal,
    }),

  updateProfile: (body: {
    full_name?: string;
    theme_preference?: "LIGHT" | "DARK" | "SYSTEM";
  }) => api.patch<PlatformProfileData>("/platform/profile", body, authOpts),

  uploadAvatar: async (file: File): Promise<void> => {
    const form = new FormData();
    form.append("file", file);
    await apiRequest<void>("/platform/profile/avatar", {
      method: "POST",
      body: form,
      requiresAuth: true,
    });
    notifyPlatformAvatarChanged();
  },

  deleteAvatar: async (): Promise<void> => {
    await api.delete<void>("/platform/profile/avatar", authOpts);
    notifyPlatformAvatarChanged();
  },

  settings: (signal?: AbortSignal) =>
    api.get<PlatformSettingsData>("/platform/settings", {
      ...authOpts,
      signal,
    }),

  updateSettings: (body: PlatformSettingsData) =>
    api.patch<PlatformSettingsData>("/platform/settings", body, authOpts),

  permissionCatalog: (signal?: AbortSignal) =>
    api.get<{ items: PlatformPermissionCatalogItem[] }>(
      "/platform/permissions/catalog",
      {
        ...authOpts,
        signal,
      },
    ),

  staffList: (signal?: AbortSignal) =>
    api.get<{ items: PlatformStaffMember[]; total: number }>(
      "/platform/staff",
      {
        ...authOpts,
        signal,
      },
    ),

  createStaff: (body: {
    full_name: string;
    email: string;
    temporary_password: string;
    permissions: string[];
    require_password_change: boolean;
  }) => api.post<PlatformStaffMember>("/platform/staff", body, authOpts),

  updateStaff: (
    staffId: string,
    body: { full_name?: string; email?: string; permissions?: string[] },
  ) =>
    api.patch<PlatformStaffMember>(
      `/platform/staff/${encodeURIComponent(staffId)}`,
      body,
      authOpts,
    ),

  setStaffStatus: (staffId: string, is_active: boolean) =>
    api.post<{ id: string; is_active: boolean }>(
      `/platform/staff/${encodeURIComponent(staffId)}/status`,
      { is_active },
      authOpts,
    ),

  resetStaffPassword: (
    staffId: string,
    body: { temporary_password: string; reset_mfa: boolean },
  ) =>
    api.post<void>(
      `/platform/staff/${encodeURIComponent(staffId)}/reset-password`,
      body,
      authOpts,
    ),

  revokeStaffSessions: (staffId: string) =>
    api.post<void>(
      `/platform/staff/${encodeURIComponent(staffId)}/revoke-sessions`,
      {},
      authOpts,
    ),

  activeSessions: () =>
    api.get<{
      items: {
        id: string;
        user_agent: string | null;
        ip_address: string | null;
        created_at: string;
        last_used_at: string;
        idle_expires_at: string;
        absolute_expires_at: string;
        is_current: boolean;
      }[];
    }>("/auth/sessions", authOpts),

  revokeSession: (sessionId: string) =>
    api.delete<void>(
      `/auth/sessions/${encodeURIComponent(sessionId)}`,
      authOpts,
    ),

  revokeOtherSessions: () =>
    api.post<void>("/auth/sessions/revoke-others", {}, authOpts),

  changePassword: (body: {
    current_password: string;
    new_password: string;
    mfa_code: string;
  }) => api.post<void>("/account/change-password", body, authOpts),

  regenerateRecoveryCodes: (body: { password: string; code: string }) =>
    api.post<{ recovery_codes: string[] }>(
      "/auth/mfa/recovery-codes",
      body,
      authOpts,
    ),
};

export default platformService;
