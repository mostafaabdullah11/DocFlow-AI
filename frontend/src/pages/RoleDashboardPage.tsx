import { useCallback } from "react";
import { Link } from "react-router-dom";
import AriesWorkspace from "../components/layout/AriesWorkspace";
import Icon from "../components/common/Icon";
import type { IconName } from "../components/common/Icon";
import { useAuth } from "../context/AuthContext";
import { useLanguage } from "../context/LanguageContext";
import { apiRequest } from "../services/api";
import { useWorkspaceResource } from "../components/workspace/WorkspaceUI";
import { hasPermission } from "../types/auth";
import type { User } from "../types/auth";

type OwnWork = { processing: number; awaiting_review: number; rejected: number; approved: number };
type CompanyCounts = {
  total_uploaded_documents: number; total_processed_documents: number;
  approved_documents: number; rejected_documents: number;
  unacknowledged_validation_errors: number; low_confidence_warnings: number;
  documents_with_open_anomalies: number;
};
type OrderTotals = { currency: string; order_count: number; ordered: string; invoiced: string; remaining: string };
type InvoiceTotals = { currency: string; invoice_gross: string; paid_gross: string; credited_gross: string; outstanding_gross: string };
export interface RoleDashboardData {
  my_work: OwnWork;
  unread_notifications: number;
  permissions: string[];
  company_counts?: CompanyCounts;
  financial_orders?: OrderTotals[];
  financial_invoices?: InvoiceTotals[];
}

type Metric = { en: string; ar: string; value: number | undefined; icon: IconName; tone?: string };
const titles = {
  OWNER: ["Company owner dashboard", "لوحة مالك الشركة"],
  ADMIN: ["Administrator dashboard", "لوحة مدير الشركة"],
  MANAGER: ["Manager dashboard", "لوحة المدير"],
  EMPLOYEE: ["My dashboard", "لوحتي"],
} as const;

function MetricGrid({ metrics }: { metrics: Metric[] }) {
  const { language } = useLanguage();
  const number = new Intl.NumberFormat(language === "ar" ? "ar-EG" : "en-US");
  return <div className="df-role-metrics">{metrics.map(({ en, ar, value, icon, tone }) =>
    <article className="df-role-metric" key={en}>
      <span className={`df-metric-icon ${tone ?? "blue"}`}><Icon name={icon} size={20}/></span>
      <span>{language === "ar" ? ar : en}</span>
      <strong>{typeof value === "number" && Number.isFinite(value) ? number.format(value) : "—"}</strong>
    </article>)}</div>;
}

function MoneyTable({ rows, kind }: { rows: (OrderTotals | InvoiceTotals)[]; kind: "orders" | "invoices" }) {
  const { language } = useLanguage();
  const tr = (en: string, ar: string) => language === "ar" ? ar : en;
  // Render decimal strings without rounding or combining different currencies.
  const headers = kind === "orders"
    ? [tr("Currency", "العملة"), tr("Orders", "الطلبات"), tr("Ordered", "إجمالي الطلبات"), tr("Invoiced", "المفوتر"), tr("Remaining", "المتبقي")]
    : [tr("Currency", "العملة"), tr("Invoice gross", "إجمالي الفواتير"), tr("Paid", "المدفوع"), tr("Credits", "الأرصدة الدائنة"), tr("Outstanding", "المستحق")];
  return <section className="df-role-panel">
    <h2>{kind === "orders" ? tr("Purchase order balances", "أرصدة أوامر الشراء") : tr("Approved invoice balances", "أرصدة الفواتير المعتمدة")}</h2>
    {rows.length ? <div className="df-role-table-scroll"><table className="df-role-table">
      <thead><tr>{headers.map(h => <th scope="col" key={h}>{h}</th>)}</tr></thead>
      <tbody>{rows.map(row => <tr key={row.currency}>
        <th scope="row"><bdi>{row.currency}</bdi></th>
        {("order_count" in row
          ? [row.order_count, row.ordered, row.invoiced, row.remaining]
          : [row.invoice_gross, row.paid_gross, row.credited_gross, row.outstanding_gross])
          .map((value, index) => <td key={index}><bdi>{value ?? "—"}</bdi></td>)}
      </tr>)}</tbody>
    </table></div> : <p className="df-role-empty">{tr("No balances available.", "لا توجد أرصدة متاحة.")}</p>}
  </section>;
}

