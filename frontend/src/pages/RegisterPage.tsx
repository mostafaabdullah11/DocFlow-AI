
import { useState } from "react";
import type { FormEvent } from "react";

import {
  Link,
  Navigate,
} from "react-router-dom";

import { useAuth } from "../context/AuthContext";

import type {
  RegisterCompanyResponse,
} from "../types/auth";

import AriesAuth from "../components/layout/AriesAuth";
import AriesIcon from "../components/common/AriesIcon";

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
      form.password.length < 8 ||
      form.password.length > 128
    ) {
      next.password =
        "Password must contain 8–128 characters.";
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

    if (
      isLoading ||
      isInitializing ||
      !validate()
    ) {
      return;
    }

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
      // Authentication errors are displayed by AuthContext.
    }
  }

  if (isInitializing) {
    return (
      <div className="aries-full-loading" role="status">
        <span className="aries-spinner" />
        Checking your session...
      </div>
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

        <div className="aries-eyebrow">
          ACCOUNT CREATED
        </div>

        <h2 className="aries-auth-title">
          Your company is ready.
        </h2>

        <p className="aries-auth-description">
          Your workspace and administrator account
          were created successfully.
          You can now sign in.
        </p>

        <div className="aries-summary">
          <div>
            <span>Company</span>
            <strong>{created.company.name}</strong>
          </div>

          <div>
            <span>Administrator</span>
            <strong>
              {created.admin_user.full_name}
            </strong>
          </div>

          <div>
            <span>Email</span>
            <strong>
              {created.admin_user.email}
            </strong>
          </div>
        </div>

        <Link
          to="/login"
          className="aries-btn aries-btn--primary aries-btn--full"
        >
          Continue to login
          <AriesIcon name="arrow" size={17} />
        </Link>
      </AriesAuth>
    );
  }

  return (
    <AriesAuth kind="register">
      <div className="aries-form-icon">
        <AriesIcon name="building" size={22} />
      </div>

      <div className="aries-eyebrow">
        GET STARTED
      </div>

      <h2 className="aries-auth-title">
        Create your company.
      </h2>

      <p className="aries-auth-description">
        Set up your workspace and its first
        administrator account.
      </p>

      {error && (
        <div
          className="aries-alert aries-alert--error"
          role="alert"
        >
          <AriesIcon name="info" size={17} />
          {error}
        </div>
      )}

      <form
        className="aries-form"
        onSubmit={onSubmit}
        noValidate
      >
        <div className="aries-field">
          <label htmlFor="reg-company">
            Company name
          </label>

          <div className="aries-input-icon">
            <AriesIcon name="building" size={18} />

            <input
              id="reg-company"
              value={form.company_name}
              maxLength={150}
              placeholder="Your company name"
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
          <label htmlFor="reg-name">
            Administrator full name
          </label>

          <div className="aries-input-icon">
            <AriesIcon name="user" size={18} />

            <input
              id="reg-name"
              value={form.admin_full_name}
              maxLength={150}
              placeholder="Your full name"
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
          <label htmlFor="reg-email">
            Email address
          </label>

          <div className="aries-input-icon">
            <AriesIcon name="mail" size={18} />

            <input
              id="reg-email"
              type="email"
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
          <label htmlFor="reg-password">
            Password
          </label>

          <div className="aries-input-icon">
            <AriesIcon name="lock" size={18} />

            <input
              id="reg-password"
              type={showPassword ? "text" : "password"}
              value={form.password}
              maxLength={128}
              placeholder="At least 8 characters"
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
                  ? "Hide password"
                  : "Show password"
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
          <label htmlFor="reg-confirm">
            Confirm password
          </label>

          <div className="aries-input-icon">
            <AriesIcon name="lock" size={18} />

            <input
              id="reg-confirm"
              type="password"
              value={form.confirmPassword}
              maxLength={128}
              placeholder="Repeat your password"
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

        <button
          className="aries-btn aries-btn--primary aries-btn--full"
          type="submit"
          disabled={isLoading}
        >
          {isLoading
            ? "Creating company..."
            : "Create company"}

          <AriesIcon name="arrow" size={17} />
        </button>
      </form>

      <p className="aries-auth-alt">
        Already registered?{" "}
        <Link to="/login">Sign in</Link>
      </p>
    </AriesAuth>
  );
}
