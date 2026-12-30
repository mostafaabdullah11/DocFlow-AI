import { useState } from "react";
import type { ClipboardEvent, FormEvent } from "react";
import { Link, Navigate, useLocation } from "react-router-dom";
import {
  AuthenticatorDownload,
  canRenderEnrollment,
  EnrollmentQR,
  GoogleAuthenticatorMark,
} from "../components/auth/AuthenticatorQR";

import { useAuth } from "../context/AuthContext";
import { useLanguage, useUiText } from "../context/LanguageContext";
import {
  defaultAuthenticatedPath,
  isEmailVerificationChallenge,
  isMFAChallenge,
  isPlatformUser,
} from "../types/auth";
import type { MFAChallengeResponse, LoginResponse, User } from "../types/auth";
import AriesAuth from "../components/layout/AriesAuth";
import { SESSION_EXPIRED_MESSAGE } from "../services/api";
import { verifySignInEmail } from "../services/authService";
import { downloadBlob, errorMessage } from "../services/workspaceService";
import { V22Accordion } from "../components/ui/Accordion";
import { V22Icon } from "../components/ui/V22Icons";
import { V22LoadingScreen, V22Modal } from "../components/ui/Modal";

type Challenge = MFAChallengeResponse & {
  enrollment_required?: boolean;
  secret?: string;
  otpauth_uri?: string;
};

type VerifiedLogin = LoginResponse & {
  recovery_codes?: string[];
};

type Stage = "credentials" | "email" | "mfa" | "temporary";

function destination(state: unknown, user: User | null): string {
  const fallback = defaultAuthenticatedPath(user);
  const platform = isPlatformUser(user);

  if (
    state &&
    typeof state === "object" &&
    "from" in state &&
    typeof state.from === "string"
  ) {
    const from = state.from;
    if (
      from.startsWith("/") &&
      !from.startsWith("//") &&
      !from.includes("\\") &&
      !from.startsWith("/login") &&
      !from.startsWith("/register")
    ) {
      const targetIsPlatform = from === "/platform" || from.startsWith("/platform/");
      if (platform === targetIsPlatform) {
        return from;
      }
    }
  }
  return fallback;
}

