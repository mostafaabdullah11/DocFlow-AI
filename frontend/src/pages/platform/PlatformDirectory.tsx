import { useCallback, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useAuth } from "../../context/AuthContext";
import { useUiText } from "../../context/LanguageContext";
import { hasPermission } from "../../types/auth";
import type { PlatformAuditEntry, PlatformCompanyItem, PlatformCompanyMember } from "../../types/platform";
import { platformService } from "../../services/platformService";
import { useWorkspaceResource } from "../../components/workspace/WorkspaceUI";
import { V22HorizontalBars, V22Modal } from "../../components/ui";
import PlatformUserDialog from "./PlatformUserDialog";
import type { CompanyUserView } from "./PlatformUserDialog";
import {
  PlatformDate, PlatformLabel, PlatformMetrics, PlatformPager, PlatformResource,
  PlatformSection, PlatformTable, usePlatformAction,
} from "./PlatformUI";

const PAGE_SIZE = 20;

export function AuditEntries({ rows }: { rows: PlatformAuditEntry[] }) {
  const t = useUiText();
  return <PlatformTable title={t("Activity Log")} rows={rows} rowKey={(row) => row.id} columns={[
    { title: t("Date"), render: (row) => <PlatformDate value={row.created_at} /> },
    { title: t("Actor"), render: (row) => <bdi>{row.actor_email ?? "—"}</bdi> },
    { title: t("Action"), render: (row) => <span className="break-all">{row.action}</span> },
    { title: t("Entity"), render: (row) => <bdi>{row.target_label ?? row.target_type}</bdi> },
    { title: t("Outcome"), render: (row) => <PlatformLabel value={row.outcome} /> },
  ]} />;
}

export function PlatformOverview() {
  const t = useUiText();
  const { user } = useAuth();
  const resource = useWorkspaceResource(platformService.overview);
  const data = resource.data;
  return <PlatformResource {...resource}>{data && <>
    <PlatformMetrics items={[
      { label: t("Companies"), value: data.companies.total, icon: "building" },
      { label: t("Active users"), value: data.users.active, icon: "team" },
      { label: t("Documents"), value: data.documents.total, icon: "file" },
      { label: t("Successful extraction runs"), value: data.ai_processing.success_runs, icon: "analytics" },
    ]} />
    <div className="grid gap-4 lg:grid-cols-2">
      <PlatformSection title={t("Company growth")}>
        <V22HorizontalBars rows={data.company_growth.map((row) => ({ label: row.month, value: row.new_companies }))} />
      </PlatformSection>
      <PlatformSection title={t("Operational status")} action={<PlatformLabel value={data.operational_status.status} />}>
        <dl className="grid grid-cols-2 gap-4">
          {[
            [t("Queued jobs"), data.operational_status.queue.queued_jobs],
            [t("Running jobs"), data.operational_status.queue.running_jobs],
            [t("Failed jobs"), data.operational_status.queue.failed_jobs],
            [t("Active platform sessions"), data.operational_status.sessions.active_platform_sessions],
          ].map(([label, value]) => <div key={label}><dt className="text-sm text-[var(--df-muted)]">{label}</dt><dd className="text-xl font-semibold">{value}</dd></div>)}
        </dl>
      </PlatformSection>
    </div>
    {hasPermission(user, "platform:companies:view") && <PlatformSection title={t("Companies by usage")}>
      <PlatformTable title={t("Companies by usage")} rows={data.top_companies} rowKey={(row) => row.company_id} columns={[
        { title: t("Company"), render: (row) => <Link className="font-semibold text-[var(--df-blue-text)]" to={"/platform/companies/" + row.company_id}><bdi>{row.name}</bdi></Link> },
        { title: t("Status"), render: (row) => <PlatformLabel value={row.status} /> },
        { title: t("Users"), render: (row) => row.total_users },
        { title: t("Documents"), render: (row) => row.total_documents },
      ]} />
    </PlatformSection>}
    {hasPermission(user, "platform:audit:view") && <PlatformSection title={t("Recent activity")}><AuditEntries rows={data.recent_activity} /></PlatformSection>}
  </>}</PlatformResource>;
}

