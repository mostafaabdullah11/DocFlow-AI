import { useCallback, useState } from "react";
import { useAuth } from "../../context/AuthContext";
import { useUiText } from "../../context/LanguageContext";
import { hasPermission } from "../../types/auth";
import { platformService } from "../../services/platformService";
import { useWorkspaceResource } from "../../components/workspace/WorkspaceUI";
import { V22HorizontalBars, V22Modal } from "../../components/ui";
import { AuditEntries } from "./PlatformDirectory";
import { PlatformLabel, PlatformMetrics, PlatformPager, PlatformResource, PlatformSection, PlatformTable, usePlatformAction } from "./PlatformUI";
import type { PlatformFinanceResponse } from "../../types/platform";

function CompanyOptions({ companies }: { companies: { company_id: string; name: string }[] }) {
  const t = useUiText();
  return <>
    <option value="">{t("All companies")}</option>
    {companies.map((company) => <option key={company.company_id} value={company.company_id}>{company.name}</option>)}
  </>;
}

function BillingForm({ data, done }: { data: PlatformFinanceResponse; done: () => void }) {
  const t = useUiText();
  const [open, setOpen] = useState(false);
  const action = usePlatformAction();
  return <>
    <button type="button" className="df-btn df-btn--primary" onClick={() => { action.clear(); setOpen(true); }}>{t("Record billing")}</button>
    <V22Modal open={open} title={t("Record billing")} busy={action.pending} onClose={() => setOpen(false)}>
      <form className="local-form space-y-4" onSubmit={(event) => {
        event.preventDefault();
        const values = new FormData(event.currentTarget);
        const read = (key: string) => String(values.get(key) ?? "").trim();
        void action.run(() => platformService.saveBillingRecord({
          company_id: read("company"), billing_month: read("month"), plan_name: read("plan"),
          currency: read("currency").toUpperCase(), billed_amount: read("billed"),
          collected_amount: read("collected"), allocated_cost: read("cost"), notes: read("notes") || undefined,
        }), () => { setOpen(false); done(); });
      }}>
        <label className="local-field">{t("Company")}<select name="company" required defaultValue="">
          <option value="" disabled>{t("Select company")}</option>
          {data.companies.map((c) => <option value={c.company_id} key={c.company_id}>{c.name}</option>)}
        </select></label>
        <div className="grid gap-3 sm:grid-cols-2">
          <label className="local-field">{t("Billing month")}<input name="month" type="month" required /></label>
          <label className="local-field">{t("Plan")}<input name="plan" maxLength={80} required /></label>
          <label className="local-field">{t("Currency")}<input name="currency" defaultValue={data.currency} pattern="[A-Za-z]{3}" maxLength={3} required /></label>
          {[["billed", "Billed"], ["collected", "Collected"], ["cost", "Allocated cost"]].map(([key, label]) =>
            <label key={key} className="local-field">{t(label)}<input name={key} type="number" min="0" step="0.01" required /></label>
          )}
        </div>
        <label className="local-field">{t("Notes")}<textarea name="notes" maxLength={500} /></label>
        <p className="text-sm text-[var(--df-muted)]">{t("Saving replaces the record for the same company, billing month and currency.")}</p>
        {action.error && <p role="alert" className="local-message local-message--error">{action.error}</p>}
        <button className="df-btn df-btn--primary" disabled={action.pending}>{t("Save billing record")}</button>
      </form>
    </V22Modal>
  </>;
}