function MFAEnrollment({
  challenge,
  email,
}: {
  challenge: Challenge;
  email: string;
}) {
  const uiText = useUiText();
  const { language } = useLanguage();
  const tr = (en: string, ar: string) => (language === "ar" ? ar : en);
  const [copiedKey, setCopiedKey] = useState(false);

  const uri = challenge.otpauth_uri;
  const hasQR = canRenderEnrollment(uri);

  async function copySetupKey() {
    if (!challenge.secret) return;
    try {
      await navigator.clipboard.writeText(challenge.secret);
      setCopiedKey(true);
      window.setTimeout(() => setCopiedKey(false), 2000);
    } catch {
      setCopiedKey(false);
    }
  }

  return (
    <div className="space-y-3.5">
      {/* ACCOUNT-ENROLLMENT QR & CONCISE SETUP */}
      <section className="p-5 rounded-2xl bg-[#F8FAFC] border border-[#E2E8F0] space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2.5 text-[14px] font-bold text-[#0F172A]">
            <GoogleAuthenticatorMark size={20} />
            <span>
              {tr(
                "Link your DocFlow AI account",
                "ربط حسابك في DocFlow AI",
              )}
            </span>
          </div>

          <span className="min-w-0 text-[12px] font-medium text-[#64748B]">
            <bdi dir="ltr" className="break-all">{email}</bdi>
          </span>
        </div>

        {hasQR && (
          <div className="flex flex-col items-center gap-5">
            <EnrollmentQR uri={uri} />

            <div className="space-y-2.5 text-[13px] text-[#334155] min-w-0 flex-1">
              <p className="leading-relaxed">
                {tr(
                  "Open Google Authenticator on your phone, tap the + button, choose Scan a QR code, and point your camera at this code.",
                  "افتح تطبيق Google Authenticator على هاتفك، واضغط على زر +، واختر مسح رمز QR ثم وجّه الكاميرا نحو هذا الرمز.",
                )}
              </p>
              <p className="text-[12px] text-[#64748B] leading-relaxed">
                {tr(
                  "Once added, enter the 6-digit verification code displayed in the app below.",
                  "بعد إضافة الحساب، أدخل رمز التحقق المكوّن من 6 أرقام الظاهر في التطبيق أدناه.",
                )}
              </p>
              <div className="rounded-xl bg-white border border-[#E2E8F0] px-3 py-2 text-[12px] text-[#475569]">
                <span>{uiText("Account: ")}</span>{" "}
                <strong dir="ltr" className="text-[#0F172A] break-all">
                  {email}
                </strong>
              </div>
            </div>
          </div>
        )}

        {!hasQR && (
          <div className="rounded-xl bg-white border border-[#E2E8F0] px-3 py-2 text-[12.5px] text-[#475569]">
            <span>{uiText("Account: ")}</span>{" "}
            <strong dir="ltr" className="text-[#0F172A] break-all">
              {email}
            </strong>
          </div>
        )}

        {challenge.secret && (
          <V22Accordion
            defaultOpen={!hasQR}
            variant="subtle"
            title={tr(
              "Can't scan? Use a setup key",
              "لا تستطيع المسح؟ استخدم مفتاح الإعداد",
            )}
          >
            <div className="space-y-2 pt-1">
              <label
                htmlFor="mfa-secret"
                className="block text-[12px] font-semibold text-[#0F172A]"
              >
                {uiText("Authenticator setup key")}
              </label>
              <div className="flex items-center gap-2">
                <input
                  id="mfa-secret"
                  readOnly
                  dir="ltr"
                  value={challenge.secret}
                  className="flex-1 min-w-0 h-10 px-3 rounded-xl border border-[#E2E8F0] bg-white font-mono text-[12.5px] text-[#0F172A]"
                />
                <button
                  type="button"
                  onClick={() => void copySetupKey()}
                  className="h-10 px-3 rounded-xl border border-[#E2E8F0] bg-white hover:bg-[#F8FAFC] text-[12px] font-semibold text-[#334155] inline-flex items-center gap-1.5 shrink-0 transition"
                >
                  <V22Icon name="copy" size={14} />
                  <span>
                    {copiedKey
                      ? tr("Copied", "تم النسخ")
                      : tr("Copy key", "نسخ المفتاح")}
                  </span>
                </button>
              </div>
            </div>
          </V22Accordion>
        )}

        {!hasQR && !challenge.secret && (
          <p role="alert" className="text-[12px] font-medium text-red-700">
            {tr(
              "Setup data is unavailable. Return to sign in and try again.",
              "بيانات الإعداد غير متاحة. ارجع لتسجيل الدخول وحاول مرة أخرى.",
            )}
          </p>
        )}

        <p className="text-[11.5px] text-[#64748B] flex items-center gap-1.5">
          <V22Icon name="clock" size={13} className="text-[#94A3B8] shrink-0" />
          <span>
            {uiText(
              "The setup expires after five minutes. Never share this key.",
            )}
          </span>
        </p>
      </section>

      <AuthenticatorDownload />
    </div>
  );
}

export function SixDigitCodeInput({
  id,
  value,
  disabled = false,
  onChange,
}: {
  id: string;
  value: string;
  disabled?: boolean;
  onChange: (digits: string) => void;
}) {
  const [focused, setFocused] = useState(false);

  function handlePaste(event: ClipboardEvent<HTMLInputElement>) {
    const pasted = event.clipboardData.getData("text");
    const digits = pasted.replace(/\D/g, "").slice(0, 6);
    if (digits) {
      event.preventDefault();
      onChange(digits);
    }
  }

  const activeIndex = Math.min(value.length, 5);

  return (
    <div className="relative">
      <div
        dir="ltr"
        aria-hidden="true"
        className="grid grid-cols-6 gap-2 sm:gap-2.5 pointer-events-none"
      >
        {[0, 1, 2, 3, 4, 5].map((slot) => {
          const char = value[slot] ?? "";
          const isCurrent = focused && slot === activeIndex;
          const isFilled = char !== "";
          return (
            <div
              key={slot}
              data-active={isCurrent ? "true" : "false"}
              data-filled={isFilled ? "true" : "false"}
              className="df-otp-slot h-12 sm:h-13 rounded-xl flex items-center justify-center font-mono text-[19px] font-bold transition-all"
            >
              {char || (isCurrent ? "" : "·")}
            </div>
          );
        })}
      </div>

      <input
        id={id}
        type="text"
        dir="ltr"
        disabled={disabled}
        autoComplete="one-time-code"
        inputMode="numeric"
        maxLength={6}
        value={value}
        onFocus={() => setFocused(true)}
        onBlur={() => setFocused(false)}
        onPaste={handlePaste}
        onChange={(event) => {
          onChange(event.target.value.replace(/\D/g, "").slice(0, 6));
        }}
        className="absolute inset-0 w-full h-full opacity-0 cursor-text z-10 font-mono"
      />
    </div>
  );
}