export function PlatformMonitoring() {
  const t = useUiText();
  const resource = useWorkspaceResource(platformService.overview);
  const health = resource.data?.operational_status;
  return <PlatformResource {...resource}>{health && <>
    <PlatformSection title={t("Operational status")} action={<PlatformLabel value={health.status} />}>
      <PlatformMetrics items={[
        { label: t("Queued jobs"), value: health.queue.queued_jobs, icon: "layers" },
        { label: t("Running jobs"), value: health.queue.running_jobs, icon: "refresh" },
        { label: t("Completed jobs"), value: health.queue.succeeded_jobs, icon: "check" },
        { label: t("Failed jobs"), value: health.queue.failed_jobs, icon: "alert" },
      ]} />
      <dl className="grid grid-cols-2 gap-4 text-sm">
        <div><dt className="text-[var(--df-muted)]">{t("Jobs awaiting intervention")}</dt><dd className="text-lg font-semibold">{health.queue.dead_jobs}</dd></div>
        <div><dt className="text-[var(--df-muted)]">{t("Oldest queued job (seconds)")}</dt><dd className="text-lg font-semibold">{health.queue.oldest_queued_seconds}</dd></div>
      </dl>
    </PlatformSection>
    <PlatformSection title={t("Account security")}>
      <dl className="grid grid-cols-2 gap-4 text-sm">
        {[
          ["Active platform sessions", health.sessions.active_platform_sessions],
          ["Active company sessions", health.sessions.active_tenant_sessions],
          ["Failed sign-ins in the last hour", health.security.failed_logins_1h],
          ["Locked platform accounts", health.security.locked_platform_accounts],
          ["Locked company accounts", health.security.locked_tenant_accounts],
        ].map(([label, value]) => <div key={label}><dt className="text-[var(--df-muted)]">{t(String(label))}</dt><dd className="text-lg font-semibold">{value}</dd></div>)}
      </dl>
    </PlatformSection>
  </>}</PlatformResource>;
}

export function PlatformCompanies() {
  const t = useUiText();
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState<"ALL" | "ACTIVE" | "SUSPENDED">("ALL");
  const [sort, setSort] = useState<"newest" | "oldest" | "name" | "users" | "documents">("newest");
  const [page, setPage] = useState(1);
  const load = useCallback((signal: AbortSignal) => platformService.companies({ search, status, sort, page, page_size: PAGE_SIZE }, signal), [search, status, sort, page]);
  const resource = useWorkspaceResource(load);
  const data = resource.data;
  return <>
    <PlatformSection title={t("Company directory")}>
      <div className="local-filters">
        <label className="local-field">{t("Search companies")}<input type="search" value={search} onChange={(event) => { setSearch(event.target.value); setPage(1); }} /></label>
        <label className="local-field">{t("Status")}<select value={status} onChange={(event) => { setStatus(event.target.value as typeof status); setPage(1); }}>
          {(["ALL", "ACTIVE", "SUSPENDED"] as const).map((value) => <option key={value} value={value}>{t(value)}</option>)}
        </select></label>
        <label className="local-field">{t("Sort by")}<select value={sort} onChange={(event) => { setSort(event.target.value as typeof sort); setPage(1); }}>
          {[["newest", "Newest first"], ["oldest", "Oldest first"], ["name", "Company name"], ["users", "Users"], ["documents", "Documents"]].map(([value, label]) => <option key={value} value={value}>{t(label)}</option>)}
        </select></label>
      </div>
      <PlatformResource {...resource}>{data && <>
        <PlatformTable title={t("Company directory")} rows={data.items} rowKey={(row) => row.company_id} columns={[
          { title: t("Company"), render: (row) => <Link className="font-semibold text-[var(--df-blue-text)]" to={"/platform/companies/" + row.company_id}><bdi>{row.name}</bdi></Link> },
          { title: t("Status"), render: (row) => <PlatformLabel value={row.registration_pending ? "Pending registration" : row.status} /> },
          { title: t("Owner"), render: (row) => <bdi>{row.owner_name ?? "—"}</bdi> },
          { title: t("Users"), render: (row) => row.total_users },
          { title: t("Documents"), render: (row) => row.total_documents },
          { title: t("Last activity"), render: (row) => <PlatformDate value={row.last_activity_at} /> },
        ]} />
        <PlatformPager page={page} size={PAGE_SIZE} total={data.total} change={setPage} />
      </>}</PlatformResource>
    </PlatformSection>
  </>;
}

