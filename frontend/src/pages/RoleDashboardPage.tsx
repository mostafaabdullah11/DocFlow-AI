import { useCallback } from "react";
import { Link } from "react-router-dom";
import AriesWorkspace from "../components/layout/AriesWorkspace";
import { TonedIcon, V22Icon, V22MeterBar } from "../components/ui";
import type { V22IconName, V22Tone } from "../components/ui";
import { useAuth } from "../context/AuthContext";
import { useLanguage } from "../context/LanguageContext";
import { apiRequest } from "../services/api";
import { useWorkspaceResource } from "../components/workspace/WorkspaceUI";
import { hasPermission } from "../types/auth";
import type { User } from "../types/auth";

type OwnWork = {
  processing: number;
  awaiting_review: number;
  rejected: number;
  approved: number;
};

type CompanyCounts = {
  total_uploaded_documents: number;
  total_processed_documents: number;
  approved_documents: number;
  rejected_documents: number;
  unacknowledged_validation_errors: number;
  low_confidence_warnings: number;
  documents_with_open_anomalies: number;
};

type OrderTotals = {
  currency: string;
  order_count: number;
  ordered: string;
  invoiced: string;
  remaining: string;
};

type InvoiceTotals = {
  currency: string;
  invoice_gross: string;
  paid_gross: string;
  credited_gross: string;
  outstanding_gross: string;
};

export interface RoleDashboardData {
  my_work: OwnWork;
  unread_notifications: number;
  permissions: string[];
  company_counts?: CompanyCounts;
  financial_orders?: OrderTotals[];
  financial_invoices?: InvoiceTotals[];
}

type Metric = {
  en: string;
  ar: string;
  value: number | undefined;
  icon: V22IconName;
  tone?: V22Tone;
};

const titles = {
  OWNER: ["Company owner dashboard", "لوحة مالك الشركة"],
  ADMIN: ["Administrator dashboard", "لوحة مدير الشركة"],
  MANAGER: ["Manager dashboard", "لوحة المدير"],
  EMPLOYEE: ["My dashboard", "لوحتي"],
} as const;

function MetricGrid({
  metrics,
  columns = "sm:grid-cols-2 xl:grid-cols-4",
  totalBase,
}: {
  metrics: Metric[];
  columns?: string;
  totalBase?: number;
}) {
  const { language } = useLanguage();
  const number = new Intl.NumberFormat(language === "ar" ? "ar-EG" : "en-US");

  return (
    <div className={`grid grid-cols-1 gap-4 ${columns}`}>
      {metrics.map(({ en, ar, value, icon, tone }) => {
        const validValue = typeof value === "number" && Number.isFinite(value);
        const showMeter =
          validValue &&
          typeof totalBase === "number" &&
          totalBase > 0 &&
          value >= 0;

        return (
          <article
            className="card-crisp p-5 flex flex-col justify-between gap-3 min-h-[124px] hover:shadow-cardHover transition-shadow"
            key={en}
          >
            <div className="flex items-start justify-between gap-3">
              <span className="text-[13px] font-semibold text-[#667085] leading-snug flex-1 min-w-0 break-words">
                {language === "ar" ? ar : en}
              </span>
              <TonedIcon
                name={icon}
                tone={tone ?? "blue"}
                className="!w-9 !h-9 !rounded-xl shrink-0"
              />
            </div>
            <div className="space-y-2.5">
              <strong className="block text-[28px] font-extrabold tracking-tight text-[#101828] tabular-nums leading-none">
                {validValue ? number.format(value) : "—"}
              </strong>
              {showMeter && (
                <V22MeterBar
                  value={value}
                  max={totalBase}
                  tone={tone ?? "blue"}
                />
              )}
            </div>
          </article>
        );
      })}
    </div>
  );
}