export default function LoginPage() {
  const uiText = useUiText();
  const { language } = useLanguage();
  const tr = (en: string, ar: string) => (language === "ar" ? ar : en);

  const {
    user,
    login,
    verifyMFALogin,
    completeTemporaryPassword,
    isLoading,
    isInitializing,
    isAuthenticated,
    error,
    clearError,
  } = useAuth();

  const location = useLocation();

  const [stage, setStage] = useState<Stage>("credentials");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [visible, setVisible] = useState(false);
  const [forgotOpen, setForgotOpen] = useState(false);

  const [challenge, setChallenge] = useState<Challenge | null>(null);
  const [emailChallenge, setEmailChallenge] = useState("");
  const [verifyingEmail, setVerifyingEmail] = useState(false);
  const [code, setCode] = useState("");
  const [useRecovery, setUseRecovery] = useState(false);

  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");

  const [recoveryCodes, setRecoveryCodes] = useState<string[]>([]);
  const [savedCodes, setSavedCodes] = useState(false);

  const [localError, setLocalError] = useState("");
  const [notice, setNotice] = useState("");

  const [errors, setErrors] = useState<{
    email?: string;
    password?: string;
  }>({});

  function resetChallenge() {
    setChallenge(null);
    setEmailChallenge("");
    setCode("");
    setUseRecovery(false);
    setStage("credentials");
    setPassword("");
    setLocalError("");
    clearError();
  }

  async function submitCredentials() {
    const next: typeof errors = {};

    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim())) {
      next.email = "Enter a valid email address.";
    }

    if (!password) {
      next.password = "Password is required.";
    }

    setErrors(next);

    if (Object.keys(next).length) return;

    try {
      const result = await login({
        email: email.trim().toLowerCase(),
        password,
      });

      if (result && isEmailVerificationChallenge(result)) {
        setEmailChallenge(result.challenge_token);
        setStage("email");
        setCode("");
        setPassword("");
      } else if (result && isMFAChallenge(result)) {
        setChallenge(result as Challenge);
        setStage("mfa");
        setCode("");
        setPassword("");
      }
    } catch (reason) {
      const text = reason instanceof Error ? reason.message : "";
      if (text.toLowerCase().includes("password change required")) {
        setStage("temporary");
        clearError();
      }
    }
  }

  async function submitEmailVerification() {
    if (!emailChallenge || !/^\d{6}$/.test(code)) {
      setLocalError("Enter the six-digit verification code.");
      return;
    }
    setVerifyingEmail(true);
    try {
      setChallenge(await verifySignInEmail(emailChallenge, code));
      setEmailChallenge("");
      setCode("");
      setStage("mfa");
    } catch (reason) {
      setCode("");
      setLocalError(errorMessage(reason));
    } finally {
      setVerifyingEmail(false);
    }
  }

  async function submitMFA() {
    if (!challenge || !verifyMFALogin) return;

    const entered = code.trim();
    const valid = useRecovery
      ? /^[a-fA-F0-9]{32}$/.test(entered)
      : /^\d{6}$/.test(entered);

    if (!valid) {
      setLocalError(
        useRecovery
          ? "Enter a valid recovery code."
          : "Enter the six-digit verification code.",
      );
      return;
    }

    try {
      const result = (await verifyMFALogin({
        challenge_token: challenge.challenge_token,
        code: entered,
        ...(challenge.account_scope === "platform" ? { email: email.trim().toLowerCase() } : {}),
      })) as VerifiedLogin;

      setChallenge(null);
      setCode("");

      if (result.recovery_codes?.length) {
        setRecoveryCodes(result.recovery_codes);
        setSavedCodes(false);
      }
    } catch {
      setCode("");
    }
  }

  async function submitTemporaryPassword() {
    if (!completeTemporaryPassword) {
      setLocalError("Password completion is unavailable.");
      return;
    }

    if (newPassword.length < 12) {
      setLocalError("Use at least 12 characters.");
      return;
    }

    if (newPassword !== confirmPassword) {
      setLocalError("Passwords do not match.");
      return;
    }

    if (
      newPassword === password ||
      newPassword.toLowerCase() === email.trim().toLowerCase()
    ) {
      setLocalError("Choose a new, unique password.");
      return;
    }

    try {
      await completeTemporaryPassword({
        email: email.trim().toLowerCase(),
        temporary_password: password,
        new_password: newPassword,
      });

      setPassword("");
      setNewPassword("");
      setConfirmPassword("");
      setStage("credentials");
      setNotice("Password updated. Sign in with your new password.");
    } catch {
      // AuthContext displays server errors.
    }
  }

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (isLoading || isInitializing || verifyingEmail) return;

    setLocalError("");
    setNotice("");

    if (stage === "mfa") {
      await submitMFA();
    } else if (stage === "email") {
      await submitEmailVerification();
    } else if (stage === "temporary") {
      await submitTemporaryPassword();
    } else {
      await submitCredentials();
    }
  }

  if (isInitializing) {
    return <V22LoadingScreen label={uiText("Checking your session...")} />;
  }

  if (recoveryCodes.length > 0) {
    return (
      <AriesAuth kind="login" wide>
        <div className="mb-5">
          <div className="w-12 h-12 rounded-2xl bg-[#EFF6FF] border border-blue-200 text-[#2563EB] flex items-center justify-center mb-4">
            <V22Icon name="shield" size={24} />
          </div>
          <h1 className="text-[24px] font-bold tracking-tight text-[#0F172A]">
            {uiText("Save your recovery codes")}
          </h1>
          <p className="mt-1.5 text-[13.5px] text-[#64748B] leading-relaxed">
            {uiText(
              "Each code can be used once if you lose access to your authenticator. Store them securely.",
            )}
          </p>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 my-4 p-4 rounded-2xl bg-[#F8FAFC] border border-[#E2E8F0]">
          {recoveryCodes.map((item) => (
            <code
              key={item}
              dir="ltr"
              className="px-3 py-2 rounded-lg bg-white border border-[#E2E8F0] font-mono text-[12px] font-semibold text-[#0F172A] break-all text-center"
            >
              {item}
            </code>
          ))}
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
          <button
            type="button"
            className="h-10 px-3.5 rounded-xl border border-[#E2E8F0] bg-white hover:bg-[#F8FAFC] text-[13px] font-semibold text-[#334155] inline-flex items-center justify-center gap-2 transition"
            onClick={async () => {
              try {
                await navigator.clipboard.writeText(recoveryCodes.join("\n"));
                setNotice("Recovery codes copied.");
              } catch {
                setNotice("Copy the codes manually.");
              }
            }}
          >
            <V22Icon name="copy" size={15} />
            <span>{uiText("Copy recovery codes")}</span>
          </button>

          <button
            type="button"
            className="h-10 px-3.5 rounded-xl border border-[#E2E8F0] bg-white hover:bg-[#F8FAFC] text-[13px] font-semibold text-[#334155] inline-flex items-center justify-center gap-2 transition"
            onClick={() =>
              downloadBlob(
                new Blob([recoveryCodes.join("\n")], { type: "text/plain" }),
                "docflow-recovery-codes.txt",
              )
            }
          >
            <V22Icon name="download" size={15} />
            <span>{uiText("Download recovery codes")}</span>
          </button>
        </div>

        {notice && (
          <p
            role="status"
            className="mt-3 p-2.5 rounded-xl bg-emerald-50 border border-emerald-200 text-[12.5px] font-medium text-emerald-800"
          >
            {uiText(notice)}
          </p>
        )}

        <label className="mt-4 p-3.5 rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] flex items-center gap-2.5 text-[13px] font-medium text-[#334155] cursor-pointer">
          <input
            type="checkbox"
            checked={savedCodes}
            onChange={(event) => setSavedCodes(event.target.checked)}
            className="w-4 h-4 rounded accent-[#2563EB]"
          />
          <span>{uiText("I saved my recovery codes securely.")}</span>
        </label>

        <button
          type="button"
          disabled={!savedCodes}
          className="mt-5 w-full h-11 rounded-xl bg-[#2563EB] hover:bg-[#1D4ED8] text-white text-[14px] font-semibold shadow-sm transition disabled:opacity-60 disabled:cursor-not-allowed"
          onClick={() => {
            setRecoveryCodes([]);
            setNotice("");
          }}
        >
          {uiText("Continue to workspace")}
        </button>
      </AriesAuth>
    );
  }

  if (isAuthenticated) {
    return <Navigate to={destination(location.state, user)} replace />;
  }

  const activeError = localError || error;
  const isSessionExpired = activeError === SESSION_EXPIRED_MESSAGE;
  const isMfaEnrollment =
    stage === "mfa" && Boolean(challenge?.enrollment_required);

  return (
    <AriesAuth kind="login" wide={isMfaEnrollment}>
      <div className="mb-6">
        <h1 className="text-[26px] font-bold tracking-tight text-[#0F172A]">
          {stage === "mfa"
            ? uiText(
                challenge?.enrollment_required
                  ? "Set up two-factor authentication"
                  : "Two-factor authentication",
              )
            : stage === "email"
              ? uiText("Verify your email")
              : stage === "temporary"
              ? uiText("Create a new password")
              : uiText("Sign in to DocFlow AI")}
        </h1>
        <p className="mt-1.5 text-[14px] text-[#64748B]">
          {stage === "mfa"
            ? challenge?.enrollment_required
              ? tr(
                  "Protect your company workspace with Google Authenticator or any TOTP-compatible app.",
                  "احمِ مساحة عمل شركتك باستخدام Google Authenticator أو أي تطبيق مصادقة متوافق.",
                )
              : uiText("Verify your identity to access the workspace.")
            : stage === "email"
              ? <>{uiText("Enter the code sent to your email.")} <bdi>{email.trim()}</bdi></>
              : stage === "temporary"
              ? uiText("Replace your temporary password before continuing.")
              : uiText("Access your company financial automation workspace.")}
        </p>
      </div>

      {activeError && isSessionExpired && (
        <div
          id="login-session-banner"
          className="mb-5 p-3.5 rounded-xl bg-amber-50 border border-amber-200 flex items-start gap-3"
          role="alert"
        >
          <V22Icon
            name="clock"
            size={20}
            className="text-amber-600 shrink-0 mt-0.5"
          />
          <div className="text-[12.5px] text-amber-900 leading-relaxed">
            <span className="font-semibold">
              {tr("Session expired:", "انتهت الجلسة:")}{" "}
            </span>
            {uiText(activeError)}
          </div>
        </div>
      )}

      {activeError && !isSessionExpired && (
        <div
          id="login-error-banner"
          className="mb-5 p-3.5 rounded-xl bg-rose-50 border border-rose-200 flex items-start gap-3"
          role="alert"
        >
          <V22Icon
            name="alert"
            size={20}
            className="text-red-700 shrink-0 mt-0.5"
          />
          <div className="text-[12.5px] text-rose-900 leading-relaxed">
            {uiText(activeError)}
          </div>
        </div>
      )}

      {notice && (
        <p
          role="status"
          className="mb-5 p-3.5 rounded-xl bg-emerald-50 border border-emerald-200 text-[12.5px] font-medium text-emerald-800"
        >
          {uiText(notice)}
        </p>
      )}

      <form onSubmit={onSubmit} noValidate className="space-y-4">
        {stage === "credentials" && (
          <>
            <div>
              <label
                htmlFor="login-email"
                className="block text-[13px] font-semibold text-[#0F172A] mb-1.5"
              >
                {uiText("Work email address")}
              </label>
              <div className="relative">
                <V22Icon
                  name="mail"
                  size={18}
                  className="text-[#94A3B8] absolute start-3.5 top-1/2 -translate-y-1/2 pointer-events-none"
                />
                <input
                  id="login-email"
                  type="email"
                  aria-label={uiText("Email address")}
                  placeholder="name@company.com"
                  autoComplete="username"
                  value={email}
                  aria-invalid={!!errors.email}
                  onChange={(event) => {
                    setEmail(event.target.value);
                    setErrors((previous) => ({
                      ...previous,
                      email: undefined,
                    }));
                    clearError();
                  }}
                  className={`w-full h-11 ps-10 pe-3.5 rounded-xl border bg-white text-[14px] text-[#0F172A] placeholder-[#94A3B8] focus:outline-none focus:border-[#2563EB] focus:ring-4 focus:ring-[#2563EB]/10 transition ${
                    errors.email ? "border-[#EF4444]" : "border-[#E2E8F0]"
                  }`}
                />
              </div>
              {errors.email && (
                <p className="mt-1.5 text-[12px] font-medium text-red-700">
                  {uiText(errors.email)}
                </p>
              )}
            </div>

            <div>
              <div className="flex items-center justify-between mb-1.5">
                <label
                  htmlFor="login-password"
                  className="block text-[13px] font-semibold text-[#0F172A]"
                >
                  {uiText("Password")}
                </label>
                <button
                  type="button"
                  onClick={() => setForgotOpen(true)}
                  className="text-[12.5px] font-semibold text-[#2563EB] hover:text-[#1D4ED8] hover:underline focus:outline-none"
                >
                  {tr("Forgot password?", "نسيت كلمة المرور؟")}
                </button>
              </div>

              <div className="relative">
                <V22Icon
                  name="lock"
                  size={18}
                  className="text-[#94A3B8] absolute start-3.5 top-1/2 -translate-y-1/2 pointer-events-none"
                />
                <input
                  id="login-password"
                  type={visible ? "text" : "password"}
                  autoComplete="current-password"
                  placeholder={uiText("Enter your password")}
                  value={password}
                  aria-invalid={!!errors.password}
                  onChange={(event) => {
                    setPassword(event.target.value);
                    setErrors((previous) => ({
                      ...previous,
                      password: undefined,
                    }));
                    clearError();
                  }}
                  className={`w-full h-11 ps-10 pe-11 rounded-xl border bg-white text-[14px] text-[#0F172A] placeholder-[#94A3B8] focus:outline-none focus:border-[#2563EB] focus:ring-4 focus:ring-[#2563EB]/10 transition ${
                    errors.password ? "border-[#EF4444]" : "border-[#E2E8F0]"
                  }`}
                />
                <button
                  type="button"
                  aria-label={uiText(
                    visible ? "Hide password" : "Show password",
                  )}
                  onClick={() => setVisible((v) => !v)}
                  className="absolute end-3 top-1/2 -translate-y-1/2 p-1 text-[#94A3B8] hover:text-[#475569] rounded-md focus:outline-none"
                >
                  <V22Icon name={visible ? "eye-off" : "eye"} size={18} />
                </button>
              </div>
              {errors.password && (
                <p className="mt-1.5 text-[12px] font-medium text-red-700">
                  {uiText(errors.password)}
                </p>
              )}
            </div>
          </>
        )}

        {stage === "email" && <div className="space-y-2">
          <label htmlFor="login-email-code" className="block text-sm font-semibold">{uiText("Email verification code")}</label>
          <SixDigitCodeInput id="login-email-code" value={code} disabled={verifyingEmail} onChange={setCode} />
        </div>}

        {stage === "mfa" && challenge && (
          <>
            {challenge.enrollment_required ? (
              <MFAEnrollment
                challenge={challenge}
                email={email.trim().toLowerCase()}
              />
            ) : (
              <div className="p-3.5 rounded-xl bg-[#F8FAFC] border border-[#E2E8F0] flex items-center justify-between gap-3 text-[13px] text-[#475569]">
                <div>
                  <span>{uiText("Account: ")}</span>{" "}
                  <strong dir="ltr" className="text-[#0F172A] break-all">
                    {email.trim().toLowerCase()}
                  </strong>
                </div>
                <span className="px-2 py-0.5 rounded-md bg-white border border-[#E2E8F0] text-[11px] font-semibold text-[#64748B]">
                  {uiText("6-digit TOTP")}
                </span>
              </div>
            )}

            <div className="space-y-2">
              <div className="flex items-center justify-between gap-2">
                <label
                  htmlFor="login-mfa-code"
                  className="block text-[13px] font-semibold text-[#0F172A]"
                >
                  {uiText(useRecovery ? "Recovery code" : "Verification code")}
                </label>

                {!useRecovery && (
                  <div className="flex items-center gap-2 text-[11.5px] text-[#64748B]">
                    <span className="tabular-nums">{code.length}/6</span>
                    {code.length > 0 && (
                      <button
                        type="button"
                        onClick={() => {
                          setCode("");
                          setLocalError("");
                        }}
                        className="font-semibold text-[#2563EB] hover:underline"
                      >
                        {tr("Clear", "مسح")}
                      </button>
                    )}
                  </div>
                )}
              </div>

              {useRecovery ? (
                <input
                  id="login-mfa-code"
                  type="text"
                  dir="ltr"
                  autoComplete="off"
                  maxLength={32}
                  value={code}
                  placeholder={uiText("Enter a recovery code")}
                  onPaste={(event) => {
                    const pasted = event.clipboardData
                      .getData("text")
                      .replace(/[^a-fA-F0-9]/g, "")
                      .slice(0, 32);
                    if (pasted) {
                      event.preventDefault();
                      setCode(pasted);
                      setLocalError("");
                      clearError();
                    }
                  }}
                  onChange={(event) => {
                    setCode(event.target.value.trim());
                    setLocalError("");
                    clearError();
                  }}
                  className="w-full h-11 px-3.5 rounded-xl border border-[#E2E8F0] bg-white text-[14px] font-mono tracking-wider text-[#0F172A] placeholder-[#94A3B8] focus:outline-none focus:border-[#2563EB] focus:ring-4 focus:ring-[#2563EB]/10 transition"
                />
              ) : (
                <>
                  <SixDigitCodeInput
                    id="login-mfa-code"
                    value={code}
                    disabled={isLoading}
                    onChange={(digits) => {
                      setCode(digits);
                      setLocalError("");
                      clearError();
                    }}
                  />
                  <p className="text-[11.5px] text-[#64748B]">
                    {tr(
                      "Enter or paste the 6-digit code from Google Authenticator.",
                      "أدخل أو الصق الرمز المكوّن من 6 أرقام من تطبيق Google Authenticator.",
                    )}
                  </p>
                </>
              )}
            </div>

            {!challenge.enrollment_required && challenge.recovery_allowed !== false && (
              <button
                type="button"
                disabled={isLoading}
                onClick={() => {
                  setUseRecovery((v) => !v);
                  setCode("");
                  setLocalError("");
                  clearError();
                }}
                className="w-full h-10 rounded-xl border border-[#E2E8F0] bg-white hover:bg-[#F8FAFC] text-[13px] font-semibold text-[#334155] transition"
              >
                {uiText(
                  useRecovery
                    ? "Use authenticator code"
                    : "Use a recovery code",
                )}
              </button>
            )}
          </>
        )}

        {stage === "temporary" && (
          <>
            <div>
              <label
                htmlFor="new-password"
                className="block text-[13px] font-semibold text-[#0F172A] mb-1.5"
              >
                {uiText("New password")}
              </label>
              <div className="relative">
                <V22Icon
                  name="lock"
                  size={18}
                  className="text-[#94A3B8] absolute start-3.5 top-1/2 -translate-y-1/2 pointer-events-none"
                />
                <input
                  id="new-password"
                  type="password"
                  autoComplete="new-password"
                  minLength={12}
                  maxLength={128}
                  placeholder={tr(
                    "At least 12 characters",
                    "12 حرفاً على الأقل",
                  )}
                  value={newPassword}
                  onChange={(event) => setNewPassword(event.target.value)}
                  className="w-full h-11 ps-10 pe-3.5 rounded-xl border border-[#E2E8F0] bg-white text-[14px] text-[#0F172A] focus:outline-none focus:border-[#2563EB] focus:ring-4 focus:ring-[#2563EB]/10 transition"
                />
              </div>
            </div>

            <div>
              <label
                htmlFor="confirm-new-password"
                className="block text-[13px] font-semibold text-[#0F172A] mb-1.5"
              >
                {uiText("Confirm new password")}
              </label>
              <div className="relative">
                <V22Icon
                  name="shield"
                  size={18}
                  className="text-[#94A3B8] absolute start-3.5 top-1/2 -translate-y-1/2 pointer-events-none"
                />
                <input
                  id="confirm-new-password"
                  type="password"
                  autoComplete="new-password"
                  placeholder={tr(
                    "Re-enter new password",
                    "أعد إدخال كلمة المرور الجديدة",
                  )}
                  value={confirmPassword}
                  onChange={(event) => setConfirmPassword(event.target.value)}
                  className="w-full h-11 ps-10 pe-3.5 rounded-xl border border-[#E2E8F0] bg-white text-[14px] text-[#0F172A] focus:outline-none focus:border-[#2563EB] focus:ring-4 focus:ring-[#2563EB]/10 transition"
                />
              </div>
            </div>
          </>
        )}

        <button
          id="login-submit-btn"
          type="submit"
          disabled={isLoading || verifyingEmail}
          className="w-full h-11 rounded-xl bg-[#2563EB] hover:bg-[#1D4ED8] text-white text-[14px] font-semibold shadow-sm flex items-center justify-center gap-2 transition focus:outline-none focus:ring-4 focus:ring-[#2563EB]/25 disabled:opacity-75 disabled:cursor-not-allowed"
        >
          <span>
            {isLoading || verifyingEmail
              ? uiText("Signing in...")
              : stage === "mfa"
                ? uiText("Verify and sign in")
                : stage === "email"
                  ? uiText("Verify email")
                  : stage === "temporary"
                  ? uiText("Update password")
                  : uiText("Sign In")}
          </span>
        </button>

        {stage !== "credentials" && (
          <button
            type="button"
            disabled={isLoading || verifyingEmail}
            onClick={resetChallenge}
            className="w-full h-10 rounded-xl border border-[#E2E8F0] bg-white hover:bg-[#F8FAFC] text-[13px] font-semibold text-[#475569] transition"
          >
            {uiText("Back to sign in")}
          </button>
        )}
      </form>

      {stage === "credentials" && (
        <>
          <p className="mt-4 text-center text-[12px] text-[#64748B]">
            {tr("By signing in, you agree to our ", "بتسجيل الدخول، فإنك توافق على ")}
            <Link
              to="/terms"
              className="font-semibold text-[#2563EB] hover:underline"
            >
              {tr("Terms of Service", "شروط الخدمة")}
            </Link>
            {tr(" and ", " و")}
            <Link
              to="/privacy"
              className="font-semibold text-[#2563EB] hover:underline"
            >
              {tr("Privacy Policy", "سياسة الخصوصية")}
            </Link>
            .
          </p>

          <div className="mt-6 pt-6 border-t border-[#E2E8F0] text-center">
            <p className="text-[13.5px] text-[#64748B]">
              {uiText("New to DocFlow AI?")}{" "}
              <Link
                to="/register"
                className="font-semibold text-[#2563EB] hover:text-[#1D4ED8] hover:underline ms-1"
              >
                {uiText("Create company account")}
              </Link>
            </p>
          </div>
        </>
      )}

      <V22Modal
        open={forgotOpen}
        title={tr("Reset your password", "إعادة تعيين كلمة المرور")}
        subtitle={tr(
          "Self-service email password reset is not enabled on this server. Contact your company administrator or owner to issue a one-time temporary password.",
          "إعادة تعيين كلمة المرور عبر البريد غير مفعلة حالياً. تواصل مع مسؤول شركتك لإصدار كلمة مرور مؤقتة.",
        )}
        maxWidthClass="max-w-[400px]"
        onClose={() => setForgotOpen(false)}
      >
        <div className="flex justify-end pt-2">
          <button
            type="button"
            onClick={() => setForgotOpen(false)}
            className="px-4 py-2 rounded-xl bg-[#2563EB] hover:bg-[#1D4ED8] text-white text-[13px] font-semibold transition"
          >
            {tr("Back to Sign In", "العودة لتسجيل الدخول")}
          </button>
        </div>
      </V22Modal>
    </AriesAuth>
  );
}