function CompanyStatusAction({ company, refresh }: { company: PlatformCompanyItem; refresh: () => void }) {
  const t = useUiText();
  const [open, setOpen] = useState(false);
  const [reason, setReason] = useState("");
  const action = usePlatformAction();
  const suspend = company.status === "ACTIVE";
  const label = suspend ? t("Suspend company") : t("Reactivate company");
  return <>
    <button type="button" className={suspend ? "df-btn df-btn--danger" : "df-btn df-btn--primary"} onClick={() => { action.clear(); setReason(""); setOpen(true); }}>{label}</button>
    <V22Modal open={open} title={label} busy={action.pending} onClose={() => setOpen(false)}>
      <form className="local-form space-y-4" onSubmit={(event) => {
        event.preventDefault();
        if (reason.trim().length < 5) return;
        void action.run(() => platformService.updateCompanyStatus(company.company_id, {
          status: suspend ? "SUSPENDED" : "ACTIVE", confirm: true, reason: reason.trim(),
        }), () => { setOpen(false); refresh(); });
      }}>
        <p className="text-sm text-[var(--df-muted)]">{suspend ? t("Suspension ends active company sessions and blocks new sign-ins.") : t("Reactivation restores access for eligible company users.")}</p>
        <label className="local-field">{t("Reason")}<textarea required minLength={5} maxLength={500} value={reason} onChange={(event) => setReason(event.target.value)} /></label>
        {action.error && <p role="alert" className="local-message local-message--error">{action.error}</p>}
        <button className="df-btn df-btn--primary" disabled={action.pending || reason.trim().length < 5}>{label}</button>
      </form>
    </V22Modal>
  </>;
}

export function PlatformCompany() {
  const { companyId = "" } = useParams();
  const { user } = useAuth();
  const t = useUiText();
  const load = useCallback((signal: AbortSignal) => platformService.companyProfile(companyId, signal), [companyId]);
  const resource = useWorkspaceResource(load);
  const data = resource.data;
  return <>
    <Link className="df-btn self-start" to="/platform/companies">{t("Back to companies")}</Link>
    <PlatformResource {...resource}>{data && <>
      <PlatformSection title={data.company.name} action={hasPermission(user, "platform:companies:manage_status") && !data.company.registration_pending ? <CompanyStatusAction company={data.company} refresh={resource.refresh} /> : undefined}>
        <PlatformLabel value={data.company.registration_pending ? "Pending registration" : data.company.status} />
        {data.company.suspended_reason && <p className="text-sm" dir="auto">{data.company.suspended_reason}</p>}
        <PlatformMetrics items={[
          { label: t("Users"), value: data.members_count, icon: "team" },
          { label: t("Documents"), value: data.company.total_documents, icon: "file" },
          { label: t("Approved documents"), value: data.company.approved_documents, icon: "approval-queue" },
        ]} />
      </PlatformSection>
      <PlatformMembers companyId={companyId} />
      {hasPermission(user, "platform:finance:view") && <PlatformSection title={t("Billing history")}>
        <PlatformTable title={t("Billing history")} rows={data.billing_history} rowKey={(row) => row.id} columns={[
          { title: t("Month"), render: (row) => <bdi>{row.billing_month}</bdi> },
          { title: t("Plan"), render: (row) => <bdi>{row.plan_name}</bdi> },
          { title: t("Billed"), render: (row) => <bdi>{row.billed_amount} {row.currency}</bdi> },
          { title: t("Collected"), render: (row) => <bdi>{row.collected_amount} {row.currency}</bdi> },
          { title: t("Status"), render: (row) => <PlatformLabel value={row.payment_status} /> },
        ]} />
      </PlatformSection>}
      {hasPermission(user, "platform:audit:view") && <PlatformSection title={t("Recent activity")}><AuditEntries rows={data.administrative_activity} /></PlatformSection>}
    </>}</PlatformResource>
  </>;
}

