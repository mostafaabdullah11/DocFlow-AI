import { useEffect, useState } from "react";
import { Link, Navigate } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import { useLanguage, useUiText } from "../context/LanguageContext";
import authService from "../services/authService";
import AriesWorkspace from "../components/layout/AriesWorkspace";
import { TonedIcon, V22Icon, V22LoadingScreen } from "../components/ui";

function dateText(value: string | null | undefined): string {
  if (!value) {
    return "Not available";
  }
  const date = new Date(value);
  return Number.isNaN(date.getTime())
    ? "Not available"
    : date.toLocaleDateString("en-US", {
        year: "numeric",
        month: "short",
        day: "numeric",
      });
}

export default function DashboardPage() {
  const uiText = useUiText();
  const { language } = useLanguage();
  const { user, isAuthenticated, isInitializing, isAdmin } = useAuth();

  const [total, setTotal] = useState<number | null>(null);
  const [loading, setLoading] = useState(false);
  const [countError, setCountError] = useState(false);

  const companyId = user?.company_id;

  useEffect(() => {
    if (!isAdmin || !companyId) {
      return;
    }

    let cancelled = false;
    setLoading(true);
    setCountError(false);

    authService
      .getCompanyUsers({ page: 1, page_size: 1 })
      .then((response) => {
        if (!cancelled) {
          setTotal(response.total);
        }
      })
      .catch(() => {
        if (!cancelled) {
          setCountError(true);
          setTotal(null);
        }
      })
      .finally(() => {
        if (!cancelled) {
          setLoading(false);
        }
      });

    return () => {
      cancelled = true;
    };
  }, [isAdmin, companyId]);

  if (isInitializing) {
    return <V22LoadingScreen label={uiText("Opening workspace...")} />;
  }

  if (!isAuthenticated || !user) {
    return <Navigate to="/login" replace />;
  }

  const firstName = user.full_name.trim().split(/\s+/)[0] || "there";
  const today = new Date().toLocaleDateString("en-US", {
    weekday: "long",
    month: "long",
    day: "numeric",
    year: "numeric",
  });

  return (
    <AriesWorkspace
      active="dashboard"
      title={uiText("Dashboard")}
      description={uiText("Your company workspace, all in one clear place.")}
    >
      <div className="space-y-5">
        <section className="card-crisp p-6 grid grid-cols-1 lg:grid-cols-3 gap-6 items-center">
          <div className="lg:col-span-2">
            <span className="inline-flex items-center px-2.5 py-0.5 rounded-full text-[11px] font-semibold bg-blue-50 text-[#1D63ED] border border-blue-200 uppercase tracking-wider">
              {user.role === "OWNER"
                ? language === "ar"
                  ? "مساحة عمل مالك الشركة"
                  : "COMPANY OWNER WORKSPACE"
                : isAdmin
                  ? language === "ar"
                    ? "مساحة عمل المسؤول"
                    : "ADMINISTRATOR WORKSPACE"
                  : language === "ar"
                    ? "مساحة عمل الموظف"
                    : "EMPLOYEE WORKSPACE"}
            </span>

            <h2 className="mt-2.5 text-[22px] font-bold text-[#101828]">
              {uiText("Welcome back, ")}
              {firstName}
            </h2>

            <p className="mt-1 text-[13.5px] text-[#667085]">
              {uiText(
                "Here's what you need to know about your account and company workspace today.",
              )}
            </p>

            <div className="mt-4 flex flex-wrap items-center gap-3">
              {isAdmin && (
                <Link className="df-btn df-btn--primary" to="/admin/users">
                  <V22Icon name="team" size={16} />
                  <span>{uiText("Manage team")}</span>
                </Link>
              )}

              <span className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-[#F8FAFC] border border-[#EAECF0] text-[12.5px] font-medium text-[#475467]">
                <V22Icon name="clock" size={14} />
                <span>{today}</span>
              </span>
            </div>
          </div>

          <div className="rounded-xl bg-[#F8FAFC] border border-[#EAECF0] p-5">
            <div className="flex items-center justify-between gap-2 mb-2.5">
              <span className="text-[11px] font-bold uppercase tracking-wider text-[#667085]">
                {uiText("WORKSPACE STATUS")}
              </span>
              <TonedIcon name="building" tone="blue" />
            </div>
            <strong className="text-[15px] font-bold text-[#101828] block">
              {user.is_active ? "Your account is active" : "Account inactive"}
            </strong>
            <p className="mt-1 text-[12.5px] text-[#667085]">
              {isAdmin
                ? "You're signed in as the company administrator."
                : "You're signed in with employee access."}
            </p>
            <span
              className={`mt-3 inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11.5px] font-semibold border ${
                user.is_active
                  ? "bg-emerald-50 text-emerald-700 border-emerald-200"
                  : "bg-slate-100 text-slate-600 border-slate-200"
              }`}
            >
              <span
                className={`w-1.5 h-1.5 rounded-full ${
                  user.is_active ? "bg-emerald-500" : "bg-slate-400"
                }`}
              />
              {user.is_active ? uiText("Active") : uiText("Inactive")}
            </span>
          </div>
        </section>

        <section
          className="grid grid-cols-1 sm:grid-cols-3 gap-4"
          aria-label={uiText("Current account overview")}
        >
          <article className="card-crisp p-5">
            <div className="flex items-center justify-between gap-2">
              <span className="text-[12.5px] font-semibold text-[#667085]">
                {uiText("Your role")}
              </span>
              <TonedIcon name="shield" tone="blue" />
            </div>
            <strong className="mt-2 block text-[24px] font-extrabold text-[#101828]">
              {isAdmin ? "Admin" : uiText("Employee")}
            </strong>
            <p className="mt-1 text-[12px] text-[#667085]">
              {isAdmin ? "Company administrator" : "Company employee"}
            </p>
          </article>

          <article className="card-crisp p-5">
            <div className="flex items-center justify-between gap-2">
              <span className="text-[12.5px] font-semibold text-[#667085]">
                {uiText("Account status")}
              </span>
              <TonedIcon name="validation" tone="green" />
            </div>
            <strong className="mt-2 block text-[24px] font-extrabold text-[#101828]">
              {user.is_active ? uiText("Active") : uiText("Inactive")}
            </strong>
            <p className="mt-1 text-[12px] text-[#667085]">
              {uiText("Current account information")}
            </p>
          </article>

          <article className="card-crisp p-5">
            <div className="flex items-center justify-between gap-2">
              <span className="text-[12.5px] font-semibold text-[#667085]">
                {uiText("Company users")}
              </span>
              <TonedIcon name="team" tone="purple" />
            </div>
            <strong className="mt-2 block text-[24px] font-extrabold text-[#101828] tabular-nums">
              {isAdmin
                ? loading
                  ? "…"
                  : countError
                    ? "—"
                    : (total ?? "—")
                : "—"}
            </strong>
            <p className="mt-1 text-[12px] text-[#667085]">
              {isAdmin
                ? countError
                  ? "Could not load user count"
                  : "Accounts in your company"
                : "Administrator only"}
            </p>
          </article>
        </section>

        <section className="grid grid-cols-1 lg:grid-cols-2 gap-5">
          <article className="card-crisp p-6">
            <div className="flex items-start justify-between gap-3 mb-4">
              <div>
                <span className="text-[11px] font-bold uppercase tracking-wider text-[#1D63ED]">
                  {uiText("PROFILE DETAILS")}
                </span>
                <h3 className="text-[16px] font-bold text-[#101828] mt-0.5">
                  {uiText("Account information")}
                </h3>
                <p className="text-[12.5px] text-[#667085]">
                  {uiText("Your details from the active session.")}
                </p>
              </div>
              <TonedIcon name="user" tone="blue" />
            </div>

            <dl className="divide-y divide-[#F2F4F7] text-[13px]">
              <div className="py-2.5 flex justify-between gap-4">
                <dt className="text-[#667085] font-medium">
                  {uiText("Full name")}
                </dt>
                <dd className="font-semibold text-[#101828]">{user.full_name}</dd>
              </div>
              <div className="py-2.5 flex justify-between gap-4">
                <dt className="text-[#667085] font-medium">
                  {uiText("Email address")}
                </dt>
                <dd className="font-semibold text-[#101828]">{user.email}</dd>
              </div>
              <div className="py-2.5 flex justify-between gap-4">
                <dt className="text-[#667085] font-medium">
                  {uiText("Company ID")}
                </dt>
                <dd className="font-mono text-[12px] text-[#344054] break-all">
                  {user.company_id}
                </dd>
              </div>
              <div className="py-2.5 flex justify-between gap-4">
                <dt className="text-[#667085] font-medium">
                  {uiText("User role")}
                </dt>
                <dd className="font-semibold text-[#101828]">
                  {isAdmin ? uiText("Company Administrator") : uiText("Employee")}
                </dd>
              </div>
              <div className="py-2.5 flex justify-between gap-4">
                <dt className="text-[#667085] font-medium">
                  {uiText("Member since")}
                </dt>
                <dd className="font-semibold text-[#101828]">
                  {dateText(user.created_at)}
                </dd>
              </div>
            </dl>
          </article>

          <article className="card-crisp p-6">
            <div className="flex items-start justify-between gap-3 mb-4">
              <div>
                <span className="text-[11px] font-bold uppercase tracking-wider text-[#1D63ED]">
                  {uiText("QUICK ACCESS")}
                </span>
                <h3 className="text-[16px] font-bold text-[#101828] mt-0.5">
                  {uiText("What you can do")}
                </h3>
                <p className="text-[12.5px] text-[#667085]">
                  {uiText("Only currently available actions.")}
                </p>
              </div>
              <TonedIcon name="sparkles" tone="cyan" />
            </div>

            <div className="space-y-3">
              {isAdmin && (
                <Link
                  className="p-3.5 rounded-xl border border-[#EAECF0] hover:border-[#1D63ED] hover:bg-[#EFF6FF]/40 flex items-center justify-between gap-3"
                  to="/admin/users"
                >
                  <div className="flex items-center gap-3">
                    <TonedIcon name="team" tone="blue" />
                    <div>
                      <strong className="text-[13.5px] font-semibold text-[#101828] block">
                        {uiText("Team Management")}
                      </strong>
                      <small className="text-[12px] text-[#667085]">
                        {uiText("View users and add employees")}
                      </small>
                    </div>
                  </div>
                  <V22Icon
                    name="chevron-right"
                    size={16}
                    className="text-[#667085] rtl:rotate-180"
                  />
                </Link>
              )}

              <div className="p-3.5 rounded-xl border border-[#EAECF0] bg-[#F8FAFC] flex items-center justify-between gap-3">
                <div className="flex items-center gap-3">
                  <TonedIcon name="shield" tone="green" />
                  <div>
                    <strong className="text-[13.5px] font-semibold text-[#101828] block">
                      {uiText("Role-based access")}
                    </strong>
                    <small className="text-[12px] text-[#667085]">
                      {uiText("Your account uses secure permissions")}
                    </small>
                  </div>
                </div>
                <span className="px-2.5 py-0.5 rounded-full text-[11px] font-semibold bg-emerald-50 text-emerald-700 border border-emerald-200">
                  {uiText("Enabled")}
                </span>
              </div>

              <div className="p-3.5 rounded-xl border border-[#EAECF0] bg-[#F8FAFC] flex items-center justify-between gap-3">
                <div className="flex items-center gap-3">
                  <TonedIcon name="user" tone="slate" />
                  <div>
                    <strong className="text-[13.5px] font-semibold text-[#101828] block">
                      {uiText("Account information")}
                    </strong>
                    <small className="text-[12px] text-[#667085]">
                      {uiText("View your profile on this page")}
                    </small>
                  </div>
                </div>
                <span className="px-2.5 py-0.5 rounded-full text-[11px] font-semibold bg-blue-50 text-[#1D63ED] border border-blue-200">
                  {uiText("Available")}
                </span>
              </div>
            </div>
          </article>
        </section>
      </div>
    </AriesWorkspace>
  );
}