export function PlatformFinance() {
  const t = useUiText();
  const { user } = useAuth();
  const [year, setYear] = useState("");
  const [currency, setCurrency] = useState("");
  const [company, setCompany] = useState("");
  const [period, setPeriod] = useState<"month" | "quarter" | "year">("month");
  const load = useCallback((signal: AbortSignal) => platformService.finance({
    year: year ? Number(year) : undefined, currency: currency || undefined, company_id: company || undefined, period,
  }, signal), [year, currency, company, period]);
  const resource = useWorkspaceResource(load);
  const data = resource.data;
  const amount = (value: string) => <bdi className="whitespace-nowrap">{value} {data?.currency}</bdi>;
  return <PlatformResource {...resource}>{data && <>
    <PlatformSection title={t("Billing filters")} action={hasPermission(user, "platform:finance:manage") && <BillingForm data={data} done={resource.refresh} />}>
      <div className="local-filters">
        <label className="local-field">{t("Company")}<select value={company} onChange={(event) => setCompany(event.target.value)}><CompanyOptions companies={data.companies} /></select></label>
        <label className="local-field">{t("Year")}<select value={year} onChange={(event) => setYear(event.target.value)}><option value="">{t("Latest year")}</option>
          {data.available_years.map((y) => <option key={y} value={y}>{y}</option>)}
        </select></label>
        <label className="local-field">{t("Currency")}<select value={currency || data.currency} onChange={(event) => setCurrency(event.target.value)}>
          {[...new Set([data.currency, ...data.available_currencies])].map((value) => <option key={value}>{value}</option>)}
        </select></label>
        <label className="local-field">{t("Period")}<select value={period} onChange={(event) => setPeriod(event.target.value as typeof period)}>
          {([["month", "Month"], ["quarter", "Quarter"], ["year", "Year"]] as const).map(([value, label]) => <option key={value} value={value}>{t(label)}</option>)}
        </select></label>
      </div>
    </PlatformSection>
    {!data.has_records ? <PlatformSection title={t("Billing")}><p className="local-empty">{t("No billing records for these filters.")}</p></PlatformSection> : <>
      <PlatformMetrics items={[
        { label: t("Billed"), value: data.summary.total_billed + " " + data.currency, icon: "file" },
        { label: t("Collected"), value: data.summary.total_collected + " " + data.currency, icon: "approval-queue" },
        { label: t("Outstanding"), value: data.summary.total_outstanding + " " + data.currency, icon: "clock" },
        { label: t("Operating profit"), value: data.summary.estimated_operating_profit + " " + data.currency, icon: "analytics" },
      ]} />
      <PlatformSection title={t("Collected by period")}>
        <V22HorizontalBars rows={data.period_breakdown.map((row) => ({ label: row.label, value: Number(row.collected) }))} formatValue={(value) => value.toLocaleString(undefined, { maximumFractionDigits: 2 }) + " " + data.currency} />
        <PlatformTable title={t("Collected by period")} rows={data.period_breakdown} rowKey={(row) => row.period_key} columns={[
          { title: t("Period"), render: (row) => <bdi>{row.label}</bdi> },
          { title: t("Billed"), render: (row) => amount(row.billed) },
          { title: t("Collected"), render: (row) => amount(row.collected) },
          { title: t("Outstanding"), render: (row) => amount(row.outstanding) },
          { title: t("Allocated cost"), render: (row) => amount(row.allocated_cost) },
        ]} />
      </PlatformSection>
      <PlatformSection title={t("Yearly comparison")}>
        <PlatformTable title={t("Yearly comparison")} rows={data.yearly_comparison} rowKey={(row) => String(row.year)} columns={[
          { title: t("Year"), render: (row) => row.year },
          { title: t("Billed"), render: (row) => amount(row.billed) },
          { title: t("Collected"), render: (row) => amount(row.collected) },
          { title: t("Operating profit"), render: (row) => amount(row.operating_profit) },
          { title: t("Year-over-year growth"), render: (row) => row.yoy_collected_growth_pct == null ? "—" : <bdi>{row.yoy_collected_growth_pct}%</bdi> },
        ]} />
      </PlatformSection>
      <PlatformSection title={t("Billing by company")}>
        <PlatformTable title={t("Billing by company")} rows={data.company_breakdown} rowKey={(row) => row.company_id} columns={[
          { title: t("Company"), render: (row) => <bdi>{row.company_name}</bdi> },
          { title: t("Plan"), render: (row) => <bdi>{row.plan_name}</bdi> },
          { title: t("Billed"), render: (row) => amount(row.billed) },
          { title: t("Collected"), render: (row) => amount(row.collected) },
          { title: t("Outstanding"), render: (row) => amount(row.outstanding) },
          { title: t("Status"), render: (row) => <PlatformLabel value={row.payment_status} /> },
        ]} />
      </PlatformSection>
    </>}
  </>}</PlatformResource>;
}