function RoleDashboard({ user }: { user: User }) {
  const { language } = useLanguage();
  const tr = (en: string, ar: string) => language === "ar" ? ar : en;
  const load = useCallback((signal: AbortSignal) => apiRequest<RoleDashboardData>("/dashboard/v2", { requiresAuth: true, signal }), []);
  const resource = useWorkspaceResource(load);
  const data = resource.data;
  const financial = hasPermission(user, "analytics:view") && data?.permissions.includes("analytics:view");
  const company = financial ? data?.company_counts : undefined;
  const own = data?.my_work;
  const title = titles[user.role][language === "ar" ? 1 : 0];

  return <AriesWorkspace active="dashboard" title={title} description={tr("Document operations and your work", "عمليات المستندات ومهامك")}>
    <div className="df-role-dashboard">
      <section className="df-role-hero">
        <div><span className="df-role-kicker">{tr("Company workspace", "مساحة عمل الشركة")}</span>
          <h2>{tr("Welcome back,", "مرحباً بعودتك،")} <bdi>{user.full_name}</bdi></h2>
          <p>{tr("Track documents, decisions and outstanding work in one place.", "تابع المستندات والقرارات والمهام المعلقة من مكان واحد.")}</p>
        </div>
        <button className="df-button" disabled={resource.loading} onClick={resource.refresh} type="button"><Icon name="refresh" size={17}/>{tr("Refresh", "تحديث")}</button>
      </section>
      {resource.loading && <p role="status" className="df-role-panel">{tr("Loading statistics…", "جارٍ تحميل الإحصائيات…")}</p>}
      {resource.error && <div role="alert" className="df-role-panel"><p>{tr("Could not load dashboard statistics.", "تعذر تحميل إحصائيات لوحة التحكم.")} <bdi>{resource.error}</bdi></p><button className="df-button" onClick={resource.refresh}>{tr("Retry", "إعادة المحاولة")}</button></div>}
      {data && <><section className="df-role-section">
        <div className="df-role-section-title"><h2>{company ? tr("Company overview", "نظرة عامة على الشركة") : tr("My work", "مهامي")}</h2><span>{company ? tr("Company totals", "إجماليات الشركة") : tr("Your uploads only", "مستنداتك المرفوعة فقط")}</span></div>
        <MetricGrid metrics={company ? [
          { en:"Uploaded documents", ar:"المستندات المرفوعة", value:company.total_uploaded_documents, icon:"files" },
          { en:"Processed documents", ar:"المستندات المعالجة", value:company.total_processed_documents, icon:"activity" },
          { en:"Approved documents", ar:"المستندات المعتمدة", value:company.approved_documents, icon:"check-circle", tone:"green" },
          { en:"Rejected documents", ar:"المستندات المرفوضة", value:company.rejected_documents, icon:"x", tone:"red" },
        ] : [
          { en:"Processing", ar:"قيد المعالجة", value:own?.processing, icon:"activity"},
          { en:"Awaiting review", ar:"بانتظار المراجعة", value:own?.awaiting_review, icon:"clock", tone:"amber"},
          { en:"Approved", ar:"معتمدة", value:own?.approved, icon:"check-circle", tone:"green"},
          { en:"Rejected", ar:"مرفوضة", value:own?.rejected, icon:"x", tone:"red"},
        ]}/>
      </section>
      <div className="df-role-split">
        <section className="df-role-panel">
          <h2>{company ? tr("Issues needing attention", "مشكلات تحتاج إلى متابعة") : tr("Notifications", "الإشعارات")}</h2>
          <MetricGrid metrics={company ? [
            { en:"Unacknowledged validation errors", ar:"أخطاء تحقق لم تُراجع", value:company.unacknowledged_validation_errors, icon:"shield", tone:"red" },
            { en:"Low confidence warnings", ar:"تحذيرات الثقة المنخفضة", value:company.low_confidence_warnings, icon:"info", tone:"amber" },
            { en:"Documents with anomalies", ar:"مستندات بها حالات شاذة", value:company.documents_with_open_anomalies, icon:"activity", tone:"amber" },
          ] : [{en:"Unread notifications",ar:"إشعارات غير مقروءة",value:data.unread_notifications,icon:"mail"}]}/>
        </section>
        <section className="df-role-panel">
          <h2>{tr("Quick actions", "إجراءات سريعة")}</h2>
          <div className="df-role-actions">
            <Link to="/upload"><Icon name="plus"/>{tr("Upload documents", "رفع المستندات")}</Link>
            <Link to="/documents?bucket=review"><Icon name="file"/>{tr("Review documents", "مراجعة المستندات")}</Link>
            <Link to="/operations/business?tab=notifications"><Icon name="mail"/>{tr("Notifications", "الإشعارات")} <bdi>{data.unread_notifications}</bdi></Link>
            {financial && <Link to="/operations/business?tab=reports"><Icon name="activity"/>{tr("Reports and analytics", "التقارير والتحليلات")}</Link>}
            {hasPermission(user,"users:manage") && <Link to="/admin/users"><Icon name="users"/>{tr("Manage team", "إدارة الفريق")}</Link>}
            {hasPermission(user,"company:settings") && <Link to="/settings?section=company"><Icon name="building"/>{tr("Company settings", "إعدادات الشركة")}</Link>}
            {hasPermission(user,"audit:view") && <Link to="/operations/business?tab=audit"><Icon name="shield"/>{tr("Audit log", "سجل التدقيق")}</Link>}
            <Link to="/settings?section=security"><Icon name="lock"/>{tr("Account security", "أمان الحساب")}</Link>
          </div>
        </section>
      </div>
      {company && <section className="df-role-section">
        <div className="df-role-section-title"><h2>{tr("My work", "مهامي")}</h2><span>{tr("Your uploads only", "مستنداتك المرفوعة فقط")}</span></div>
        <MetricGrid metrics={[
          { en:"Processing", ar:"قيد المعالجة", value:own?.processing, icon:"activity"},
          { en:"Awaiting review", ar:"بانتظار المراجعة", value:own?.awaiting_review, icon:"clock", tone:"amber"},
          { en:"Approved", ar:"معتمدة", value:own?.approved, icon:"check-circle", tone:"green"},
          { en:"Rejected", ar:"مرفوضة", value:own?.rejected, icon:"x", tone:"red"},
        ]}/>
      </section>}
      {financial && (data.financial_orders || data.financial_invoices) && <p className="df-role-empty">{tr("Ledger balances require reconciliation before accounting sign-off.", "تتطلب أرصدة السجل المالي التسوية قبل الاعتماد المحاسبي.")}</p>}
      {financial && data.financial_orders && <MoneyTable kind="orders" rows={data.financial_orders}/>}
      {financial && data.financial_invoices && <MoneyTable kind="invoices" rows={data.financial_invoices}/>}
      </>}
    </div>
  </AriesWorkspace>;
}

export default function RoleDashboardPage() {
  const { user } = useAuth();
  return user ? <RoleDashboard key={`${user.company_id}:${user.id}:${user.role}`} user={user}/> : null;
}
