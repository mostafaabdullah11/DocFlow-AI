
import { useEffect, useState } from "react";
import type { FormEvent } from "react";

import { Navigate } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import authService from "../services/authService";
import type { User } from "../types/auth";

import AriesWorkspace from "../components/layout/AriesWorkspace";
import AriesIcon from "../components/common/AriesIcon";

type FormFields = {
  full_name: string;
  email: string;
  password: string;
  confirmPassword: string;
};

type FormErrors = Partial<
  Record<keyof FormFields, string>
>;

const initial: FormFields = {
  full_name: "",
  email: "",
  password: "",
  confirmPassword: "",
};

function initials(name: string): string {
  return name
    .trim()
    .split(/\s+/)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase() ?? "")
    .join("");
}

function date(
  value: string | null | undefined
): string {
  if (!value) return "—";

  const parsed = new Date(value);

  return Number.isNaN(parsed.getTime())
    ? "—"
    : parsed.toLocaleDateString("en-US", {
        year: "numeric",
        month: "short",
        day: "numeric",
      });
}

function message(error: unknown): string {
  return error instanceof Error && error.message.trim()
    ? error.message
    : "Something went wrong. Please try again.";
}

export default function UsersPage() {
  const {
    user,
    isAuthenticated,
    isInitializing,
    isAdmin,
  } = useAuth();

  const [users, setUsers] =
    useState<User[]>([]);

  const [total, setTotal] =
    useState(0);

  const [page, setPage] =
    useState(1);

  const [pageSize, setPageSize] =
    useState(10);

  const [loading, setLoading] =
    useState(true);

  const [error, setError] =
    useState<string | null>(null);

  const [refresh, setRefresh] =
    useState(0);

  const [selectedId, setSelectedId] =
    useState<string | null>(null);

  const [filter, setFilter] =
    useState<"ALL" | "ACTIVE" | "INACTIVE">("ALL");

  const [search, setSearch] =
    useState("");

  const [showForm, setShowForm] =
    useState(false);

  const [form, setForm] =
    useState<FormFields>(initial);

  const [fieldErrors, setFieldErrors] =
    useState<FormErrors>({});

  const [creating, setCreating] =
    useState(false);

  const [createError, setCreateError] =
    useState<string | null>(null);

  const [success, setSuccess] =
    useState<string | null>(null);

  useEffect(() => {
    if (!isAdmin || !user) {
      return;
    }

    let cancelled = false;

    setLoading(true);
    setError(null);

    authService
      .getCompanyUsers({
        page,
        page_size: pageSize,
      })
      .then((response) => {
        if (cancelled) return;

        setUsers(response.items);
        setTotal(response.total);

        setSelectedId((previous) =>
          response.items.some(
            (item) => item.id === previous
          )
            ? previous
            : response.items[0]?.id ?? null
        );
      })
      .catch((requestError) => {
        if (!cancelled) {
          setError(message(requestError));
          setUsers([]);
          setSelectedId(null);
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
  }, [
    isAdmin,
    user?.company_id,
    page,
    pageSize,
    refresh,
  ]);

  function update(
    key: keyof FormFields,
    value: string
  ) {
    setForm((previous) => ({
      ...previous,
      [key]: value,
    }));

    setFieldErrors((previous) => ({
      ...previous,
      [key]: undefined,
      ...(key === "password"
        ? { confirmPassword: undefined }
        : {}),
    }));

    setCreateError(null);
  }

  function validate(): boolean {
    const next: FormErrors = {};
    const fullName = form.full_name.trim();

    if (
      fullName.length < 2 ||
      fullName.length > 150
    ) {
      next.full_name =
        "Name must contain 2–150 characters.";
    }

    if (
      !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(
        form.email.trim()
      )
    ) {
      next.email =
        "Enter a valid email address.";
    }

    if (
      form.password.length < 8 ||
      form.password.length > 128
    ) {
      next.password =
        "Password must contain 8–128 characters.";
    }

    if (
      !form.confirmPassword ||
      form.confirmPassword !== form.password
    ) {
      next.confirmPassword =
        "Passwords do not match.";
    }

    setFieldErrors(next);

    return Object.keys(next).length === 0;
  }

  async function createEmployee(
    event: FormEvent<HTMLFormElement>
  ) {
    event.preventDefault();

    if (creating || !validate()) {
      return;
    }

    setCreating(true);
    setCreateError(null);
    setSuccess(null);

    try {
      const created =
        await authService.createEmployee({
          full_name: form.full_name.trim(),
          email: form.email.trim().toLowerCase(),
          password: form.password,
        });

      setSuccess(
        `${created.full_name} was created successfully.`
      );

      setForm(initial);
      setFieldErrors({});
      setShowForm(false);
      setSearch("");
      setFilter("ALL");
      setPage(1);
      setRefresh((value) => value + 1);
    } catch (requestError) {
      setCreateError(message(requestError));
    } finally {
      setCreating(false);
    }
  }

  if (isInitializing) {
    return (
      <div
        className="aries-full-loading"
        role="status"
      >
        <span className="aries-spinner" />
        Checking your account...
      </div>
    );
  }

  if (!isAuthenticated || !user) {
    return <Navigate to="/login" replace />;
  }

  if (!isAdmin) {
    return <Navigate to="/dashboard" replace />;
  }

  const visible = users.filter((item) => {
    const matchesStatus =
      filter === "ALL" ||
      (filter === "ACTIVE"
        ? item.is_active
        : !item.is_active);

    const matchesSearch =
      `${item.full_name} ${item.email}`
        .toLowerCase()
        .includes(search.trim().toLowerCase());

    return matchesStatus && matchesSearch;
  });

  const selected =
    visible.find((item) => item.id === selectedId) ??
    visible[0] ??
    null;

  const totalPages = Math.max(
    1,
    Math.ceil(total / pageSize)
  );

  const start =
    total === 0
      ? 0
      : (page - 1) * pageSize + 1;

  const end = Math.min(
    total,
    page * pageSize
  );

  const activeOnPage = users.filter(
    (item) => item.is_active
  ).length;

  const countAdmins = users.filter(
    (item) => item.role === "ADMIN"
  ).length;

  return (
    <AriesWorkspace
      active="users"
      title="Team Management"
      description="People in your company, organized in one place."
      action={
        <button
          type="button"
          className="aries-btn aries-btn--primary"
          disabled={creating}
          onClick={() => {
            setShowForm((value) => !value);
            setCreateError(null);
            setSuccess(null);
          }}
        >
          <AriesIcon name="plus" size={17} />

          {showForm
            ? "Close form"
            : "Add employee"}
        </button>
      }
    >
      {success && (
        <div
          className="aries-alert aries-alert--success"
          role="status"
        >
          <AriesIcon name="check" size={18} />
          {success}
        </div>
      )}

      <section
        className="aries-stat-grid"
        aria-label="Company user information"
      >
        <article className="aries-stat">
          <div className="aries-stat-label">
            Company accounts

            <span>
              <AriesIcon name="users" size={19} />
            </span>
          </div>

          <strong>
            {loading ? "…" : error ? "—" : total}
          </strong>

          <p>Total users in your company</p>
        </article>

        <article className="aries-stat">
          <div className="aries-stat-label">
            Active on this page

            <span>
              <AriesIcon name="check" size={19} />
            </span>
          </div>

          <strong>
            {loading
              ? "…"
              : error
              ? "—"
              : activeOnPage}
          </strong>

          <p>Active users in the loaded page</p>
        </article>

        <article className="aries-stat">
          <div className="aries-stat-label">
            Admins on this page

            <span>
              <AriesIcon name="shield" size={19} />
            </span>
          </div>

          <strong>
            {loading
              ? "…"
              : error
              ? "—"
              : countAdmins}
          </strong>

          <p>Administrator accounts in this page</p>
        </article>
      </section>

      {showForm && (
        <section className="aries-panel aries-create-panel">
          <div className="aries-panel-header">
            <div>
              <span className="aries-eyebrow">
                NEW TEAM MEMBER
              </span>

              <h3>Create employee account</h3>

              <p>
                The account will belong to your
                company with the Employee role.
              </p>
            </div>
          </div>

          {createError && (
            <div
              className="aries-alert aries-alert--error"
              role="alert"
            >
              <AriesIcon name="info" size={18} />
              {createError}
            </div>
          )}

          <form
            className="aries-form aries-create-form"
            onSubmit={createEmployee}
            noValidate
          >
            <div className="aries-field">
              <label htmlFor="emp-name">
                Full name
              </label>

              <input
                id="emp-name"
                className="aries-text-input"
                autoComplete="off"
                maxLength={150}
                placeholder="Employee name"
                value={form.full_name}
                onChange={(event) =>
                  update("full_name", event.target.value)
                }
                aria-invalid={!!fieldErrors.full_name}
                disabled={creating}
              />

              {fieldErrors.full_name && (
                <small className="aries-field-error">
                  {fieldErrors.full_name}
                </small>
              )}
            </div>

            <div className="aries-field">
              <label htmlFor="emp-email">
                Email address
              </label>

              <input
                id="emp-email"
                className="aries-text-input"
                type="email"
                autoComplete="off"
                placeholder="employee@company.com"
                value={form.email}
                onChange={(event) =>
                  update("email", event.target.value)
                }
                aria-invalid={!!fieldErrors.email}
                disabled={creating}
              />

              {fieldErrors.email && (
                <small className="aries-field-error">
                  {fieldErrors.email}
                </small>
              )}
            </div>

            <div className="aries-field">
              <label htmlFor="emp-password">
                Password
              </label>

              <input
                id="emp-password"
                className="aries-text-input"
                type="password"
                autoComplete="new-password"
                maxLength={128}
                placeholder="8–128 characters"
                value={form.password}
                onChange={(event) =>
                  update("password", event.target.value)
                }
                aria-invalid={!!fieldErrors.password}
                disabled={creating}
              />

              {fieldErrors.password && (
                <small className="aries-field-error">
                  {fieldErrors.password}
                </small>
              )}
            </div>

            <div className="aries-field">
              <label htmlFor="emp-confirm">
                Confirm password
              </label>

              <input
                id="emp-confirm"
                className="aries-text-input"
                type="password"
                autoComplete="new-password"
                maxLength={128}
                placeholder="Repeat your password"
                value={form.confirmPassword}
                onChange={(event) =>
                  update(
                    "confirmPassword",
                    event.target.value
                  )
                }
                aria-invalid={!!fieldErrors.confirmPassword}
                disabled={creating}
              />

              {fieldErrors.confirmPassword && (
                <small className="aries-field-error">
                  {fieldErrors.confirmPassword}
                </small>
              )}
            </div>

            <div className="aries-form-actions">
              <button
                type="submit"
                className="aries-btn aries-btn--primary"
                disabled={creating}
              >
                {creating
                  ? "Creating..."
                  : "Create employee"}

                <AriesIcon name="arrow" size={16} />
              </button>

              <button
                type="button"
                className="aries-btn aries-btn--outline"
                disabled={creating}
                onClick={() => {
                  setShowForm(false);
                  setForm(initial);
                  setFieldErrors({});
                  setCreateError(null);
                }}
              >
                Cancel
              </button>
            </div>
          </form>
        </section>
      )}

      <section className="aries-people-panel">
        <div className="aries-people-list">
          <div className="aries-people-list-heading">
            <div>
              <span className="aries-eyebrow">
                COMPANY DIRECTORY
              </span>

              <h3>People</h3>
            </div>

            <span className="aries-tag">
              {total} total
            </span>
          </div>

          <div className="aries-people-filter">
            <label
              className="aries-search"
              htmlFor="people-search"
            >
              <AriesIcon name="search" size={16} />

              <input
                id="people-search"
                placeholder="Search this page..."
                value={search}
                onChange={(event) =>
                  setSearch(event.target.value)
                }
              />
            </label>

            <div
              className="aries-tabs"
              role="group"
              aria-label="Filter current page users"
            >
              <button
                type="button"
                className={
                  filter === "ALL"
                    ? "is-active"
                    : ""
                }
                onClick={() => setFilter("ALL")}
              >
                All
              </button>

              <button
                type="button"
                className={
                  filter === "ACTIVE"
                    ? "is-active"
                    : ""
                }
                onClick={() => setFilter("ACTIVE")}
              >
                Active
              </button>

              <button
                type="button"
                className={
                  filter === "INACTIVE"
                    ? "is-active"
                    : ""
                }
                onClick={() => setFilter("INACTIVE")}
              >
                Inactive
              </button>
            </div>
          </div>

          {error && (
            <div
              className="aries-alert aries-alert--error"
              role="alert"
            >
              {error}

              <button
                type="button"
                onClick={() =>
                  setRefresh((value) => value + 1)
                }
              >
                Retry
              </button>
            </div>
          )}

          <div
            className="aries-person-list"
            aria-live="polite"
          >
            {loading ? (
              <div className="aries-empty">
                Loading company users...
              </div>
            ) : !error && visible.length === 0 ? (
              <div className="aries-empty">
                No users match this page filter.
              </div>
            ) : (
              visible.map((listedUser) => (
                <button
                  type="button"
                  key={listedUser.id}
                  onClick={() =>
                    setSelectedId(listedUser.id)
                  }
                  className={`aries-person ${
                    selected?.id === listedUser.id
                      ? "aries-person--selected"
                      : ""
                  }`}
                >
                  <span className="aries-avatar aries-avatar--person">
                    {initials(listedUser.full_name)}
                  </span>

                  <span className="aries-person-main">
                    <strong>
                      {listedUser.full_name}

                      {listedUser.id === user.id && (
                        <small> (You)</small>
                      )}
                    </strong>

                    <small>
                      {listedUser.email}
                    </small>
                  </span>

                  <span
                    className={`aries-presence ${
                      listedUser.is_active
                        ? "aries-presence--active"
                        : ""
                    }`}
                    title={
                      listedUser.is_active
                        ? "Active"
                        : "Inactive"
                    }
                  />
                </button>
              ))
            )}
          </div>

          <div className="aries-paginator">
            <div>
              Showing {start}–{end} of {total}
            </div>

            <div className="aries-paginator-actions">
              <select
                aria-label="Users per page"
                value={pageSize}
                disabled={loading}
                onChange={(event) => {
                  setPageSize(
                    Number(event.target.value)
                  );
                  setPage(1);
                }}
              >
                <option value="5">5 / page</option>
                <option value="10">10 / page</option>
                <option value="20">20 / page</option>
              </select>

              <button
                type="button"
                disabled={loading || page <= 1}
                onClick={() =>
                  setPage((value) => value - 1)
                }
                aria-label="Previous page"
              >
                ‹
              </button>

              <span>
                {page}/{totalPages}
              </span>

              <button
                type="button"
                disabled={
                  loading ||
                  page >= totalPages
                }
                onClick={() =>
                  setPage((value) => value + 1)
                }
                aria-label="Next page"
              >
                ›
              </button>
            </div>
          </div>
        </div>

        <div className="aries-person-detail">
          {!selected ? (
            <div className="aries-empty aries-empty--center">
              <AriesIcon
                name="users"
                size={32}
              />

              <h3>No team member selected</h3>

              <p>
                Select someone from the directory
                to view their account details.
              </p>
            </div>
          ) : (
            <>
              <div className="aries-person-detail-top">
                <span className="aries-avatar aries-avatar--large">
                  {initials(selected.full_name)}
                </span>

                <h2>{selected.full_name}</h2>

                <span className="aries-person-detail-role">
                  {selected.role === "ADMIN"
                    ? "Company Administrator"
                    : "Employee"}
                </span>

                <span
                  className={`aries-tag ${
                    selected.is_active
                      ? ""
                      : "aries-tag--muted"
                  }`}
                >
                  <span className="aries-status-dot" />

                  {selected.is_active
                    ? "Active"
                    : "Inactive"}
                </span>
              </div>

              <div className="aries-person-detail-body">
                <div className="aries-eyebrow">
                  ACCOUNT INFORMATION
                </div>

                <dl className="aries-details">
                  <div>
                    <dt>Full name</dt>
                    <dd>{selected.full_name}</dd>
                  </div>

                  <div>
                    <dt>Email address</dt>
                    <dd>{selected.email}</dd>
                  </div>

                  <div>
                    <dt>Role</dt>
                    <dd>{selected.role}</dd>
                  </div>

                  <div>
                    <dt>Account status</dt>
                    <dd>
                      {selected.is_active
                        ? "Active"
                        : "Inactive"}
                    </dd>
                  </div>

                  <div>
                    <dt>Joined</dt>
                    <dd>
                      {date(selected.created_at)}
                    </dd>
                  </div>

                  <div>
                    <dt>Company ID</dt>
                    <dd className="aries-break">
                      {selected.company_id}
                    </dd>
                  </div>
                </dl>

                <div className="aries-inline-note">
                  <AriesIcon
                    name="shield"
                    size={18}
                  />

                  <span>
                    Account permissions are enforced
                    by the backend.
                  </span>
                </div>
              </div>
            </>
          )}
        </div>
      </section>
    </AriesWorkspace>
  );
}