export function PlatformAnalytics() {
  const t = useUiText();
  const [company, setCompany] = useState("");
  const load = useCallback((signal: AbortSignal) => platformService.analytics({ company_id: company || undefined }, signal), [company]);
  const resource = useWorkspaceResource(load);
  const data = resource.data;
  return <PlatformResource {...resource}>{data && <>
    <PlatformSection title={t("Usage filters")}>
      <label className="local-field max-w-sm">{t("Company")}<select value={company} onChange={(event) => setCompany(event.target.value)}><CompanyOptions companies={data.companies} /></select></label>
    </PlatformSection>
    <PlatformMetrics items={[
      { label: t("Documents"), value: data.summary.total_documents, icon: "file" },
      { label: t("Approved documents"), value: data.summary.approved_documents, icon: "approval-queue" },
      { label: t("Successful extraction runs"), value: data.summary.ai_success_runs, icon: "analytics" },
      { label: t("Failed extraction runs"), value: data.summary.ai_failed_runs, icon: "alert" },
    ]} />
    <div className="grid gap-4 lg:grid-cols-2">
      <PlatformSection title={t("Document uploads by month")}>
        <V22HorizontalBars rows={data.monthly_series.map((row) => ({ label: row.month_key, value: row.uploaded_documents }))} />
      </PlatformSection>
      <PlatformSection title={t("Extraction methods")}>
        <PlatformTable title={t("Extraction methods")} rows={data.ai_methods} rowKey={(row) => row.method} columns={[
          { title: t("Method"), render: (row) => <bdi>{row.method}</bdi> },
          { title: t("Fields"), render: (row) => row.field_count },
          { title: t("Average confidence"), render: (row) => <bdi>{Number(row.avg_confidence).toLocaleString(undefined, { style: "percent", maximumFractionDigits: 1 })}</bdi> },
        ]} />
      </PlatformSection>
    </div>
    <PlatformSection title={t("Company usage")}>
      <PlatformTable title={t("Company usage")} rows={data.company_usage} rowKey={(row) => row.company_id} columns={[
        { title: t("Company"), render: (row) => <bdi>{row.company_name}</bdi> },
        { title: t("Users"), render: (row) => row.total_users },
        { title: t("Documents"), render: (row) => row.total_documents },
        { title: t("Approved documents"), render: (row) => row.approved_documents },
        { title: t("Failed extraction runs"), render: (row) => row.ai_failed_runs },
      ]} />
    </PlatformSection>
  </>}</PlatformResource>;
}

export function PlatformAudit() {
  const t = useUiText();
  const [page, setPage] = useState(1);
  const [category, setCategory] = useState("");
  const [outcome, setOutcome] = useState("");
  const [search, setSearch] = useState("");
  const [integrity, setIntegrity] = useState<{ is_valid: boolean; checked_rows: number } | null>(null);
  const action = usePlatformAction();
  const size = 25;
  const load = useCallback((signal: AbortSignal) => platformService.auditLogs({
    category: category || undefined, outcome: outcome || undefined, search: search || undefined, page, page_size: size,
  }, signal), [category, outcome, search, page]);
  const resource = useWorkspaceResource(load);
  return <PlatformSection title={t("Platform audit log")} action={
    <button type="button" className="df-btn" disabled={action.pending} onClick={() => void action.run(async () => { setIntegrity(await platformService.verifyAuditChain()); })}>{t("Verify integrity")}</button>
  }>
    {integrity && <p role="status">{t(integrity.is_valid ? "Audit log verified" : "Audit log integrity check failed")} · {integrity.checked_rows} {t("records")}</p>}
    {action.error && <p role="alert" className="local-message local-message--error">{action.error}</p>}
    <div className="local-filters">
      <label className="local-field">{t("Search")}<input type="search" value={search} onChange={(event) => { setSearch(event.target.value); setPage(1); }} /></label>
      <label className="local-field">{t("Category")}<select value={category} onChange={(event) => { setCategory(event.target.value); setPage(1); }}>
        <option value="">{t("All")}</option>
        {["SECURITY", "COMPANIES", "MONITORING", "BILLING", "SETTINGS", "TEAM", "OTHER"].map((value) => <option key={value} value={value}>{t(value)}</option>)}
      </select></label>
      <label className="local-field">{t("Outcome")}<select value={outcome} onChange={(event) => { setOutcome(event.target.value); setPage(1); }}>
        <option value="">{t("All")}</option>
        {["SUCCESS", "DENIED", "FAILED"].map((value) => <option key={value} value={value}>{t(value)}</option>)}
      </select></label>
    </div>
    <PlatformResource {...resource}>{resource.data && <>
      <AuditEntries rows={resource.data.items} />
      <PlatformPager page={page} size={size} total={resource.data.total} change={setPage} />
    </>}</PlatformResource>
  </PlatformSection>;
}

