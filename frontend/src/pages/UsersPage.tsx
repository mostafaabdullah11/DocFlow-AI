import { useEffect, useRef, useState } from "react";

import type {
  FormEvent,
  ReactNode,
} from "react";

import { Navigate } from "react-router-dom";

import { useAuth } from "../context/AuthContext";
import authService from "../services/authService";
import type { User } from "../types/auth";

import AriesWorkspace from "../components/layout/AriesWorkspace";
import AriesIcon from "../components/common/AriesIcon";

import "../styles/team-v25.css";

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
    .map(
      (part) =>
        part[0]?.toUpperCase() ?? "",
    )
    .join("");
}

function date(
  value: string | null | undefined,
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
  return error instanceof Error &&
    error.message.trim()
    ? error.message
    : "Something went wrong. Please try again.";
}

function TeamModal({
  title,
  children,
  onClose,
  busy = false,
}: {
  title: string;
  children: ReactNode;
  onClose: () => void;
  busy?: boolean;
}) {
  const dialogRef =
    useRef<HTMLDialogElement | null>(null);

  useEffect(() => {
    const dialog = dialogRef.current;

    if (dialog && !dialog.open) {
      dialog.showModal();
    }

    return () => {
      if (dialog?.open) {
        dialog.close();
      }
    };
  }, []);

  return (
    <dialog
      ref={dialogRef}
      className="df-team-modal"
      aria-label={title}
      onCancel={(event) => {
        event.preventDefault();

        if (!busy) {
          onClose();
        }
      }}
    >
      <div className="df-team-modal-inner">
        <div className="df-team-modal-heading">
          <h3>{title}</h3>

          <button
            type="button"
            className="df-team-close"
            aria-label="Close dialog"
            disabled={busy}
            onClick={onClose}
          >
            <AriesIcon
              name="close"
              size={19}
            />
          </button>
        </div>

        {children}
      </div>
    </dialog>
  );
}

