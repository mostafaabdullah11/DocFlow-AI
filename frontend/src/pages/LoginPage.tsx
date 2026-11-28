
import { useState } from "react";
import type { FormEvent } from "react";

import {
  Link,
  Navigate,
  useLocation,
} from "react-router-dom";

import { useAuth } from "../context/AuthContext";
import AriesAuth from "../components/layout/AriesAuth";
import AriesIcon from "../components/common/AriesIcon";

function destination(state: unknown): string {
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
      !from.startsWith("/\\") &&
      !from.startsWith("/login") &&
      !from.startsWith("/register")
    ) {
      return from;
    }
  }

  return "/dashboard";
}

export default function LoginPage() {
  const {
    login,
    isLoading,
    isInitializing,
    isAuthenticated,
    error,
    clearError,
  } = useAuth();

  const location = useLocation();

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [visible, setVisible] = useState(false);

  const [errors, setErrors] = useState<{
    email?: string;
    password?: string;
  }>({});

  async function onSubmit(
    event: FormEvent<HTMLFormElement>
  ) {
    event.preventDefault();

    if (isLoading || isInitializing) {
      return;
    }

    const next: typeof errors = {};

    if (
      !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(
        email.trim()
      )
    ) {
      next.email = "Enter a valid email address.";
    }

    if (!password) {
      next.password = "Password is required.";
    }

    setErrors(next);

    if (Object.keys(next).length) {
      return;
    }

    try {
      await login({
        email: email.trim().toLowerCase(),
        password,
      });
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
    return (
      <Navigate
        to={destination(location.state)}
        replace
      />
    );
  }

  return (
    <AriesAuth kind="login">
      <div className="aries-form-icon">
        <AriesIcon name="lock" size={21} />
      </div>

      <div className="aries-eyebrow">
        WELCOME BACK
      </div>

      <h2 className="aries-auth-title">
        Sign in to your workspace.
      </h2>

      <p className="aries-auth-description">
        Everything you need to manage your company
        is right here.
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
          <label htmlFor="login-email">
            Email address
          </label>

          <div className="aries-input-icon">
            <AriesIcon name="mail" size={18} />

            <input
              id="login-email"
              type="email"
              placeholder="you@company.com"
              autoComplete="username"
              value={email}
              onChange={(event) => {
                setEmail(event.target.value);

                setErrors((previous) => ({
                  ...previous,
                  email: undefined,
                }));

                clearError();
              }}
              aria-invalid={!!errors.email}
            />
          </div>

          {errors.email && (
            <small className="aries-field-error">
              {errors.email}
            </small>
          )}
        </div>

        <div className="aries-field">
          <label htmlFor="login-password">
            Password
          </label>

          <div className="aries-input-icon">
            <AriesIcon name="lock" size={18} />

            <input
              id="login-password"
              type={visible ? "text" : "password"}
              placeholder="Enter your password"
              autoComplete="current-password"
              value={password}
              onChange={(event) => {
                setPassword(event.target.value);

                setErrors((previous) => ({
                  ...previous,
                  password: undefined,
                }));

                clearError();
              }}
              aria-invalid={!!errors.password}
            />

            <button
              type="button"
              aria-label={
                visible
                  ? "Hide password"
                  : "Show password"
              }
              className="aries-eye-button"
              onClick={() => setVisible((value) => !value)}
            >
              <AriesIcon
                name={visible ? "eye-off" : "eye"}
              />
            </button>
          </div>

          {errors.password && (
            <small className="aries-field-error">
              {errors.password}
            </small>
          )}
        </div>

        <button
          type="submit"
          className="aries-btn aries-btn--primary aries-btn--full"
          disabled={isLoading}
        >
          {isLoading ? "Signing in..." : "Sign in"}
          <AriesIcon name="arrow" size={17} />
        </button>
      </form>

      <p className="aries-auth-alt">
        Don't have a company yet?{" "}
        <Link to="/register">
          Create a company
        </Link>
      </p>
    </AriesAuth>
  );
}
