import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import { Link, Navigate } from "react-router-dom";

import { useAuth } from "../context/AuthContext";
import { useLanguage, useUiText } from "../context/LanguageContext";
import type { RegisterCompanyResponse } from "../types/auth";
import { defaultAuthenticatedPath } from "../types/auth";
import { apiRequest } from "../services/api";
import { isLiveWorkspace } from "../services/workspaceService";
import { V22Accordion } from "../components/ui";
import AriesAuth from "../components/layout/AriesAuth";
import { V22Icon } from "../components/ui/V22Icons";
import { V22LoadingScreen } from "../components/ui/Modal";

type RegistrationForm = {
  company_name: string;
  admin_full_name: string;
  email: string;
  password: string;
  confirmPassword: string;
};

type RegistrationOptions = {
  enabled: boolean;
  email_verification_required: boolean;
  documents: { kind: "terms" | "privacy"; version: string; content: string }[];
};

type Errors = Partial<Record<keyof RegistrationForm, string>>;

const empty: RegistrationForm = {
  company_name: "",
  admin_full_name: "",
  email: "",
  password: "",
  confirmPassword: "",
};

function passwordStrength(password: string) {
  const checks = {
    len: password.length >= 12 && password.length <= 128,
    mixed: /[a-z]/.test(password) && /[A-Z]/.test(password),
    num: /\d/.test(password),
    sym: /[^A-Za-z0-9]/.test(password),
  };
  const score =
    (checks.len ? 1 : 0) +
    (checks.mixed ? 1 : 0) +
    (checks.num ? 1 : 0) +
    (checks.sym ? 1 : 0);

  if (!password) {
    return {
      checks,
      width: "0%",
      color: "bg-slate-300",
      label: "Enter password",
      labelAr: "أدخل كلمة المرور",
      textColor: "text-[#64748B]",
    };
  }
  if (!checks.len) {
    return {
      checks,
      width: "25%",
      color: "bg-[#EF4444]",
      label: "Min 12 chars",
      labelAr: "12 حرفاً على الأقل",
      textColor: "text-red-700",
    };
  }
  if (score <= 2) {
    return {
      checks,
      width: "55%",
      color: "bg-amber-500",
      label: "Fair",
      labelAr: "متوسطة",
      textColor: "text-amber-600",
    };
  }
  if (score === 3) {
    return {
      checks,
      width: "80%",
      color: "bg-[#0EA5E9]",
      label: "Good",
      labelAr: "جيدة",
      textColor: "text-[#0EA5E9]",
    };
  }
  return {
    checks,
    width: "100%",
    color: "bg-[#10B981]",
    label: "Strong",
    labelAr: "قوية",
    textColor: "text-emerald-700",
  };
}