export function PlatformMembers({ companyId }: { companyId?: string }) {
  const t = useUiText();
  const { user } = useAuth();
  const [search, setSearch] = useState("");
  const [company, setCompany] = useState("");
  const [status, setStatus] = useState<"ALL" | "ACTIVE" | "INACTIVE">("ALL");
  const [role, setRole] = useState("");
  const [page, setPage] = useState(1);
  const [dialog, setDialog] = useState<{ row: PlatformCompanyMember; view: CompanyUserView } | null>(null);
  const [notice, setNotice] = useState(false);
  const load = useCallback((signal: AbortSignal): Promise<{ items: PlatformCompanyMember[]; total: number; read_only?: boolean }> => {
    const filters = { search, status, role: role || undefined, page, page_size: PAGE_SIZE };
    return companyId ? platformService.companyMembers(companyId, filters, signal) : platformService.globalUsers({
      ...filters, company_name: company.trim() || undefined,
    }, signal);
  }, [companyId, search, company, status, role, page]);
  const resource = useWorkspaceResource(load);
  const title = t(companyId ? "Company members" : "User directory");
  const canView = hasPermission(user, "platform:users:view");
  const canViewActivity = hasPermission(user, "platform:users:activity");
  const canManage = !companyId && hasPermission(user, "platform:users:manage") && resource.data?.read_only === false;
  const columns: { title: string; render: (row: PlatformCompanyMember) => React.ReactNode }[] = [
    { title: t("Full Name"), render: (row) => <bdi>{row.full_name}</bdi> },
    { title: t("Email Address"), render: (row) => <bdi className="break-all">{row.email}</bdi> },
    ...(!companyId ? [{ title: t("Company"), render: (row: PlatformCompanyMember) => <bdi>{row.company_name}</bdi> }] : []),
    { title: t("Role"), render: (row) => t(row.role) },
    { title: t("Status"), render: (row) => <PlatformLabel value={row.registration_pending ? "Pending registration" : row.is_active ? "ACTIVE" : "INACTIVE"} /> },
    { title: t("Last sign-in"), render: (row) => <PlatformDate value={row.last_login_at} withTime /> },
  ];
  if (canView) {
    columns.push({
      title: t("Actions"), render: (row) => <div className="flex min-w-32 flex-wrap gap-2">
        <button type="button" className="df-btn !min-h-8 !px-2 !text-xs" onClick={() => setDialog({ row, view: "details" })}>{t("View details")}</button>
        {canViewActivity && <button type="button" className="df-btn !min-h-8 !px-2 !text-xs" onClick={() => setDialog({ row, view: "activity" })}>{t("View activity")}</button>}
        {canManage && <button type="button" className="df-btn !min-h-8 !px-2 !text-xs" onClick={() => setDialog({ row, view: "manage" })}>{t("Manage account")}</button>}
      </div>,
    });
  }
  return <PlatformSection title={title}>
    <div className="local-filters">
      <label className="local-field">{t("Search users")}<input type="search" value={search} onChange={(event) => { setSearch(event.target.value); setPage(1); }} /></label>
      {!companyId && <label className="local-field">{t("Filter by company")}<input type="search" value={company}
        onChange={(event) => { setCompany(event.target.value); setPage(1); }} /></label>}
      <label className="local-field">{t("Role")}<select value={role} onChange={(event) => { setRole(event.target.value); setPage(1); }}>
        <option value="">{t("All roles")}</option>
        {["OWNER", "ADMIN", "MANAGER", "EMPLOYEE"].map((value) => <option key={value} value={value}>{t(value)}</option>)}
      </select></label>
      <label className="local-field">{t("Status")}<select value={status} onChange={(event) => { setStatus(event.target.value as typeof status); setPage(1); }}>
        {(["ALL", "ACTIVE", "INACTIVE"] as const).map((value) => <option key={value} value={value}>{t(value)}</option>)}
      </select></label>
    </div>
    {notice && <p role="status" className="local-message local-message--success">{t("Company account updated.")}</p>}
    <PlatformResource {...resource}>{resource.data && <>
      <PlatformTable title={title} rows={resource.data.items} rowKey={(row) => row.user_id} columns={columns} />
      <PlatformPager page={page} size={PAGE_SIZE} total={resource.data.total} change={setPage} />
    </>}</PlatformResource>
    {dialog && <PlatformUserDialog key={dialog.row.user_id + dialog.view} row={dialog.row} view={dialog.view}
      onClose={() => setDialog(null)} onChanged={() => { setDialog(null); setNotice(true); resource.refresh(); }} />}
  </PlatformSection>;
}