function TeamMetric({
  label,
  value,
  description,
}: {
  label: string;
  value: number | string;
  description: string;
}) {
  return (
    <article className="df-team-metric">
      <div className="df-team-metric-label">
        {label}
      </div>

      <strong>{value}</strong>

      <p>{description}</p>
    </article>
  );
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

  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);

  const [loading, setLoading] = useState(true);

  const [error, setError] =
    useState<string | null>(null);

  const [refresh, setRefresh] = useState(0);

  const [selectedId, setSelectedId] =
    useState<string | null>(null);

  const [filter, setFilter] = useState<
    "ALL" | "ACTIVE" | "INACTIVE"
  >("ALL");

  const [search, setSearch] = useState("");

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

  const companyId = user?.company_id;

  useEffect(() => {
    if (!isAdmin || !companyId) {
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
            (item) => item.id === previous,
          )
            ? previous
            : null,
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
    companyId,
    page,
    pageSize,
    refresh,
  ]);

  function update(
    key: keyof FormFields,
    value: string,
  ) {
    setForm((previous) => ({
      ...previous,
      [key]: value,
    }));

    setFieldErrors((previous) => ({
      ...previous,
      [key]: undefined,

      ...(key === "password"
        ? {
            confirmPassword: undefined,
          }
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
        form.email.trim(),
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

  function closeForm() {
    if (creating) return;

    setShowForm(false);
    setForm(initial);
    setFieldErrors({});
    setCreateError(null);
  }

  async function createEmployee(
    event: FormEvent<HTMLFormElement>,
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

          email: form.email
            .trim()
            .toLowerCase(),

          password: form.password,
        });

      setSuccess(
        `${created.full_name} was created successfully.`,
      );

      setForm(initial);
      setFieldErrors({});
      setShowForm(false);
      setSearch("");
      setFilter("ALL");
      setPage(1);

      setRefresh((value) => value + 1);
    } catch (requestError) {
      setCreateError(
        message(requestError),
      );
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
    return (
      <Navigate
        to="/login"
        replace
      />
    );
  }

  if (!isAdmin) {
    return (
      <Navigate
        to="/dashboard"
        replace
      />
    );
  }

  const visible = users.filter((item) => {
    const matchesStatus =
      filter === "ALL" ||
      (
        filter === "ACTIVE"
          ? item.is_active
          : !item.is_active
      );

    const matchesSearch =
      `${item.full_name} ${item.email}`
        .toLowerCase()
        .includes(
          search.trim().toLowerCase(),
        );

    return matchesStatus && matchesSearch;
  });

  const selected =
    users.find(
      (item) => item.id === selectedId,
    ) ?? null;

  const totalPages = Math.max(
    1,
    Math.ceil(total / pageSize),
  );

  const start =
    total === 0
      ? 0
      : (page - 1) * pageSize + 1;

  const end = Math.min(
    total,
    page * pageSize,
  );

  const activeOnPage = users.filter(
    (item) => item.is_active,
  ).length;

  const inactiveOnPage = users.filter(
    (item) => !item.is_active,
  ).length;

  const countAdmins = users.filter(
    (item) => item.role === "ADMIN",
  ).length;

  function metricValue(value: number) {
    return loading
      ? "…"
      : error
        ? "—"
        : value;
  }

  return (
    <AriesWorkspace
      active="users"
      title="Team Management"
      description="Manage your company team directory."
    >
      <div className="df-team">

        {success && (
          <div
            className="aries-alert aries-alert--success"
            role="status"
          >
            <AriesIcon
              name="check"
              size={18}
            />

            {success}

            <button
              type="button"
              onClick={() =>
                setSuccess(null)
              }
            >
              Dismiss
            </button>
          </div>
        )}

        {/* Statistics */}

        <section
          className="df-team-metrics"
          aria-label="Company user information"
        >
          <TeamMetric
            label="Team members"
            value={metricValue(total)}
            description="Company accounts"
          />

          <TeamMetric
            label="Administrators"
            value={metricValue(countAdmins)}
            description="Admins on this page"
          />

          <TeamMetric
            label="Inactive"
            value={metricValue(inactiveOnPage)}
            description="Sign-in disabled · current page"
          />

          <TeamMetric
            label="Active"
            value={metricValue(activeOnPage)}
            description="Active accounts · current page"
          />
        </section>

        {/* Company Team Directory */}

        <section className="df-team-directory">
          <header className="df-team-directory-header">
            <div>
              <h2>
                Company Team Directory
              </h2>

              <p>
                Manage employees and view
                role-based account permissions.
              </p>
            </div>

            <button
              type="button"
              className="df-team-btn df-team-btn-primary"
              disabled={creating}
              onClick={() => {
                setShowForm(true);
                setCreateError(null);
                setSuccess(null);
              }}
            >
              <AriesIcon
                name="plus"
                size={16}
              />

              Add Employee
            </button>
          </header>

          {/* Search and filters */}

          <div className="df-team-filters">
            <label className="df-team-search">
              <AriesIcon
                name="search"
                size={16}
              />

              <input
                id="team-search"
                aria-label="Search company users"
                placeholder="Search name or email"
                value={search}
                onChange={(event) =>
                  setSearch(
                    event.target.value,
                  )
                }
              />
            </label>

            <select
              id="team-status-filter"
              aria-label="Account status"
              value={filter}
              onChange={(event) =>
                setFilter(
                  event.target.value as
                    | "ALL"
                    | "ACTIVE"
                    | "INACTIVE",
                )
              }
            >
              <option value="ALL">
                All account states
              </option>

              <option value="ACTIVE">
                Active
              </option>

              <option value="INACTIVE">
                Inactive
              </option>
            </select>
          </div>

          {error && (
            <div
              className="df-team-error"
              role="alert"
            >
              <div>
                <AriesIcon
                  name="info"
                  size={18}
                />

                {error}
              </div>

              <button
                type="button"
                className="df-team-btn"
                onClick={() =>
                  setRefresh(
                    (value) => value + 1,
                  )
                }
              >
                Retry
              </button>
            </div>
          )}

          {/* Directory table */}

          <div className="df-team-table-scroll">
            <table className="df-team-table">
              <thead>
                <tr>
                  <th>User</th>
                  <th>Role</th>
                  <th>Account status</th>
                  <th>Joined</th>

                  <th className="df-team-actions-cell">
                    Actions
                  </th>
                </tr>
              </thead>

              <tbody>
                {loading ? (
                  <tr>
                    <td
                      colSpan={5}
                      className="df-team-empty"
                    >
                      Loading company users...
                    </td>
                  </tr>
                ) : error ? (
                  <tr>
                    <td
                      colSpan={5}
                      className="df-team-empty"
                    >
                      Unable to load company users.
                    </td>
                  </tr>
                ) : visible.length === 0 ? (
                  <tr>
                    <td
                      colSpan={5}
                      className="df-team-empty"
                    >
                      No users match this page filter.
                    </td>
                  </tr>
                ) : (
                  visible.map((member) => (
                    <tr key={member.id}>
                      <td>
                        <div className="df-team-person">
                          <span className="df-team-avatar">
                            {initials(
                              member.full_name,
                            )}
                          </span>

                          <div className="df-team-person-info">
                            <strong>
                              {member.full_name}

                              {member.id ===
                                user.id && (
                                <span className="df-team-you">
                                  {" "}(You)
                                </span>
                              )}
                            </strong>

                            <p>
                              {member.email}
                            </p>
                          </div>
                        </div>
                      </td>

                      <td>
                        <span className="df-team-role">
                          {member.role ===
                          "ADMIN"
                            ? "Company Admin"
                            : "Employee"}
                        </span>
                      </td>

                      <td>
                        <span
                          className={`df-team-status ${
                            member.is_active
                              ? "df-team-status-active"
                              : "df-team-status-inactive"
                          }`}
                        >
                          <AriesIcon
                            name={
                              member.is_active
                                ? "check"
                                : "info"
                            }
                            size={13}
                          />

                          {member.is_active
                            ? "Active"
                            : "Inactive"}
                        </span>
                      </td>

                      <td className="df-team-date">
                        {date(member.created_at)}
                      </td>

                      <td className="df-team-actions-cell">
                        <button
                          type="button"
                          className="df-team-btn df-team-btn-small"
                          onClick={() =>
                            setSelectedId(
                              member.id,
                            )
                          }
                        >
                          <AriesIcon
                            name="eye"
                            size={15}
                          />

                          View
                        </button>
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>

          {/* Pagination */}

          <footer className="df-team-pagination">
            <span>
              Showing {start}–{end} of {total}
            </span>

            <div className="df-team-pagination-actions">
              <select
                aria-label="Users per page"
                value={pageSize}
                disabled={loading}
                onChange={(event) => {
                  setSelectedId(null);

                  setPageSize(
                    Number(
                      event.target.value,
                    ),
                  );

                  setPage(1);
                }}
              >
                <option value="5">
                  5 / page
                </option>

                <option value="10">
                  10 / page
                </option>

                <option value="20">
                  20 / page
                </option>
              </select>

              <button
                type="button"
                aria-label="Previous page"
                disabled={
                  loading || page <= 1
                }
                onClick={() => {
                  setSelectedId(null);

                  setPage(
                    (value) => value - 1,
                  );
                }}
              >
                ‹
              </button>

              <span>
                {page}/{totalPages}
              </span>

              <button
                type="button"
                aria-label="Next page"
                disabled={
                  loading ||
                  page >= totalPages
                }
                onClick={() => {
                  setSelectedId(null);

                  setPage(
                    (value) => value + 1,
                  );
                }}
              >
                ›
              </button>
            </div>
          </footer>

          <div className="df-team-directory-note">
            <AriesIcon
              name="shield"
              size={16}
            />

            Account permissions are enforced by
            the backend. Search and filters
            apply to the current page.
          </div>
        </section>

        {/* Create employee modal */}

        {showForm && (
          <TeamModal
            title="Create Employee Account"
            onClose={closeForm}
            busy={creating}
          >
            <p className="df-team-modal-description">
              Create a new employee account
              within your company workspace.
            </p>

            {createError && (
              <div
                className="aries-alert aries-alert--error"
                role="alert"
              >
                <AriesIcon
                  name="info"
                  size={18}
                />

                {createError}
              </div>
            )}

            <form
              className="df-team-form"
              onSubmit={createEmployee}
              noValidate
            >
              <div className="df-team-field">
                <label htmlFor="emp-name">
                  Full Name
                </label>

                <input
                  id="emp-name"
                  autoComplete="off"
                  maxLength={150}
                  placeholder="Employee name"
                  value={form.full_name}
                  disabled={creating}
                  aria-invalid={
                    !!fieldErrors.full_name
                  }
                  onChange={(event) =>
                    update(
                      "full_name",
                      event.target.value,
                    )
                  }
                />

                {fieldErrors.full_name && (
                  <small>
                    {fieldErrors.full_name}
                  </small>
                )}
              </div>

              <div className="df-team-field">
                <label htmlFor="emp-email">
                  Email Address
                </label>

                <input
                  id="emp-email"
                  type="email"
                  autoComplete="off"
                  placeholder="employee@company.com"
                  value={form.email}
                  disabled={creating}
                  aria-invalid={
                    !!fieldErrors.email
                  }
                  onChange={(event) =>
                    update(
                      "email",
                      event.target.value,
                    )
                  }
                />

                {fieldErrors.email && (
                  <small>
                    {fieldErrors.email}
                  </small>
                )}
              </div>

              <div className="df-team-field">
                <label htmlFor="emp-password">
                  Temporary Password
                </label>

                <input
                  id="emp-password"
                  type="password"
                  autoComplete="new-password"
                  maxLength={128}
                  placeholder="8–128 characters"
                  value={form.password}
                  disabled={creating}
                  aria-invalid={
                    !!fieldErrors.password
                  }
                  onChange={(event) =>
                    update(
                      "password",
                      event.target.value,
                    )
                  }
                />

                {fieldErrors.password && (
                  <small>
                    {fieldErrors.password}
                  </small>
                )}
              </div>

              <div className="df-team-field">
                <label htmlFor="emp-confirm">
                  Confirm Password
                </label>

                <input
                  id="emp-confirm"
                  type="password"
                  autoComplete="new-password"
                  maxLength={128}
                  placeholder="Repeat password"
                  value={form.confirmPassword}
                  disabled={creating}
                  aria-invalid={
                    !!fieldErrors.confirmPassword
                  }
                  onChange={(event) =>
                    update(
                      "confirmPassword",
                      event.target.value,
                    )
                  }
                />

                {fieldErrors.confirmPassword && (
                  <small>
                    {fieldErrors.confirmPassword}
                  </small>
                )}
              </div>

              <div className="df-team-modal-actions">
                <button
                  type="button"
                  className="df-team-btn"
                  onClick={closeForm}
                  disabled={creating}
                >
                  Cancel
                </button>

                <button
                  type="submit"
                  className="df-team-btn df-team-btn-primary"
                  disabled={creating}
                >
                  {creating
                    ? "Creating..."
                    : "Create Account"}
                </button>
              </div>
            </form>
          </TeamModal>
        )}

        {/* View user modal */}

        {selected && (
          <TeamModal
            title="Account Information"
            onClose={() =>
              setSelectedId(null)
            }
          >
            <div className="df-team-detail-profile">
              <span className="df-team-avatar df-team-avatar-large">
                {initials(
                  selected.full_name,
                )}
              </span>

              <div>
                <h3>
                  {selected.full_name}
                </h3>

                <p>{selected.email}</p>
              </div>
            </div>

            <dl className="df-team-details">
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
                <dd>
                  {selected.role === "ADMIN"
                    ? "Company Administrator"
                    : "Employee"}
                </dd>
              </div>

              <div>
                <dt>Account status</dt>

                <dd>
                  <span
                    className={`df-team-status ${
                      selected.is_active
                        ? "df-team-status-active"
                        : "df-team-status-inactive"
                    }`}
                  >
                    {selected.is_active
                      ? "Active"
                      : "Inactive"}
                  </span>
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
                <dd>{selected.company_id}</dd>
              </div>
            </dl>

            <div className="df-team-detail-note">
              <AriesIcon
                name="shield"
                size={17}
              />

              Account permissions are enforced
              by the backend.
            </div>

            <div className="df-team-modal-actions">
              <button
                type="button"
                className="df-team-btn"
                onClick={() =>
                  setSelectedId(null)
                }
              >
                Close
              </button>
            </div>
          </TeamModal>
        )}
      </div>
    </AriesWorkspace>
  );
}