function AttentionRows({ metrics }: { metrics: Metric[] }) {
  const { language } = useLanguage();
  const number = new Intl.NumberFormat(language === "ar" ? "ar-EG" : "en-US");

  return (
    <div className="divide-y divide-[#EAECF0] rounded-xl border border-[#EAECF0] bg-[#F8FAFC]">
      {metrics.map(({ en, ar, value, icon, tone }) => {
        const validValue = typeof value === "number" && Number.isFinite(value);
        const activeTone = !validValue || value === 0 ? "green" : (tone ?? "amber");
        const pillClass =
          !validValue
            ? "bg-slate-100 text-slate-600 border-slate-200"
            : value === 0
              ? "bg-emerald-50 text-emerald-700 border-emerald-200"
              : activeTone === "red"
                ? "bg-rose-50 text-rose-700 border-rose-200"
                : activeTone === "blue"
                  ? "bg-blue-50 text-[#1D63ED] border-blue-200"
                  : "bg-amber-50 text-amber-700 border-amber-200";

        return (
          <div
            key={en}
            className="px-4 py-3.5 flex items-center justify-between gap-3"
          >
            <div className="flex items-center gap-3 min-w-0 flex-1">
              <TonedIcon
                name={icon}
                tone={activeTone}
                className="!w-9 !h-9 !rounded-xl shrink-0"
              />
              <span className="text-[13.5px] font-semibold text-[#344054] leading-snug min-w-0 break-words">
                {language === "ar" ? ar : en}
              </span>
            </div>
            <strong
              className={`inline-flex items-center justify-center min-w-[38px] px-2.5 py-1 rounded-full border text-[14px] font-extrabold tracking-tight tabular-nums shrink-0 ${pillClass}`}
            >
              {validValue ? number.format(value) : "—"}
            </strong>
          </div>
        );
      })}
    </div>
  );
}

