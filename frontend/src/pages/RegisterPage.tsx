import { useUiText } from "../context/LanguageContext";
import { useState } from "react";
import type { FormEvent } from "react";

import { Link, Navigate } from "react-router-dom";

import { useAuth } from "../context/AuthContext";
import type { RegisterCompanyResponse } from "../types/auth";

import AriesAuth from "../components/layout/AriesAuth";
import AriesIcon from "../components/common/AriesIcon";
import { useLanguage } from "../context/LanguageContext";

type RegistrationForm = {
  company_name: string;
  admin_full_name: string;
  email: string;
  password: string;
  confirmPassword: string;
};

type Errors = Partial<
  Record<keyof RegistrationForm, string>
>;

const empty: RegistrationForm = {
  company_name: "",
  admin_full_name: "",
  email: "",
  password: "",
  confirmPassword: "",
};

export default function RegisterPage() {
  const uiText = useUiText();

  const { language, t } = useLanguage();
  const {
    registerCompany,
    isLoading,
    isInitializing,
    isAuthenticated,
    error,
    clearError,
  } = useAuth();

  const [form, setForm] =
    useState<RegistrationForm>(empty);

  const [errors, setErrors] =
    useState<Errors>({});

  const [showPassword, setShowPassword] =
    useState(false);

  const [policyError, setPolicyError] = useState(false);
  const [acceptedPolicies, setAcceptedPolicies] =
    useState(false);

  const [created, setCreated] =
    useState<RegisterCompanyResponse | null>(null);

  function update(
    key: keyof RegistrationForm,
    value: string
  ) {
    setForm((previous) => ({
      ...previous,
      [key]: value,
    }));

    setErrors((previous) => ({
      ...previous,
      [key]: undefined,
      ...(key === "password"
        ? { confirmPassword: undefined }
        : {}),
    }));

    clearError();
  }

  function validate(): boolean {
    const next: Errors = {};

    if (
      form.company_name.trim().length < 2 ||
      form.company_name.trim().length > 150
    ) {
      next.company_name =
        "Company name must contain 2–150 characters.";
    }

    if (
      form.admin_full_name.trim().length < 2 ||
      form.admin_full_name.trim().length > 150
    ) {
      next.admin_full_name =
        "Full name must contain 2–150 characters.";
    }

    if (
      !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(
        form.email.trim()
      )
    ) {
      next.email = "Enter a valid email address.";
    }

    if (
      form.password.length < 12 ||
      form.password.length > 128
    ) {
      next.password =
        "Password must contain 12–128 characters.";
    }

    if (
      form.confirmPassword !== form.password ||
      !form.confirmPassword
    ) {
      next.confirmPassword = "Passwords do not match.";
    }

    setErrors(next);

    return Object.keys(next).length === 0;
  }

  async function onSubmit(
    event: FormEvent<HTMLFormElement>
  ) {
    event.preventDefault();

    if (isLoading || isInitializing) return;
    const valid = validate();
    setPolicyError(!acceptedPolicies);
    if (!valid || !acceptedPolicies) return;

    try {
      const result = await registerCompany({
        company_name: form.company_name.trim(),
        admin_full_name: form.admin_full_name.trim(),
        email: form.email.trim().toLowerCase(),
        password: form.password,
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
    return (
      <div className="aries-full-loading" role="status">
        <span className="aries-spinner" />{uiText("Checking your session...")}</div>
    );
  }

  if (isAuthenticated) {
    return <Navigate to="/dashboard" replace />;
  }

  if (created) {
    return (
      <AriesAuth kind="register">
        <div className="aries-success-mark">
          <AriesIcon name="check" size={35} />
        </div>

        <h1 className="aries-auth-title">{uiText("Your company is ready.")}</h1>

        <p className="aries-auth-description">{uiText("Your workspace and administrator account were created successfully. You can now sign in.")}</p>

        <div className="aries-summary">
          <div>
            <span>{uiText("Company")}</span>
            <strong>{created.company.name}</strong>
          </div>

          <div>
            <span>{uiText("Administrator")}</span>
            <strong>
              {created.admin_user.full_name}
            </strong>
          </div>

          <div>
            <span>{uiText("Email")}</span>
            <strong>
              {created.admin_user.email}
            </strong>
          </div>
        </div>

        <Link
          to="/login"
          className="aries-btn aries-btn--primary aries-btn--full"
        >{uiText("Continue to login")}<AriesIcon name="arrow" size={17} />
        </Link>
      </AriesAuth>
    );
  }

  return (
    <AriesAuth kind="register">
      <h1 className="aries-auth-title">{uiText("Create your company workspace")}</h1>

      <p className="aries-auth-description">{uiText("Set up your company financial automation workspace and its first administrator.")}</p>

      {error && (
        <div
          className="aries-alert aries-alert--error"
          role="alert"
        >
          <AriesIcon name="info" size={17} />
          <span>{error}</span>
        </div>
      )}

      <form
        className="aries-form"
        onSubmit={onSubmit}
        noValidate
      >
        <div className="aries-field">
          <label htmlFor="reg-company">{uiText("Company name")}</label>
          <div className="aries-input-icon">
            <AriesIcon name="building" size={18} />

            <input
              id="reg-company"
              value={form.company_name}
              maxLength={150}
              placeholder={uiText("Your company name")}
              autoComplete="organization"
              aria-invalid={!!errors.company_name}
              onChange={(event) =>
                update("company_name", event.target.value)
              }
            />
          </div>

          {errors.company_name && (
            <small className="aries-field-error">
              {errors.company_name}
            </small>
          )}
        </div>

        <div className="aries-field">
          <label htmlFor="reg-name">{uiText("Administrator full name")}</label>

          <div className="aries-input-icon">
            <AriesIcon name="user" size={18} />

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
            />
          </div>

          {errors.admin_full_name && (
            <small className="aries-field-error">
              {errors.admin_full_name}
            </small>
          )}
        </div>

        <div className="aries-field">
          <label htmlFor="reg-email">{uiText("Administrator work email")}</label>

          <div className="aries-input-icon">
            <AriesIcon name="mail" size={18} />

            <input
              id="reg-email"
              type="email"
              aria-label={uiText("Email address")}
              value={form.email}
              placeholder="admin@company.com"
              autoComplete="email"
              aria-invalid={!!errors.email}
              onChange={(event) =>
                update("email", event.target.value)
              }
            />
          </div>

          {errors.email && (
            <small className="aries-field-error">
              {errors.email}
            </small>
          )}
        </div>

        <div className="aries-field">
          <label htmlFor="reg-password">{uiText("Password")}</label>

          <div className="aries-input-icon">
            <AriesIcon name="lock" size={18} />

            <input
              id="reg-password"
              type={showPassword ? "text" : "password"}
              value={form.password}
              maxLength={128}
              placeholder={uiText("Create a strong password")}
              autoComplete="new-password"
              aria-invalid={!!errors.password}
              onChange={(event) =>
                update("password", event.target.value)
              }
            />

            <button
              type="button"
              className="aries-eye-button"
              onClick={() =>
                setShowPassword((value) => !value)
              }
              aria-label={
                showPassword
                  ? uiText("Hide password")
                  : uiText("Show password")
              }
            >
              <AriesIcon
                name={showPassword ? "eye-off" : "eye"}
              />
            </button>
          </div>

          {errors.password && (
            <small className="aries-field-error">
              {errors.password}
            </small>
          )}
        </div>

        <div className="aries-field">
          <label htmlFor="reg-confirm">{uiText("Confirm password")}</label>

          <div className="aries-input-icon">
            <AriesIcon name="lock" size={18} />

            <input
              id="reg-confirm"
              type="password"
              value={form.confirmPassword}
              maxLength={128}
              placeholder={uiText("Re-enter your password")}
              autoComplete="new-password"
              aria-invalid={!!errors.confirmPassword}
              onChange={(event) =>
                update("confirmPassword", event.target.value)
              }
            />
          </div>

          {errors.confirmPassword && (
            <small className="aries-field-error">
              {errors.confirmPassword}
            </small>
          )}
        </div>

        <label className="df-policy-consent">
          <input
            type="checkbox"
            checked={acceptedPolicies}
            onChange={(event) => { setAcceptedPolicies(event.target.checked); setPolicyError(false); }}
            aria-invalid={policyError}
            aria-describedby="policy-note"
            required
          />
          <span>{t("acceptPolicies")} <Link to="/terms" target="_blank" rel="noopener noreferrer">{t("terms")}</Link> · <Link to="/privacy" target="_blank" rel="noopener noreferrer">{t("privacy")}</Link></span>
        </label>
        <p id="policy-note" className="df-policy-api-note">{t("policyNotPersisted")}</p>
        {policyError && <p className="aries-field-error" role="alert">{language === "ar" ? "يجب الموافقة على الشروط وسياسة الخصوصية." : "You must accept the terms and privacy policy."}</p>}

        <button
          className="aries-btn aries-btn--primary aries-btn--full"
          type="submit"
          disabled={isLoading || isInitializing}
        >
          {isLoading
            ? (language === "ar" ? "جارٍ إنشاء الشركة..." : "Creating company...")
            : (language === "ar" ? "إنشاء حساب الشركة" : "Create Company Account")}
        </button>
      </form>

      <p className="aries-auth-alt">{uiText("Already have an account?")}{" "}
        <Link to="/login">{uiText("Sign in")}</Link>
      </p>
    </AriesAuth>
  );
}