export type PlatformRole = "SUPER_ADMIN" | "PLATFORM_STAFF";

export type PlatformPermission =
  | "platform:overview:view"
  | "platform:companies:view"
  | "platform:companies:manage_status"
  | "platform:users:view"
  | "platform:users:activity"
  | "platform:users:manage"
  | "platform:finance:view"
  | "platform:finance:manage"
  | "platform:analytics:view"
  | "platform:audit:view"
  | "platform:staff:manage"
  | "platform:settings:manage"
  | "profile:self";

export interface PlatformOverviewData {
  companies: {
    total: number;
    active: number;
    suspended: number;
  };
  users: {
    total: number;
    active: number;
  };
  company_growth: {
    month: string;
    new_companies: number;
    cumulative_companies: number;
  }[];
  documents: {
    total: number;
    approved: number;
    pending_review: number;
    processing: number;
    failed: number;
  };
  ai_processing: {
    total_runs: number;
    success_runs: number;
    partial_runs: number;
    failed_runs: number;
    success_rate_pct: number;
  };
  operational_status: {
    status: "HEALTHY" | "ATTENTION";
    storage_mode: string;
    queue: {
      queued_jobs: number;
      running_jobs: number;
      succeeded_jobs: number;
      failed_jobs: number;
      dead_jobs: number;
      oldest_queued_seconds: number;
    };
    sessions: {
      active_tenant_sessions: number;
      active_platform_sessions: number;
    };
    security: {
      failed_logins_1h: number;
      locked_tenant_accounts: number;
      locked_platform_accounts: number;
    };
  };
  recent_activity: PlatformAuditEntry[];
  top_companies: {
    company_id: string;
    name: string;
    status: "ACTIVE" | "SUSPENDED";
    owner_name: string | null;
    owner_email: string | null;
    total_users: number;
    total_documents: number;
    created_at: string;
  }[];
}

export interface PlatformCompanyItem {
  company_id: string;
  name: string;
  status: "ACTIVE" | "SUSPENDED";
  registration_pending: boolean;
  suspended_at: string | null;
  suspended_reason: string | null;
  created_at: string;
  owner_name: string | null;
  owner_email: string | null;
  total_users: number;
  active_users: number;
  total_documents: number;
  approved_documents: number;
  pending_review_documents: number;
  failed_documents: number;
  processing_documents: number;
  extraction_success_runs: number;
  extraction_partial_runs: number;
  extraction_failed_runs: number;
  last_activity_at: string | null;
  plan_name?: string | null;
  billing_currency?: string | null;
  total_billed?: string;
  total_collected?: string;
  total_outstanding?: string;
}

export interface PlatformCompanyMember {
  user_id: string;
  company_id: string;
  company_name: string;
  company_status: "ACTIVE" | "SUSPENDED";
  full_name: string;
  email: string;
  role: "OWNER" | "ADMIN" | "MANAGER" | "EMPLOYEE";
  is_active: boolean;
  mfa_enabled: boolean;
  registration_pending: boolean;
  created_at: string;
  last_login_at: string | null;
}

export type CompanyUserAction = "activate" | "deactivate" | "revoke-sessions" | "remove";

export interface CompanyUserActivity {
  source: "LOGIN" | "ACCOUNT" | "PLATFORM";
  action: string;
  outcome: string;
  occurred_at: string;
}

export interface PlatformBillingRecord {
  id: string;
  company_id?: string;
  company_name?: string;
  billing_month: string;
  plan_name: string;
  currency: string;
  billed_amount: string;
  collected_amount: string;
  outstanding_amount: string;
  allocated_cost: string;
  operating_profit: string;
  payment_status: "PAID" | "PARTIAL" | "OUTSTANDING" | "WAIVED";
  notes: string | null;
  updated_at: string;
}

export interface PlatformCompanyProfile {
  company: PlatformCompanyItem;
  owners: PlatformCompanyMember[];
  members_count: number;
  billing_history: PlatformBillingRecord[];
  administrative_activity: PlatformAuditEntry[];
}