function MoneyTable({
  rows,
  kind,
}: {
  rows: (OrderTotals | InvoiceTotals)[];
  kind: "orders" | "invoices";
}) {
  const { language } = useLanguage();
  const tr = (en: string, ar: string) => (language === "ar" ? ar : en);

  // Render exact decimal strings without rounding or combining different currencies.
  const headers =
    kind === "orders"
      ? [
          tr("Currency", "العملة"),
          tr("Orders", "الطلبات"),
          tr("Ordered", "إجمالي الطلبات"),
          tr("Invoiced", "المفوتر"),
          tr("Remaining", "المتبقي"),
          tr("Utilization", "نسبة الاستخدام"),
        ]
      : [
          tr("Currency", "العملة"),
          tr("Invoice gross", "إجمالي الفواتير"),
          tr("Paid", "المدفوع"),
          tr("Credits", "الأرصدة الدائنة"),
          tr("Outstanding", "المستحق"),
          tr("Settled", "نسبة التسوية"),
        ];

  return (
    <section className="card-crisp overflow-hidden">
      <div className="px-6 py-4 border-b border-[#EAECF0] flex items-center justify-between gap-3">
        <h2 className="text-[15px] font-bold text-[#101828]">
          {kind === "orders"
            ? tr("Purchase order balances", "أرصدة أوامر الشراء")
            : tr("Approved invoice balances", "أرصدة الفواتير المعتمدة")}
        </h2>
        <TonedIcon
          name={kind === "orders" ? "po-matching" : "financial-operations"}
          tone="blue"
        />
      </div>

      {rows.length ? (
        <div className="overflow-x-auto">
          <table className="df-doc-table df-doc-table--compact w-full border-collapse text-start">
            <thead className="bg-[#F8FAFC] border-b border-[#EAECF0] text-[11px] font-semibold uppercase tracking-wider text-[#667085]">
              <tr>
                {headers.map((h, i) => (
                  <th
                    scope="col"
                    key={h}
                    className={`py-3 px-5 ${i === 0 ? "text-start" : "text-end"}`}
                  >
                    {h}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-[#F2F4F7] text-[13px]">
              {rows.map((row) => {
                const totalNum = Number(
                  "order_count" in row ? row.ordered : row.invoice_gross,
                );
                const settledNum =
                  "order_count" in row
                    ? Number(row.invoiced)
                    : Number(row.paid_gross) + Number(row.credited_gross);
                const ratioPct =
                  Number.isFinite(totalNum) &&
                  totalNum > 0 &&
                  Number.isFinite(settledNum)
                    ? Math.max(0, Math.min(100, Math.round((settledNum / totalNum) * 100)))
                    : 0;

                return (
                  <tr key={row.currency} className="hover:bg-[#F8FAFC]">
                    <th
                      scope="row"
                      className="py-3.5 px-5 text-start font-bold text-[#101828]"
                    >
                      <bdi className="inline-flex items-center px-2.5 py-0.5 rounded-md bg-blue-50 text-[#1D63ED] border border-blue-200 text-[12px] font-semibold">
                        {row.currency}
                      </bdi>
                    </th>
                    {("order_count" in row
                      ? [row.order_count, row.ordered, row.invoiced, row.remaining]
                      : [
                          row.invoice_gross,
                          row.paid_gross,
                          row.credited_gross,
                          row.outstanding_gross,
                        ]
                    ).map((value, index) => (
                      <td
                        key={index}
                        className="py-3.5 px-5 text-end font-semibold text-[#101828] tabular-nums whitespace-nowrap"
                      >
                        <bdi>{value ?? "—"}</bdi>
                      </td>
                    ))}
                    <td className="py-3.5 px-5 min-w-[132px]">
                      <div className="flex items-center justify-end gap-2.5">
                        <div className="w-16">
                          <V22MeterBar
                            value={ratioPct}
                            tone={ratioPct >= 90 ? "green" : "blue"}
                          />
                        </div>
                        <span className="text-[12px] font-semibold text-[#475467] tabular-nums w-9 text-end">
                          {ratioPct}%
                        </span>
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      ) : (
        <p className="py-8 px-6 text-center text-[13px] text-[#667085]">
          {tr("No balances available.", "لا توجد أرصدة متاحة.")}
        </p>
      )}
    </section>
  );
}

function RoleDashboard({ user }: { user: User }) {
  const { language } = useLanguage();
  const tr = (en: string, ar: string) => (language === "ar" ? ar : en);
  const load = useCallback(
    (signal: AbortSignal) =>
      apiRequest<RoleDashboardData>("/dashboard/v2", {
        requiresAuth: true,
        signal,
      }),
    [],
  );
  const resource = useWorkspaceResource(load);
  const data = resource.data;
  const financial =
    hasPermission(user, "analytics:view") &&
    Boolean(data?.permissions.includes("analytics:view"));
  const company = financial ? data?.company_counts : undefined;
  const own = data?.my_work;
  const role = user.role in titles ? user.role as keyof typeof titles : "EMPLOYEE";
  const title = titles[role][language === "ar" ? 1 : 0];

  return (
    <AriesWorkspace
      active="dashboard"
      title={title}
      description={tr(
        "Document operations and your work",
        "عمليات المستندات ومهامك",
      )}
    >
      <div className="space-y-5">
        {/* WELCOME BANNER */}
        <section className="card-crisp p-6 flex flex-wrap items-center justify-between gap-4">
          <div>
            <h2 className="text-[20px] font-bold text-[#101828]">
              {tr("Welcome back,", "مرحباً بعودتك،")}{" "}
              <bdi>{user.full_name}</bdi>
            </h2>
            <p className="mt-1 text-[13px] text-[#667085]">
              {tr(
                "Track documents, decisions and outstanding work in one place.",
                "تابع المستندات والقرارات والمهام المعلقة من مكان واحد.",
              )}
            </p>
          </div>
          <button
            className="df-btn"
            disabled={resource.loading}
            onClick={resource.refresh}
            type="button"
          >
            <V22Icon name="refresh" size={16} />
            <span>{tr("Refresh", "تحديث")}</span>
          </button>
        </section>

        {resource.loading && (
          <div
            role="status"
            className="card-crisp py-10 px-6 flex items-center justify-center gap-3 text-[13.5px] font-medium text-[#667085]"
          >
            <span className="w-4 h-4 rounded-full border-2 border-[#D0D5DD] border-t-[#1D63ED] spinner" />
            <span>{tr("Loading statistics…", "جارٍ تحميل الإحصائيات…")}</span>
          </div>
        )}

        {resource.error && (
          <div
            role="alert"
            className="card-crisp p-5 border-rose-200 bg-rose-50 flex flex-wrap items-center justify-between gap-4"
          >
            <p className="text-[13.5px] font-medium text-rose-800">
              {tr(
                "Could not load dashboard statistics.",
                "تعذر تحميل إحصائيات لوحة التحكم.",
              )}{" "}
              <bdi>{resource.error}</bdi>
            </p>
            <button className="df-btn" type="button" onClick={resource.refresh}>
              {tr("Retry", "إعادة المحاولة")}
            </button>
          </div>
        )}

        {data && (
          <>
            <section className="space-y-3.5">
              <div className="flex items-center justify-between gap-3">
                <h2 className="text-[15.5px] font-bold text-[#101828]">
                  {company
                    ? tr("Company overview", "نظرة عامة على الشركة")
                    : tr("My work", "مهامي")}
                </h2>
                <span className="text-[12px] font-medium text-[#667085]">
                  {company
                    ? tr("Company totals", "إجماليات الشركة")
                    : tr("Your uploads only", "مستنداتك المرفوعة فقط")}
                </span>
              </div>

              <MetricGrid
                totalBase={
                  company
                    ? company.total_uploaded_documents
                    : (own?.processing ?? 0) +
                      (own?.awaiting_review ?? 0) +
                      (own?.approved ?? 0) +
                      (own?.rejected ?? 0)
                }
                metrics={
                  company
                    ? [
                        {
                          en: "Uploaded documents",
                          ar: "المستندات المرفوعة",
                          value: company.total_uploaded_documents,
                          icon: "library",
                          tone: "blue",
                        },
                        {
                          en: "Processed documents",
                          ar: "المستندات المعالجة",
                          value: company.total_processed_documents,
                          icon: "activity-log",
                          tone: "cyan",
                        },
                        {
                          en: "Approved documents",
                          ar: "المستندات المعتمدة",
                          value: company.approved_documents,
                          icon: "validation",
                          tone: "green",
                        },
                        {
                          en: "Rejected documents",
                          ar: "المستندات المرفوضة",
                          value: company.rejected_documents,
                          icon: "close",
                          tone: "red",
                        },
                      ]
                    : [
                        {
                          en: "Processing",
                          ar: "قيد المعالجة",
                          value: own?.processing,
                          icon: "activity-log",
                          tone: "blue",
                        },
                        {
                          en: "Awaiting review",
                          ar: "بانتظار المراجعة",
                          value: own?.awaiting_review,
                          icon: "clock",
                          tone: "amber",
                        },
                        {
                          en: "Approved",
                          ar: "معتمدة",
                          value: own?.approved,
                          icon: "validation",
                          tone: "green",
                        },
                        {
                          en: "Rejected",
                          ar: "مرفوضة",
                          value: own?.rejected,
                          icon: "close",
                          tone: "red",
                        },
                      ]
                }
              />
            </section>

            <div className="grid grid-cols-1 xl:grid-cols-2 gap-5">
              <section className="card-crisp p-6 space-y-4">
                <h2 className="text-[15px] font-bold text-[#101828]">
                  {company
                    ? tr("Issues needing attention", "مشكلات تحتاج إلى متابعة")
                    : tr("Notifications", "الإشعارات")}
                </h2>
                <AttentionRows
                  metrics={
                    company
                      ? [
                          {
                            en: "Unacknowledged validation errors",
                            ar: "أخطاء تحقق لم تُراجع",
                            value: company.unacknowledged_validation_errors,
                            icon: "shield",
                            tone: "red",
                          },
                          {
                            en: "Low confidence warnings",
                            ar: "تحذيرات الثقة المنخفضة",
                            value: company.low_confidence_warnings,
                            icon: "alert",
                            tone: "amber",
                          },
                          {
                            en: "Documents with anomalies",
                            ar: "مستندات بها حالات شاذة",
                            value: company.documents_with_open_anomalies,
                            icon: "activity-log",
                            tone: "amber",
                          },
                        ]
                      : [
                          {
                            en: "Unread notifications",
                            ar: "إشعارات غير مقروءة",
                            value: data.unread_notifications,
                            icon: "bell",
                            tone: "blue",
                          },
                        ]
                  }
                />
              </section>

              <section className="card-crisp p-6 space-y-4">
                <h2 className="text-[15px] font-bold text-[#101828]">
                  {tr("Quick actions", "إجراءات سريعة")}
                </h2>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                  <Link to="/upload" className="df-btn !justify-start">
                    <V22Icon name="plus" size={16} className="text-[#1D63ED]" />
                    <span>{tr("Upload documents", "رفع المستندات")}</span>
                  </Link>
                  <Link
                    to="/documents?bucket=review"
                    className="df-btn !justify-start"
                  >
                    <V22Icon name="review" size={16} className="text-[#1D63ED]" />
                    <span>{tr("Review documents", "مراجعة المستندات")}</span>
                  </Link>
                  <Link
                    to="/operations/business?tab=notifications"
                    className="df-btn !justify-start"
                  >
                    <V22Icon name="bell" size={16} className="text-[#1D63ED]" />
                    <span>
                      {tr("Notifications", "الإشعارات")}{" "}
                      <bdi className="ms-1 px-1.5 py-0.5 rounded-full bg-blue-50 text-[#1D63ED] text-[11px] font-bold">
                        {data.unread_notifications}
                      </bdi>
                    </span>
                  </Link>
                  {financial && (
                    <Link
                      to="/operations/business?tab=reports"
                      className="df-btn !justify-start"
                    >
                      <V22Icon
                        name="analytics"
                        size={16}
                        className="text-[#1D63ED]"
                      />
                      <span>
                        {tr("Reports and analytics", "التقارير والتحليلات")}
                      </span>
                    </Link>
                  )}
                  {hasPermission(user, "users:manage") && (
                    <Link to="/admin/users" className="df-btn !justify-start">
                      <V22Icon name="team" size={16} className="text-[#1D63ED]" />
                      <span>{tr("Manage team", "إدارة الفريق")}</span>
                    </Link>
                  )}
                  {hasPermission(user, "company:settings") && (
                    <Link
                      to="/settings?section=company"
                      className="df-btn !justify-start"
                    >
                      <V22Icon
                        name="building"
                        size={16}
                        className="text-[#1D63ED]"
                      />
                      <span>{tr("Company settings", "إعدادات الشركة")}</span>
                    </Link>
                  )}
                  {hasPermission(user, "audit:view") && (
                    <Link
                      to="/operations/business?tab=audit"
                      className="df-btn !justify-start"
                    >
                      <V22Icon
                        name="shield"
                        size={16}
                        className="text-[#1D63ED]"
                      />
                      <span>{tr("Audit log", "سجل التدقيق")}</span>
                    </Link>
                  )}
                  <Link
                    to="/settings?section=security"
                    className="df-btn !justify-start"
                  >
                    <V22Icon name="lock" size={16} className="text-[#1D63ED]" />
                    <span>{tr("Account security", "أمان الحساب")}</span>
                  </Link>
                </div>
              </section>
            </div>

            {company && (
              <section className="space-y-3.5">
                <div className="flex items-center justify-between gap-3">
                  <h2 className="text-[15.5px] font-bold text-[#101828]">
                    {tr("My work", "مهامي")}
                  </h2>
                  <span className="text-[12px] font-medium text-[#667085]">
                    {tr("Your uploads only", "مستنداتك المرفوعة فقط")}
                  </span>
                </div>
                <MetricGrid
                  totalBase={
                    (own?.processing ?? 0) +
                    (own?.awaiting_review ?? 0) +
                    (own?.approved ?? 0) +
                    (own?.rejected ?? 0)
                  }
                  metrics={[
                    {
                      en: "Processing",
                      ar: "قيد المعالجة",
                      value: own?.processing,
                      icon: "activity-log",
                      tone: "blue",
                    },
                    {
                      en: "Awaiting review",
                      ar: "بانتظار المراجعة",
                      value: own?.awaiting_review,
                      icon: "clock",
                      tone: "amber",
                    },
                    {
                      en: "Approved",
                      ar: "معتمدة",
                      value: own?.approved,
                      icon: "validation",
                      tone: "green",
                    },
                    {
                      en: "Rejected",
                      ar: "مرفوضة",
                      value: own?.rejected,
                      icon: "close",
                      tone: "red",
                    },
                  ]}
                />
              </section>
            )}

            {financial && (data.financial_orders || data.financial_invoices) && (
              <div className="rounded-xl border border-amber-200 bg-amber-50/70 px-4 py-3 flex items-center gap-2.5 text-[12.5px] font-medium text-amber-800">
                <V22Icon name="info" size={16} className="text-amber-600 shrink-0" />
                <span>
                  {tr(
                    "Ledger balances require reconciliation before accounting sign-off.",
                    "تتطلب أرصدة السجل المالي التسوية قبل الاعتماد المحاسبي.",
                  )}
                </span>
              </div>
            )}

            {financial && data.financial_orders && (
              <MoneyTable kind="orders" rows={data.financial_orders} />
            )}
            {financial && data.financial_invoices && (
              <MoneyTable kind="invoices" rows={data.financial_invoices} />
            )}
          </>
        )}
      </div>
    </AriesWorkspace>
  );
}

export default function RoleDashboardPage() {
  const { user } = useAuth();
  return user ? (
    <RoleDashboard
      key={`${user.company_id}:${user.id}:${user.role}`}
      user={user}
    />
  ) : null;
}