export default function RegisterPage() {
  const uiText = useUiText();
  const { language, t } = useLanguage();
  const tr = (en: string, ar: string) => (language === "ar" ? ar : en);

  const {
    registerCompany,
    isLoading,
    isInitializing,
    isAuthenticated,
    user,
    error,
    clearError,
  } = useAuth();

  const [form, setForm] = useState<RegistrationForm>(empty);
  const [errors, setErrors] = useState<Errors>({});
  const [showPassword, setShowPassword] = useState(false);
  const [showConfirm, setShowConfirm] = useState(false);
  const [policyError, setPolicyError] = useState(false);
  const [policy, setPolicy] = useState<RegistrationOptions | null>(null);
  const [policyUnavailable, setPolicyUnavailable] = useState(false);
  const [policyReload, setPolicyReload] = useState(0);
  const [confirmEmail, setConfirmEmail] = useState("");

  useEffect(() => {
    if (!isLiveWorkspace || isAuthenticated) return;
    const controller = new AbortController();
    void apiRequest<RegistrationOptions>("/auth/registration-options", { signal: controller.signal })
      .then(setPolicy)
      .catch(() => { if (!controller.signal.aborted) setPolicyUnavailable(true); });
    return () => controller.abort();
  }, [isAuthenticated, policyReload]);

  const staged = policy?.email_verification_required === true;
  const [acceptedPolicies, setAcceptedPolicies] = useState(false);
  const [created, setCreated] = useState<RegisterCompanyResponse | null>(null);

  function update(key: keyof RegistrationForm, value: string) {
    setForm((previous) => ({
      ...previous,
      [key]: value,
    }));

    setErrors((previous) => ({
      ...previous,
      [key]: undefined,
      ...(key === "password" ? { confirmPassword: undefined } : {}),
    }));

    clearError();
  }

  function validate(): boolean {
    const next: Errors = {};

    if (
      form.company_name.trim().length < 2 ||
      form.company_name.trim().length > 150
    ) {
      next.company_name = "Company name must contain 2–150 characters.";
    }

    if (
      form.admin_full_name.trim().length < 2 ||
      form.admin_full_name.trim().length > 150
    ) {
      next.admin_full_name = "Full name must contain 2–150 characters.";
    }

    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(form.email.trim())) {
      next.email = "Enter a valid email address.";
    }

    if (form.password.length < 12 || form.password.length > 128) {
      next.password = "Password must contain 12–128 characters.";
    }

    if (form.confirmPassword !== form.password || !form.confirmPassword) {
      next.confirmPassword = "Passwords do not match.";
    }

    setErrors(next);
    return Object.keys(next).length === 0;
  }

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();

    if (isLoading || isInitializing || (isLiveWorkspace && !policy?.enabled)) return;
    const valid = validate();
    setPolicyError(!acceptedPolicies);
    if (!valid || !acceptedPolicies) return;

    if (staged && confirmEmail.trim().toLowerCase() !== form.email.trim().toLowerCase()) {
      setErrors({ email: "Email addresses do not match." });
      return;
    }
    const terms = policy?.documents.find((document) => document.kind === "terms");
    const privacy = policy?.documents.find((document) => document.kind === "privacy");

    try {
      const result = await registerCompany({
        company_name: form.company_name.trim(),
        admin_full_name: form.admin_full_name.trim(),
        email: form.email.trim().toLowerCase(),
        password: form.password,
        ...(terms && privacy ? { consent: { terms_version: terms.version, privacy_version: privacy.version, accepted: true } } : {}),
      });

      setCreated(result);
      setForm((previous) => ({
        ...previous,
        password: "",
        confirmPassword: "",
      }));
    } catch {
      // Authentication errors are handled by AuthContext.
    }
  }

  if (isInitializing) {
    return <V22LoadingScreen label={uiText("Checking your session...")} />;
  }

  if (isAuthenticated) {
    return <Navigate to={defaultAuthenticatedPath(user)} replace />;
  }

  if (created) {
    const initials = created.admin_user.full_name
      .trim()
      .split(/\s+/)
      .slice(0, 2)
      .map((part) => part[0]?.toUpperCase() ?? "")
      .join("");

    return (
      <AriesAuth kind="register">
        <div className="text-center">
          <div className="w-16 h-16 rounded-2xl bg-emerald-50 border border-emerald-200 flex items-center justify-center mx-auto">
            <V22Icon
              name="check"
              size={30}
              strokeWidth={2.4}
              className="text-emerald-700"
            />
          </div>

          <h1 className="mt-5 text-[24px] font-bold tracking-tight text-[#0F172A]">
            {uiText(created.registration_status ? "Finish setting up your company" : "Your company is ready.")}
          </h1>
          <p className="mt-1.5 text-[13.5px] text-[#64748B] leading-relaxed">
            {uiText(created.registration_status
              ? "Sign in to verify your email and set up multi-factor authentication."
              : "Your workspace and administrator account were created successfully. You can now sign in.")}
          </p>

          <div className="mt-6 p-4 rounded-2xl bg-[#F8FAFC] border border-[#E2E8F0] text-start space-y-2.5">
            <div className="flex items-center justify-between gap-3">
              <div className="flex items-center gap-3 min-w-0">
                <div className="w-10 h-10 rounded-full bg-[#2563EB] text-white text-[13px] font-bold flex items-center justify-center shrink-0">
                  {initials || "CO"}
                </div>
                <div className="min-w-0">
                  <div className="text-[14px] font-bold text-[#0F172A] truncate">
                    {created.admin_user.full_name}
                  </div>
                  <div className="text-[12px] text-[#64748B] truncate">
                    {created.admin_user.email}
                  </div>
                </div>
              </div>
              <span className="px-2.5 py-1 rounded-full bg-blue-50 text-[#2563EB] text-[11px] font-semibold shrink-0">
                {uiText("Administrator")}
              </span>
            </div>

            <div className="pt-2.5 border-t border-[#E2E8F0] flex items-center justify-between text-[12px]">
              <span className="text-[#64748B]">{uiText("Company")}</span>
              <strong className="font-semibold text-[#0F172A]">
                {created.company.name}
              </strong>
            </div>
          </div>

          <Link
            to="/login"
            className="mt-6 w-full h-11 rounded-xl bg-[#2563EB] hover:bg-[#1D4ED8] text-white text-[14px] font-semibold shadow-sm inline-flex items-center justify-center gap-2 transition"
          >
            <span>{uiText("Continue to login")}</span>
            <V22Icon name="chevron-right" size={16} />
          </Link>
        </div>
      </AriesAuth>
    );
  }

  if (isLiveWorkspace && !policy && !policyUnavailable) {
    return <V22LoadingScreen label={uiText("Loading registration options...")} />;
  }

  if (isLiveWorkspace && (policyUnavailable || !policy?.enabled)) {
    return (
      <AriesAuth kind="register">
        <h1 className="text-xl font-bold text-[#0F172A]">
          {uiText(policyUnavailable ? "Registration options could not be loaded" : "Registration is currently closed")}
        </h1>
        <div className="mt-4 flex flex-wrap gap-4 text-sm font-semibold text-blue-700">
          {policyUnavailable && <button type="button" onClick={() => {
            setPolicyUnavailable(false);
            setPolicyReload((attempt) => attempt + 1);
          }}>{uiText("Try again")}</button>}
          <Link to="/login">{uiText("Sign in")}</Link>
        </div>
      </AriesAuth>
    );
  }

  const strength = passwordStrength(form.password);
  const confirmEntered = form.confirmPassword.length > 0;
  const passwordsMatch =
    confirmEntered && form.confirmPassword === form.password;

  return (
      <AriesAuth kind="register">
      <div className="mb-5">
        <h1 className="text-[25px] font-bold tracking-tight text-[#0F172A]">
          {uiText("Create your company workspace")}
        </h1>
        <p className="mt-1.5 text-[13.5px] text-[#64748B]">
          {uiText(
            "Set up your company financial automation workspace and its first administrator.",
          )}
        </p>
      </div>

      {error && (
        <div
          className="mb-4 p-3.5 rounded-xl bg-rose-50 border border-rose-200 flex items-start gap-3"
          role="alert"
        >
          <V22Icon
            name="alert"
            size={19}
            className="text-red-700 shrink-0 mt-0.5"
          />
          <span className="text-[12.5px] text-rose-900 leading-relaxed">
            {uiText(error)}
          </span>
        </div>
      )}

      <form onSubmit={onSubmit} noValidate className="space-y-3.5">
        {/* Company Name */}
        <div>
          <label
            htmlFor="reg-company"
            className="block text-[12.5px] font-semibold text-[#0F172A] mb-1"
          >
            {uiText("Company name")}
          </label>
          <div className="relative">
            <V22Icon
              name="building"
              size={17}
              className="text-[#94A3B8] absolute start-3.5 top-1/2 -translate-y-1/2 pointer-events-none"
            />
            <input
              id="reg-company"
              value={form.company_name}
              maxLength={150}
              placeholder={uiText("Your company name")}
              autoComplete="organization"
              aria-invalid={!!errors.company_name}
              onChange={(event) => update("company_name", event.target.value)}
              className={`w-full h-10 ps-10 pe-3.5 rounded-xl border bg-white text-[13.5px] text-[#0F172A] placeholder-[#94A3B8] focus:outline-none focus:border-[#2563EB] focus:ring-4 focus:ring-[#2563EB]/10 transition ${
                errors.company_name ? "border-[#EF4444]" : "border-[#E2E8F0]"
              }`}
            />
          </div>
          {errors.company_name && (
            <p className="mt-1 text-[11.5px] font-medium text-red-700">
              {uiText(errors.company_name)}
            </p>
          )}
        </div>

        {/* Admin Full Name */}
        <div>
          <label
            htmlFor="reg-name"
            className="block text-[12.5px] font-semibold text-[#0F172A] mb-1"
          >
            {uiText("Administrator full name")}
          </label>
          <div className="relative">
            <V22Icon
              name="user"
              size={17}
              className="text-[#94A3B8] absolute start-3.5 top-1/2 -translate-y-1/2 pointer-events-none"
            />
            <input
              id="reg-name"
              value={form.admin_full_name}
              maxLength={150}
              placeholder={uiText("Your full name")}
              autoComplete="name"
              aria-invalid={!!errors.admin_full_name}
              onChange={(event) =>
                update("admin_full_name", event.target.value)
              }
              className={`w-full h-10 ps-10 pe-3.5 rounded-xl border bg-white text-[13.5px] text-[#0F172A] placeholder-[#94A3B8] focus:outline-none focus:border-[#2563EB] focus:ring-4 focus:ring-[#2563EB]/10 transition ${
                errors.admin_full_name ? "border-[#EF4444]" : "border-[#E2E8F0]"
              }`}
            />
          </div>
          {errors.admin_full_name && (
            <p className="mt-1 text-[11.5px] font-medium text-red-700">
              {uiText(errors.admin_full_name)}
            </p>
          )}
        </div>

        {/* Admin Work Email */}
        <div>
          <label
            htmlFor="reg-email"
            className="block text-[12.5px] font-semibold text-[#0F172A] mb-1"
          >
            {uiText("Administrator work email")}
          </label>
          <div className="relative">
            <V22Icon
              name="mail"
              size={17}
              className="text-[#94A3B8] absolute start-3.5 top-1/2 -translate-y-1/2 pointer-events-none"
            />
            <input
              id="reg-email"
              type="email"
              aria-label={uiText("Email address")}
              value={form.email}
              placeholder="admin@company.com"
              autoComplete="email"
              aria-invalid={!!errors.email}
              onChange={(event) => update("email", event.target.value)}
              className={`w-full h-10 ps-10 pe-3.5 rounded-xl border bg-white text-[13.5px] text-[#0F172A] placeholder-[#94A3B8] focus:outline-none focus:border-[#2563EB] focus:ring-4 focus:ring-[#2563EB]/10 transition ${
                errors.email ? "border-[#EF4444]" : "border-[#E2E8F0]"
              }`}
            />
          </div>
          {errors.email && (
            <p className="mt-1 text-[11.5px] font-medium text-red-700">
              {uiText(errors.email)}
            </p>
          )}
        </div>

        {staged && (
          <div>
            <label htmlFor="reg-email-confirm" className="mb-1 block text-[12.5px] font-semibold text-[#0F172A]">
              {uiText("Confirm email address")}
            </label>
            <input id="reg-email-confirm" type="email" autoComplete="off" dir="ltr" required
              value={confirmEmail} onChange={(event) => setConfirmEmail(event.target.value)}
              className="h-10 w-full rounded-xl border border-[#E2E8F0] bg-white px-3.5 text-[13.5px] text-[#0F172A] focus:border-[#2563EB] focus:outline-none focus:ring-4 focus:ring-[#2563EB]/10" />
          </div>
        )}

        {/* Password + V22 Live Strength Meter */}
        <div>
          <label
            htmlFor="reg-password"
            className="block text-[12.5px] font-semibold text-[#0F172A] mb-1"
          >
            {uiText("Password")}
          </label>
          <div className="relative">
            <V22Icon
              name="lock"
              size={17}
              className="text-[#94A3B8] absolute start-3.5 top-1/2 -translate-y-1/2 pointer-events-none"
            />
            <input
              id="reg-password"
              type={showPassword ? "text" : "password"}
              value={form.password}
              maxLength={128}
              placeholder={uiText("Create a strong password")}
              autoComplete="new-password"
              aria-invalid={!!errors.password}
              onChange={(event) => update("password", event.target.value)}
              className={`w-full h-10 ps-10 pe-10 rounded-xl border bg-white text-[13.5px] text-[#0F172A] placeholder-[#94A3B8] focus:outline-none focus:border-[#2563EB] focus:ring-4 focus:ring-[#2563EB]/10 transition ${
                errors.password ? "border-[#EF4444]" : "border-[#E2E8F0]"
              }`}
            />
            <button
              type="button"
              onClick={() => setShowPassword((value) => !value)}
              aria-label={
                showPassword ? uiText("Hide password") : uiText("Show password")
              }
              className="absolute end-3 top-1/2 -translate-y-1/2 p-1 text-[#94A3B8] hover:text-[#475569] rounded-md"
            >
              <V22Icon name={showPassword ? "eye-off" : "eye"} size={17} />
            </button>
          </div>
          {errors.password && (
            <p className="mt-1 text-[11.5px] font-medium text-red-700">
              {uiText(errors.password)}
            </p>
          )}

          {/* V22 Live Password Strength Meter & Checklist */}
          <div className="mt-2.5 p-3 rounded-xl bg-[#F8FAFC] border border-[#E2E8F0]">
            <div className="flex items-center justify-between text-[11.5px] mb-1.5">
              <span className="font-medium text-[#64748B]">
                {tr("Password strength", "قوة كلمة المرور")}
              </span>
              <span className={`font-semibold ${strength.textColor}`}>
                {language === "ar" ? strength.labelAr : strength.label}
              </span>
            </div>
            <div className="h-1.5 w-full bg-[#E2E8F0] rounded-full overflow-hidden">
              <div
                style={{ width: strength.width }}
                className={`h-full rounded-full transition-all duration-200 ${strength.color}`}
              />
            </div>
            <div className="mt-2.5 grid grid-cols-2 gap-x-3 gap-y-1 text-[11.5px] text-[#64748B]">
              {[
                {
                  ok: strength.checks.len,
                  label: tr("12–128 characters", "12–128 حرفاً"),
                },
                {
                  ok: strength.checks.mixed,
                  label: tr("Upper & lowercase", "أحرف كبيرة وصغيرة"),
                },
                {
                  ok: strength.checks.num,
                  label: tr("Number", "رقم"),
                },
                {
                  ok: strength.checks.sym,
                  label: tr("Symbol", "رمز"),
                },
              ].map((item) => (
                <div key={item.label} className="flex items-center gap-1.5">
                  <span
                    className={`w-3.5 h-3.5 rounded-full border flex items-center justify-center text-[9px] font-bold shrink-0 ${
                      item.ok
                        ? "bg-emerald-500 border-emerald-500 text-white"
                        : "border-[#CBD5E1] text-transparent"
                    }`}
                  >
                    ✓
                  </span>
                  <span className={item.ok ? "text-[#0F172A] font-medium" : ""}>
                    {item.label}
                  </span>
                </div>
              ))}
            </div>
          </div>
        </div>

        {/* Confirm Password */}
        <div>
          <div className="flex items-center justify-between mb-1">
            <label
              htmlFor="reg-confirm"
              className="block text-[12.5px] font-semibold text-[#0F172A]"
            >
              {uiText("Confirm password")}
            </label>
            {confirmEntered && (
              <span
                className={`text-[11.5px] font-semibold ${
                  passwordsMatch ? "text-emerald-700" : "text-red-700"
                }`}
              >
                {passwordsMatch
                  ? tr("✓ Matched", "✓ متطابقة")
                  : tr("Does not match", "غير متطابقة")}
              </span>
            )}
          </div>
          <div className="relative">
            <V22Icon
              name="shield"
              size={17}
              className="text-[#94A3B8] absolute start-3.5 top-1/2 -translate-y-1/2 pointer-events-none"
            />
            <input
              id="reg-confirm"
              type={showConfirm ? "text" : "password"}
              value={form.confirmPassword}
              maxLength={128}
              placeholder={uiText("Re-enter your password")}
              autoComplete="new-password"
              aria-invalid={!!errors.confirmPassword}
              onChange={(event) =>
                update("confirmPassword", event.target.value)
              }
              className={`w-full h-10 ps-10 pe-10 rounded-xl border bg-white text-[13.5px] text-[#0F172A] placeholder-[#94A3B8] focus:outline-none focus:border-[#2563EB] focus:ring-4 focus:ring-[#2563EB]/10 transition ${
                errors.confirmPassword ? "border-[#EF4444]" : "border-[#E2E8F0]"
              }`}
            />
            <button
              type="button"
              onClick={() => setShowConfirm((v) => !v)}
              aria-label={
                showConfirm
                  ? tr("Hide confirm password", "إخفاء تأكيد كلمة المرور")
                  : tr("Show confirm password", "إظهار تأكيد كلمة المرور")
              }
              className="absolute end-3 top-1/2 -translate-y-1/2 p-1 text-[#94A3B8] hover:text-[#475569] rounded-md"
            >
              <V22Icon name={showConfirm ? "eye-off" : "eye"} size={17} />
            </button>
          </div>
          {errors.confirmPassword && (
            <p className="mt-1 text-[11.5px] font-medium text-red-700">
              {uiText(errors.confirmPassword)}
            </p>
          )}
        </div>

        {/* Policy Consent */}
        <div className="pt-1 space-y-1.5">
          {staged && policy.documents.map((document) => (
            <V22Accordion key={document.kind} title={document.kind === "terms" ? t("terms") : t("privacy")} subtitle={document.version}>
              <p className="whitespace-pre-wrap text-sm leading-relaxed text-[var(--df-text)]" dir="auto">{document.content}</p>
            </V22Accordion>
          ))}
          <label className="flex items-start gap-2.5 text-[12px] text-[#475569] leading-relaxed cursor-pointer">
            <input
              type="checkbox"
              checked={acceptedPolicies}
              onChange={(event) => {
                setAcceptedPolicies(event.target.checked);
                setPolicyError(false);
              }}
              aria-invalid={policyError}
              aria-describedby={staged ? undefined : "policy-note"}
              required
              className="mt-0.5 w-4 h-4 rounded accent-[#2563EB] shrink-0"
            />
            <span>
              {t("acceptPolicies")}{" "}
              <Link
                to="/terms"
                target="_blank"
                rel="noopener noreferrer"
                className="font-semibold text-[#2563EB] hover:underline"
              >
                {t("terms")}
              </Link>{" "}
              ·{" "}
              <Link
                to="/privacy"
                target="_blank"
                rel="noopener noreferrer"
                className="font-semibold text-[#2563EB] hover:underline"
              >
                {t("privacy")}
              </Link>
            </span>
          </label>
          {!staged && <p id="policy-note" className="text-[11px] text-[var(--df-muted)] leading-snug">
            {t("policyNotPersisted")}
          </p>}
          {policyError && (
            <p
              className="text-[11.5px] font-medium text-red-700"
              role="alert"
            >
              {language === "ar"
                ? "يجب الموافقة على الشروط وسياسة الخصوصية."
                : "You must accept the terms and privacy policy."}
            </p>
          )}
        </div>

        <button
          id="reg-submit-btn"
          type="submit"
          disabled={isLoading || isInitializing}
          className="mt-1 w-full h-11 rounded-xl bg-[#2563EB] hover:bg-[#1D4ED8] text-white text-[14px] font-semibold shadow-sm flex items-center justify-center gap-2 transition focus:outline-none focus:ring-4 focus:ring-[#2563EB]/25 disabled:opacity-75 disabled:cursor-not-allowed"
        >
          <span>
            {isLoading
              ? language === "ar"
                ? "جارٍ إنشاء الشركة..."
                : "Creating company..."
              : language === "ar"
                ? "إنشاء حساب الشركة"
                : "Create Company Account"}
          </span>
        </button>
      </form>

      <div className="mt-5 pt-5 border-t border-[#E2E8F0] text-center">
        <p className="text-[13.5px] text-[#64748B]">
          {uiText("Already have an account?")}{" "}
          <Link
            to="/login"
            className="font-semibold text-[#2563EB] hover:text-[#1D4ED8] hover:underline ms-1"
          >
            {uiText("Sign in")}
          </Link>
        </p>
      </div>
    </AriesAuth>
  );
}
