import { useUiText } from "../context/LanguageContext";
import { useEffect, useState } from "react";

import {
  Link,
  Navigate,
} from "react-router-dom";

import { useAuth } from "../context/AuthContext";
import authService from "../services/authService";
import AriesWorkspace from "../components/layout/AriesWorkspace";
import AriesIcon from "../components/common/AriesIcon";
import { useLanguage } from "../context/LanguageContext";


function dateText(
  value: string | null | undefined,
): string {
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
  const {
    user,
    isAuthenticated,
    isInitializing,
    isAdmin,
  } = useAuth();

  const [total, setTotal] =
    useState<number | null>(null);

  const [loading, setLoading] =
    useState(false);

  const [countError, setCountError] =
    useState(false);

  const companyId = user?.company_id;

  useEffect(() => {
    if (!isAdmin || !companyId) {
      return;
    }

    let cancelled = false;

    setLoading(true);
    setCountError(false);

    authService
      .getCompanyUsers({
        page: 1,
        page_size: 1,
      })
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
    return (
      <div
        className="aries-full-loading"
        role="status"
      >
        <span className="aries-spinner" />{uiText("Opening workspace...")}</div>
    );
  }

  if (!isAuthenticated || !user) {
    return <Navigate to="/login" replace />;
  }

  const firstName =
    user.full_name.trim().split(/\s+/)[0] || "there";

  const today = new Date().toLocaleDateString(
    "en-US",
    {
      weekday: "long",
      month: "long",
      day: "numeric",
      year: "numeric",
    },
  );

  return (
    <AriesWorkspace
      active="dashboard"
      title={uiText("Dashboard")}
      description={uiText("Your company workspace, all in one clear place.")}
    >
      <section className="aries-hero">
        <div className="aries-hero-copy">
          <span className="aries-eyebrow">
            {user.role === "OWNER"
              ? (language === "ar" ? "مساحة عمل مالك الشركة" : "COMPANY OWNER WORKSPACE")
              : isAdmin
                ? (language === "ar" ? "مساحة عمل المسؤول" : "ADMINISTRATOR WORKSPACE")
                : (language === "ar" ? "مساحة عمل الموظف" : "EMPLOYEE WORKSPACE")}
          </span>

          <h2>{uiText("Welcome back, ")}{firstName}
          </h2>

          <p>{uiText("Here's what you need to know about your account and company workspace today.")}</p>

          <div className="aries-hero-actions">
            {isAdmin && (
              <Link
                className="aries-btn aries-btn--primary"
                to="/admin/users"
              >
                <AriesIcon name="users" size={17} />{uiText("Manage team")}</Link>
            )}

            <span className="aries-date-chip">
              <AriesIcon name="calendar" size={16} />
              {today}
            </span>
          </div>
        </div>

        <div className="aries-hero-side">
          <div className="aries-side-icon">
            <AriesIcon name="briefcase" size={28} />
          </div>

          <div className="aries-side-kicker">{uiText("WORKSPACE STATUS")}</div>

          <strong>
            {user.is_active
              ? "Your account is active"
              : "Account inactive"}
          </strong>

          <p>
            {isAdmin
              ? "You're signed in as the company administrator."
              : "You're signed in with employee access."}
          </p>

          <span
            className={`aries-tag ${
              user.is_active
                ? ""
                : "aries-tag--muted"
            }`}
          >
            <AriesIcon name="check" size={13} />
            {user.is_active
              ? uiText("Active")
              : uiText("Inactive")}
          </span>
        </div>
      </section>

      <section
        className="aries-stat-grid"
        aria-label={uiText("Current account overview")}
      >
        <article className="aries-stat">
          <div className="aries-stat-label">{uiText("Your role")}<span>
              <AriesIcon name="shield" size={19} />
            </span>
          </div>

          <strong>
            {isAdmin ? "Admin" : uiText("Employee")}
          </strong>

          <p>
            {isAdmin
              ? "Company administrator"
              : "Company employee"}
          </p>
        </article>

        <article className="aries-stat">
          <div className="aries-stat-label">{uiText("Account status")}<span>
              <AriesIcon name="check" size={19} />
            </span>
          </div>

          <strong>
            {user.is_active ? uiText("Active") : uiText("Inactive")}
          </strong>

          <p>{uiText("Current account information")}</p>
        </article>

        <article className="aries-stat">
          <div className="aries-stat-label">{uiText("Company users")}<span>
              <AriesIcon name="users" size={19} />
            </span>
          </div>

          <strong>
            {isAdmin
              ? loading
                ? "…"
                : countError
                ? "—"
                : total ?? "—"
              : "—"}
          </strong>

          <p>
            {isAdmin
              ? countError
                ? "Could not load user count"
                : "Accounts in your company"
              : "Administrator only"}
          </p>
        </article>
      </section>

      <section className="aries-detail-grid">
        <article className="aries-panel">
          <div className="aries-panel-header">
            <div>
              <span className="aries-eyebrow">{uiText("PROFILE DETAILS")}</span>

              <h3>{uiText("Account information")}</h3>

              <p>{uiText("Your details from the active session.")}</p>
            </div>

            <span className="aries-round-icon">
              <AriesIcon name="user" size={20} />
            </span>
          </div>

          <dl className="aries-details">
            <div>
              <dt>{uiText("Full name")}</dt>
              <dd>{user.full_name}</dd>
            </div>

            <div>
              <dt>{uiText("Email address")}</dt>
              <dd>{user.email}</dd>
            </div>

            <div>
              <dt>{uiText("Company ID")}</dt>
              <dd className="aries-break">
                {user.company_id}
              </dd>
            </div>

            <div>
              <dt>{uiText("User role")}</dt>
              <dd>
                {isAdmin
                  ? uiText("Company Administrator")
                  : uiText("Employee")}
              </dd>
            </div>

            <div>
              <dt>{uiText("Member since")}</dt>
              <dd>{dateText(user.created_at)}</dd>
            </div>
          </dl>
        </article>

        <article className="aries-panel">
          <div className="aries-panel-header">
            <div>
              <span className="aries-eyebrow">{uiText("QUICK ACCESS")}</span>

              <h3>{uiText("What you can do")}</h3>

              <p>{uiText("Only currently available actions.")}</p>
            </div>

            <span className="aries-round-icon">
              <AriesIcon name="sparkle" size={20} />
            </span>
          </div>

          <div className="aries-actions-list">
            {isAdmin && (
              <Link
                className="aries-action-row"
                to="/admin/users"
              >
                <span className="aries-action-icon">
                  <AriesIcon name="users" size={20} />
                </span>

                <span>
                  <strong>{uiText("Team Management")}</strong>
                  <small>{uiText("View users and add employees")}</small>
                </span>

                <AriesIcon name="arrow" size={18} />
              </Link>
            )}

            <div className="aries-action-row aries-action-row--static">
              <span className="aries-action-icon">
                <AriesIcon name="shield" size={20} />
              </span>

              <span>
                <strong>{uiText("Role-based access")}</strong>
                <small>{uiText("Your account uses secure permissions")}</small>
              </span>

              <span className="aries-tag">{uiText("Enabled")}</span>
            </div>

            <div className="aries-action-row aries-action-row--static">
              <span className="aries-action-icon">
                <AriesIcon name="user" size={20} />
              </span>

              <span>
                <strong>{uiText("Account information")}</strong>
                <small>{uiText("View your profile on this page")}</small>
              </span>

              <span className="aries-tag">{uiText("Available")}</span>
            </div>
          </div>
        </article>
      </section>
    </AriesWorkspace>
  );
}