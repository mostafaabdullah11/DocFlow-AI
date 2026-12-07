
import { useEffect, useState } from "react";

import {
  Link,
  Navigate,
} from "react-router-dom";

import { useAuth } from "../context/AuthContext";
import authService from "../services/authService";

import AriesWorkspace from "../components/layout/AriesWorkspace";
import AriesIcon from "../components/common/AriesIcon";

function dateText(
  value: string | null | undefined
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

  useEffect(() => {
    if (!isAdmin || !user) {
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
  }, [isAdmin, user?.company_id]);

  if (isInitializing) {
    return (
      <div
        className="aries-full-loading"
        role="status"
      >
        <span className="aries-spinner" />
        Opening workspace...
      </div>
    );
  }

  if (!isAuthenticated || !user) {
    return <Navigate to="/login" replace />;
  }

  const firstName =
    user.full_name.trim().split(/\s+/)[0] ||
    "there";

  const today = new Date().toLocaleDateString(
    "en-US",
    {
      weekday: "long",
      month: "long",
      day: "numeric",
      year: "numeric",
    }
  );

  return (
    <AriesWorkspace
      active="dashboard"
      title="Dashboard"
      description="Your company workspace, all in one clear place."
    >
      <section className="aries-hero">
        <div className="aries-hero-copy">
          <span className="aries-eyebrow">
            {isAdmin
              ? "ADMINISTRATOR WORKSPACE"
              : "EMPLOYEE WORKSPACE"}
          </span>

          <h2>
            Welcome back, {firstName}
            <span className="aries-wave"> ✳</span>
          </h2>

          <p>
            Here's what you need to know about
            your account and company workspace today.
          </p>

          <div className="aries-hero-actions">
            {isAdmin && (
              <Link
                className="aries-btn aries-btn--primary"
                to="/admin/users"
              >
                <AriesIcon
                  name="users"
                  size={17}
                />
                Manage team
              </Link>
            )}

            <span className="aries-date-chip">
              <AriesIcon
                name="calendar"
                size={16}
              />
              {today}
            </span>
          </div>
        </div>

        <div className="aries-hero-side">
          <div className="aries-side-icon">
            <AriesIcon
              name="briefcase"
              size={28}
            />
          </div>

          <div className="aries-side-kicker">
            WORKSPACE STATUS
          </div>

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
            <AriesIcon
              name="check"
              size={13}
            />

            {user.is_active
              ? "Active"
              : "Inactive"}
          </span>
        </div>
      </section>

      <section
        className="aries-stat-grid"
        aria-label="Current account overview"
      >
        <article className="aries-stat">
          <div className="aries-stat-label">
            Your role

            <span>
              <AriesIcon
                name="shield"
                size={19}
              />
            </span>
          </div>

          <strong>
            {isAdmin ? "Admin" : "Employee"}
          </strong>

          <p>
            {isAdmin
              ? "Company administrator"
              : "Company employee"}
          </p>
        </article>

        <article className="aries-stat">
          <div className="aries-stat-label">
            Account status

            <span>
              <AriesIcon
                name="check"
                size={19}
              />
            </span>
          </div>

          <strong>
            {user.is_active
              ? "Active"
              : "Inactive"}
          </strong>

          <p>Current account information</p>
        </article>

        <article className="aries-stat">
          <div className="aries-stat-label">
            Company users

            <span>
              <AriesIcon
                name="users"
                size={19}
              />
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
              <span className="aries-eyebrow">
                PROFILE DETAILS
              </span>

              <h3>Account information</h3>

              <p>
                Your details from the active session.
              </p>
            </div>

            <span className="aries-round-icon">
              <AriesIcon
                name="user"
                size={20}
              />
            </span>
          </div>

          <dl className="aries-details">
            <div>
              <dt>Full name</dt>
              <dd>{user.full_name}</dd>
            </div>

            <div>
              <dt>Email address</dt>
              <dd>{user.email}</dd>
            </div>

            <div>
              <dt>Company ID</dt>
              <dd className="aries-break">
                {user.company_id}
              </dd>
            </div>

            <div>
              <dt>User role</dt>
              <dd>
                {isAdmin
                  ? "Company Administrator"
                  : "Employee"}
              </dd>
            </div>

            <div>
              <dt>Member since</dt>
              <dd>
                {dateText(user.created_at)}
              </dd>
            </div>
          </dl>
        </article>

        <article className="aries-panel">
          <div className="aries-panel-header">
            <div>
              <span className="aries-eyebrow">
                QUICK ACCESS
              </span>

              <h3>What you can do</h3>

              <p>
                Only currently available actions.
              </p>
            </div>

            <span className="aries-round-icon">
              <AriesIcon
                name="sparkle"
                size={20}
              />
            </span>
          </div>

          <div className="aries-actions-list">
            {isAdmin && (
              <Link
                className="aries-action-row"
                to="/admin/users"
              >
                <span className="aries-action-icon">
                  <AriesIcon
                    name="users"
                    size={20}
                  />
                </span>

                <span>
                  <strong>
                    Team Management
                  </strong>

                  <small>
                    View users and add employees
                  </small>
                </span>

                <AriesIcon
                  name="arrow"
                  size={18}
                />
              </Link>
            )}

            <div className="aries-action-row aries-action-row--static">
              <span className="aries-action-icon">
                <AriesIcon
                  name="shield"
                  size={20}
                />
              </span>

              <span>
                <strong>Role-based access</strong>
                <small>
                  Your account uses secure permissions
                </small>
              </span>

              <span className="aries-tag">
                Enabled
              </span>
            </div>

            <div className="aries-action-row aries-action-row--static">
              <span className="aries-action-icon">
                <AriesIcon
                  name="user"
                  size={20}
                />
              </span>

              <span>
                <strong>Account information</strong>
                <small>
                  View your profile on this page
                </small>
              </span>

              <span className="aries-tag">
                Available
              </span>
            </div>
          </div>
        </article>
      </section>
    </AriesWorkspace>
  );
}