export interface PlatformFinanceResponse {
  has_records: boolean;
  currency: string;
  available_currencies: string[];
  available_years: number[];
  companies: { company_id: string; name: string }[];
  summary: {
    total_billed: string;
    total_collected: string;
    total_outstanding: string;
    total_allocated_cost: string;
    estimated_operating_profit: string;
    collection_rate_pct: number;
    profit_margin_pct: number;
    records_count: number;
  };
  period_breakdown: {
    period_key: string;
    label: string;
    billed: string;
    collected: string;
    outstanding: string;
    allocated_cost: string;
    operating_profit: string;
  }[];
  company_breakdown: {
    company_id: string;
    company_name: string;
    company_status: string;
    plan_name: string;
    currency: string;
    billed: string;
    collected: string;
    outstanding: string;
    allocated_cost: string;
    operating_profit: string;
    months_billed: number;
    last_billing_month: string;
    payment_status: string;
  }[];
  yearly_comparison: {
    year: number;
    billed: string;
    collected: string;
    outstanding: string;
    allocated_cost: string;
    operating_profit: string;
    yoy_collected_growth_pct: number | null;
  }[];
  records: PlatformBillingRecord[];
}

export interface PlatformAnalyticsResponse {
  companies: { company_id: string; name: string }[];
  summary: {
    total_documents: number;
    approved_documents: number;
    pending_review_documents: number;
    processing_documents: number;
    failed_documents: number;
    total_ai_runs: number;
    ai_success_runs: number;
    ai_partial_runs: number;
    ai_failed_runs: number;
    ai_success_rate_pct: number;
  };
  monthly_series: {
    month_key: string;
    uploaded_documents: number;
    approved_documents: number;
    rejected_documents: number;
    failed_documents: number;
    ai_success_runs: number;
    ai_partial_runs: number;
    ai_failed_runs: number;
  }[];
  company_usage: {
    company_id: string;
    company_name: string;
    status: string;
    total_users: number;
    total_documents: number;
    approved_documents: number;
    pending_review_documents: number;
    failed_documents: number;
    ai_success_runs: number;
    ai_partial_runs: number;
    ai_failed_runs: number;
    ai_success_rate_pct: number;
  }[];
  ai_methods: {
    method: string;
    field_count: number;
    avg_confidence: number;
  }[];
  queue_health: {
    queued_jobs: number;
    running_jobs: number;
    succeeded_jobs: number;
    failed_jobs: number;
    dead_jobs: number;
    oldest_queued_seconds: number;
  };
}

export interface PlatformAuditEntry {
  id: string;
  seq?: number;
  actor_user_id?: string | null;
  actor_email: string | null;
  actor_role: string | null;
  action: string;
  category:
    | "SECURITY"
    | "COMPANIES"
    | "MONITORING"
    | "BILLING"
    | "SETTINGS"
    | "TEAM"
    | "OTHER";
  target_type: string;
  target_id: string | null;
  target_label: string | null;
  outcome: "SUCCESS" | "DENIED" | "FAILED";
  ip_address?: string | null;
  details?: Record<string, unknown>;
  created_at: string;
  row_hash?: string;
}

export interface PlatformStaffMember {
  id: string;
  full_name: string;
  email: string;
  role: PlatformRole;
  permissions: string[];
  is_active: boolean;
  mfa_enabled: boolean;
  must_change_password: boolean;
  has_avatar: boolean;
  last_login_at: string | null;
  created_at: string;
}

export interface PlatformPermissionCatalogItem {
  key: string;
  label: string;
  description: string;
}

export interface PlatformSettingsData {
  platform_name: string;
  support_email: string;
  allow_public_registration: boolean;
  default_trial_plan: string;
  audit_retention_days: number;
  session_idle_minutes: number;
  updated_at?: string;
}

export interface PlatformProfileData {
  id: string;
  full_name: string;
  email: string;
  role: PlatformRole;
  account_scope: "platform";
  permissions: string[];
  theme_preference: "LIGHT" | "DARK" | "SYSTEM";
  has_avatar: boolean;
  mfa_enabled: boolean;
  mfa_mandatory: boolean;
}
