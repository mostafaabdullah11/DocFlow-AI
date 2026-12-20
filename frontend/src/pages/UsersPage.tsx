import { useUiText } from "../context/LanguageContext";
import { useEffect, useRef, useState } from "react";

import type {
  FormEvent,
  ReactNode,
} from "react";

import { Navigate } from "react-router-dom";

import { useAuth } from "../context/AuthContext";
import authService from "../services/authService";

import {
  canManageUsers,
  canManageAdmins,
} from "../types/auth";

import type {
  EmployeeDetails,
  AssignableUserRole,
  UserRole,
  EmployeeStatus,
  CreateEmployeeRequest,
} from "../types/auth";

import AriesWorkspace from "../components/layout/AriesWorkspace";
import AriesIcon from "../components/common/AriesIcon";
import "../styles/team-v25.css";


// ==========================================
// TYPES
// ==========================================

type FormFields = {
  full_name: string;
  email: string;
  role: AssignableUserRole;
  approval_limit: string;
};

type FormErrors = Partial<
  Record<keyof FormFields, string>
>;

type EditFields = {
  full_name: string;
  role: AssignableUserRole;
  approval_limit: string;
};

type TemporaryCredential = {
  email: string;
  password: string;
};


// ==========================================
// DEFAULT VALUES
// ==========================================

const initial: FormFields = {
  full_name: "",
  email: "",
  role: "EMPLOYEE",
  approval_limit: "",
};

const ROLE_LABELS: Record<UserRole, string> = {
  OWNER: "Company Owner",
  ADMIN: "Company Administrator",
  MANAGER: "Manager",
  EMPLOYEE: "Employee",
};


// ==========================================
// HELPERS
// ==========================================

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

function validApprovalLimit(value: string): boolean {

  return /^\d{1,12}(\.\d{1,2})?$/.test(
    value.trim()
  );
}

function validName(value: string): boolean {

  const length = value.trim().length;

  return length >= 2 && length <= 150;
}


// ==========================================
// USERS PAGE
// ==========================================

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
  const uiText = useUiText();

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
            aria-label={uiText("Close dialog")}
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
  const uiText = useUiText();


  const {
    user,
    isAuthenticated,
    isInitializing,
  } = useAuth();

  const allowed = canManageUsers(user);

  const manageAdmins = canManageAdmins(user);


  // ========================================
  // DIRECTORY STATE
  // ========================================

  const [users, setUsers] =
    useState<EmployeeDetails[]>([]);

  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);

  const [loading, setLoading] = useState(true);

  const [error, setError] =
    useState<string | null>(null);

  const [refresh, setRefresh] = useState(0);

  const [selectedId, setSelectedId] =
    useState<string | null>(null);


  // ========================================
  // FILTER STATE
  // ========================================

  const [filter, setFilter] =
    useState<"ALL" | EmployeeStatus>("ALL");

  const [roleFilter, setRoleFilter] =
    useState<"ALL" | UserRole>("ALL");

  const [search, setSearch] = useState("");

  const [debouncedSearch, setDebouncedSearch] =
    useState("");


  // ========================================
  // CREATE EMPLOYEE STATE
  // ========================================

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


  // ========================================
  // EMPLOYEE MANAGEMENT STATE
  // ========================================

  const [editing, setEditing] =
    useState(false);

  const [editForm, setEditForm] =
    useState<EditFields>({
      full_name: "",
      role: "EMPLOYEE",
      approval_limit: "",
    });

  const [actionBusy, setActionBusy] =
    useState(false);

  const [actionError, setActionError] =
    useState<string | null>(null);

  const [success, setSuccess] =
    useState<string | null>(null);


  // ========================================
  // TEMPORARY CREDENTIAL STATE
  // Memory only. Never persist credentials.
  // ========================================

  const [credential, setCredential] =
    useState<TemporaryCredential | null>(null);

  const [copied, setCopied] =
    useState(false);

  const [copyError, setCopyError] =
    useState<string | null>(null);


  // ========================================
  // DEBOUNCE SERVER-SIDE SEARCH
  // ========================================

  useEffect(() => {

    const timer = setTimeout(() => {

      setDebouncedSearch(search.trim());
      setPage(1);

    }, 350);

    return () => clearTimeout(timer);

  }, [search]);


  // ========================================
  // CLEAR SENSITIVE UI STATE
  // ========================================

  useEffect(() => {

    setCredential(null);
    setCopied(false);
    setCopyError(null);

    setUsers([]);
    setTotal(0);
    setSelectedId(null);

    setShowForm(false);
    setForm(initial);
    setFieldErrors({});

    setEditing(false);
    setActionError(null);
    setSuccess(null);

    setPage(1);

  }, [user?.id, user?.company_id, allowed]);


  // ========================================
  // LOAD COMPANY EMPLOYEES
  // ========================================

  useEffect(() => {

    if (!allowed || !user?.company_id) {
      return;
    }

    let cancelled = false;

    setLoading(true);
    setError(null);

    authService
      .getCompanyUsers({

        page,

        page_size: pageSize,

        search:
          debouncedSearch || undefined,

        role:
          roleFilter === "ALL"
            ? undefined
            : roleFilter,

        status:
          filter === "ALL"
            ? undefined
            : filter,

      })
      .then((response) => {

        if (cancelled) return;

        const maxPage = Math.max(
          1,
          Math.ceil(response.total / pageSize)
        );

        if (page > maxPage) {

          setPage(maxPage);

          return;
        }

        setUsers(response.items);
        setTotal(response.total);

        setSelectedId((previous) =>

          response.items.some(
            (item) => item.id === previous,
          )
            ? previous
            : null

        );

      })
      .catch((requestError) => {

        if (cancelled) return;

        setError(message(requestError));
        setUsers([]);
        setTotal(0);
        setSelectedId(null);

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
    allowed,
    user?.id,
    user?.company_id,
    page,
    pageSize,
    debouncedSearch,
    roleFilter,
    filter,
    refresh,
  ]);


  // ========================================
  // SELECTED EMPLOYEE
  // ========================================

  const selected =
    users.find(
      (item) => item.id === selectedId
    ) ?? null;

  const canManageSelected = Boolean(

    allowed &&
    user &&
    selected &&

    selected.id !== user.id &&

    selected.role !== "OWNER" &&

    (
      selected.role !== "ADMIN" ||
      manageAdmins
    )

  );


  // ========================================
  // RESET EDIT STATE WHEN SELECTION CHANGES
  // ========================================

  useEffect(() => {

    setEditing(false);
    setActionError(null);

  }, [selectedId]);


  // ========================================
  // CREATE FORM UPDATE
  // ========================================

  function update<K extends keyof FormFields>(
    key: K,
    value: FormFields[K]
  ) {

    setForm((previous) => ({

      ...previous,

      [key]: value,

      ...(key === "role" &&
        value !== "MANAGER"
        ? { approval_limit: "" }
        : {}),

    }));

    setFieldErrors((previous) => ({

      ...previous,

      [key]: undefined,

      ...(key === "role"
        ? { approval_limit: undefined }
        : {}),

    }));

    setCreateError(null);
  }


  // ========================================
  // CREATE FORM VALIDATION
  // ========================================

  function validate(): boolean {

    const next: FormErrors = {};

    if (!validName(form.full_name)) {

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
      form.role === "ADMIN" &&
      !manageAdmins
    ) {

      next.role =
        "Only the company owner can create administrators.";
    }

    if (
      form.role === "MANAGER" &&
      !validApprovalLimit(form.approval_limit)
    ) {

      next.approval_limit =
        "Enter a non-negative amount with up to two decimal places.";
    }

    setFieldErrors(next);

    return Object.keys(next).length === 0;
  }


  // ========================================
  // REFRESH EMPLOYEE DIRECTORY
  // ========================================

  function reloadUsers() {

    setRefresh((value) => value + 1);
  }


  // ========================================
  // DISPLAY GENERATED CREDENTIAL
  // ========================================

  function showCredential(
    email: string,
    password: string
  ) {

    setCopied(false);
    setCopyError(null);

    setCredential({
      email,
      password,
    });
  }


  // ========================================
  // CREATE EMPLOYEE
  // ========================================

  async function createEmployee(
    event: FormEvent<HTMLFormElement>,
  ) {

    event.preventDefault();

    if (
      !allowed ||
      creating ||
      actionBusy ||
      credential ||
      !validate()
    ) {
      return;
    }

    setCreating(true);
    setCreateError(null);
    setSuccess(null);

    try {

      const identity = {
        full_name: form.full_name.trim(),
        email: form.email.trim().toLowerCase(),
      };

      const payload: CreateEmployeeRequest =

        form.role === "MANAGER"

          ? {
            ...identity,
            role: "MANAGER",
            approval_limit:
              form.approval_limit.trim(),
          }

          : {
            ...identity,
            role: form.role,
          };

      const created =
        await authService.createEmployee(payload);

      if (
        typeof created.temporary_password !== "string" ||
        !created.temporary_password
      ) {

        setShowForm(false);
        setForm(initial);

        reloadUsers();

        setSuccess(
          "The account was created, but the temporary password was not returned. Select the account and reset its password."
        );

        return;
      }

      showCredential(
        created.email,
        created.temporary_password
      );

      setSuccess(
        `${created.full_name} was created successfully.`,
      );

      setForm(initial);
      setFieldErrors({});
      setShowForm(false);

      setSearch("");
      setDebouncedSearch("");
      setFilter("ALL");
      setRoleFilter("ALL");
      setPage(1);

      reloadUsers();

    } catch (requestError) {

      setCreateError(
        message(requestError)
      );

    } finally {

      setCreating(false);

    }
  }


  // ========================================
  // EDIT EMPLOYEE
  // ========================================

  function beginEditing() {

    if (
      !selected ||
      !canManageSelected ||
      selected.role === "OWNER" ||
      actionBusy ||
      credential
    ) {
      return;
    }

    setActionError(null);

    setEditForm({

      full_name: selected.full_name,

      role: selected.role,

      approval_limit:
        selected.approval_limit ?? "",

    });

    setEditing(true);
  }


  async function saveEmployee(
    event: FormEvent<HTMLFormElement>
  ) {

    event.preventDefault();

    if (
      !selected ||
      !canManageSelected ||
      actionBusy ||
      credential
    ) {
      return;
    }

    setActionError(null);

    if (!validName(editForm.full_name)) {

      setActionError(
        "Name must contain 2–150 characters."
      );

      return;
    }

    if (
      editForm.role === "ADMIN" &&
      !manageAdmins
    ) {

      setActionError(
        "Only the owner can assign the administrator role."
      );

      return;
    }

    if (
      editForm.role === "MANAGER" &&
      !validApprovalLimit(
        editForm.approval_limit
      )
    ) {

      setActionError(
        "Managers require a valid approval limit."
      );

      return;
    }

    const changes: {
      full_name?: string;
      role?: AssignableUserRole;
      approval_limit?: string | null;
    } = {};

    if (
      editForm.full_name.trim() !==
      selected.full_name
    ) {

      changes.full_name =
        editForm.full_name.trim();
    }

    if (editForm.role !== selected.role) {

      changes.role = editForm.role;
    }

    if (editForm.role === "MANAGER") {

      if (
        selected.approval_limit === null ||
        selected.approval_limit === undefined ||
        Number(editForm.approval_limit) !==
        Number(selected.approval_limit)
      ) {

        changes.approval_limit =
          editForm.approval_limit.trim();
      }

    } else if (
      selected.role === "MANAGER" ||
      selected.approval_limit != null
    ) {

      changes.approval_limit = null;

    }

    if (Object.keys(changes).length === 0) {

      setEditing(false);

      return;
    }

    setActionBusy(true);
    setSuccess(null);

    try {

      const updated =
        await authService.updateEmployee(
          selected.id,
          changes
        );

      setSuccess(
        `${updated.full_name} was updated successfully.`
      );

      setEditing(false);

      reloadUsers();

    } catch (requestError) {

      setActionError(
        message(requestError)
      );

    } finally {

      setActionBusy(false);

    }
  }


  // ========================================
  // ACTIVATE / DEACTIVATE EMPLOYEE
  // ========================================

  async function toggleEmployeeStatus() {

    if (
      !selected ||
      !canManageSelected ||
      actionBusy ||
      credential
    ) {
      return;
    }

    const nextStatus =
      !selected.is_active;

    const confirmed = window.confirm(

      nextStatus

        ? `Activate ${selected.full_name}'s account?`

        : `Deactivate ${selected.full_name}'s account? Existing sessions will be revoked.`

    );

    if (!confirmed) return;

    setActionBusy(true);
    setActionError(null);
    setSuccess(null);

    try {

      await authService.updateEmployeeStatus(
        selected.id,
        {
          is_active: nextStatus,
        }
      );

      setSuccess(

        nextStatus

          ? "Account activated successfully."

          : "Account deactivated successfully."

      );

      reloadUsers();

    } catch (requestError) {

      setActionError(
        message(requestError)
      );

    } finally {

      setActionBusy(false);

    }
  }


  // ========================================
  // RESET EMPLOYEE PASSWORD
  // ========================================

  async function resetPassword() {

    if (
      !selected ||
      !canManageSelected ||
      actionBusy ||
      credential
    ) {
      return;
    }

    const confirmed = window.confirm(

      `Reset the password for ${selected.full_name}? Existing sessions will be revoked and a new temporary password will be generated.`

    );

    if (!confirmed) return;

    setActionBusy(true);
    setActionError(null);
    setSuccess(null);

    try {

      const result =
        await authService.resetEmployeePassword(
          selected.id
        );

      showCredential(
        selected.email,
        result.temporary_password
      );

      setSuccess(
        "Password reset successfully."
      );

      reloadUsers();

    } catch (requestError) {

      setActionError(
        message(requestError)
      );

    } finally {

      setActionBusy(false);

    }
  }


  // ========================================
  // REVOKE EMPLOYEE SESSIONS
  // ========================================

  async function revokeSessions() {

    if (
      !selected ||
      !canManageSelected ||
      actionBusy ||
      credential
    ) {
      return;
    }

    const confirmed = window.confirm(

      `Revoke all sessions for ${selected.full_name}? They will need to sign in again.`

    );

    if (!confirmed) return;

    setActionBusy(true);
    setActionError(null);
    setSuccess(null);

    try {

      await authService.revokeEmployeeSessions(
        selected.id
      );

      setSuccess(
        "Employee sessions revoked successfully."
      );

    } catch (requestError) {

      setActionError(
        message(requestError)
      );

    } finally {

      setActionBusy(false);

    }
  }


  // ========================================
  // COPY TEMPORARY PASSWORD
  // ========================================

  async function copyPassword() {

    if (!credential) return;

    setCopyError(null);

    try {

      await navigator.clipboard.writeText(
        credential.password
      );

      setCopied(true);

    } catch {

      setCopyError(
        "Clipboard access failed. Select and copy the password manually."
      );

    }
  }


  function dismissCredential() {

    setCredential(null);
    setCopied(false);
    setCopyError(null);
  }


  // ========================================
  // AUTHORIZATION GUARDS
  // ========================================

  if (isInitializing) {

    return (

      <div
        className="aries-full-loading"
        role="status"
      >

        <span className="aries-spinner" />{uiText("Checking your account...")}</div>
    );
  }

  if (!isAuthenticated || !user) {

    return <Navigate to="/login" replace />;
  }

  if (!allowed) {

    return <Navigate to="/dashboard" replace />;
  }


  // ========================================
  // PAGINATION AND STATISTICS
  // ========================================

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

  const busy =
    creating ||
    actionBusy ||
    credential !== null;

  const managementDisabled =
    busy || loading || error !== null;

  function closeForm() {
    if (creating) return;
    setShowForm(false);
    setForm(initial);
    setFieldErrors({});
    setCreateError(null);
  }

  function metricValue(value: number) {
    return loading || error ? "—" : value;
  }


  return (

    <AriesWorkspace

      active="users"

      title={uiText("Team Management")}
      description={uiText("Manage your company team directory.")}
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
            >{uiText("Dismiss")}</button>
          </div>
        )}

        {/* Statistics */}

        <section
          className="df-team-metrics"
          aria-label={uiText("Company user information")}
        >
          <TeamMetric
            label={uiText("Team members")}
            value={metricValue(total)}
            description={uiText("Company accounts")}
          />

          <TeamMetric
            label={uiText("Administrators")}
            value={metricValue(countAdmins)}
            description={uiText("Admins on this page")}
          />

          <TeamMetric
            label={uiText("Inactive")}
            value={metricValue(inactiveOnPage)}
            description={uiText("Sign-in disabled · current page")}
          />

          <TeamMetric
            label={uiText("Active")}
            value={metricValue(activeOnPage)}
            description={uiText("Active accounts · current page")}
          />
        </section>

        {/* Company Team Directory */}

        <section className="df-team-directory">
          <header className="df-team-directory-header">
            <div>
              <h2>{uiText("Company Team Directory")}</h2>

              <p>{uiText("Manage employees and view role-based account permissions.")}</p>

            </div>

            <button
              type="button"
              className="df-team-btn df-team-btn-primary"
              disabled={managementDisabled}
              onClick={() => {
                setShowForm(true);
                setCreateError(null);
                setSuccess(null);
              }}
            >
              <AriesIcon
                name="plus"
                size={16}
              />{uiText("Add Employee")}</button>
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
                aria-label={uiText("Search company users")}
                placeholder={uiText("Search name or email")}
                value={search}

                disabled={busy}

                onChange={(event) =>
                  setSearch(
                    event.target.value,
                  )
                }

              />

            </label>

            <select
              id="team-status-filter"
              aria-label={uiText("Account status")}
              value={filter}
              disabled={busy}
              onChange={(event) => {
                setFilter(event.target.value as "ALL" | EmployeeStatus);
                setPage(1);
                setSelectedId(null);
              }}
            >
              <option value="ALL">{uiText("All account states")}</option>

              <option value="ACTIVE">{uiText("Active")}</option>

              <option value="INACTIVE">{uiText("Inactive")}</option>
            </select>
            <select aria-label={uiText("Account role")} value={roleFilter} disabled={busy}
              onChange={(event) => {
                setRoleFilter(event.target.value as "ALL" | UserRole);
                setPage(1);
                setSelectedId(null);
              }}>
              <option value="ALL">{uiText("All roles")}</option>
              {Object.entries(ROLE_LABELS).map(([role, label]) => (
                <option key={role} value={role}>{label}</option>
              ))}
            </select>
          </div>


          {/* DIRECTORY ERROR */}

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
              >{uiText("Retry")}</button>

            </div>

          )}

          {/* Directory table */}

          <div className="df-team-table-scroll">
            <table className="df-team-table">
              <thead>
                <tr>
                  <th>{uiText("User")}</th>
                  <th>{uiText("Role")}</th>
                  <th>{uiText("Account status")}</th>
                  <th>{uiText("Joined")}</th>

                  <th className="df-team-actions-cell">{uiText("Actions")}</th>
                </tr>
              </thead>

              <tbody>
                {loading ? (
                  <tr>
                    <td
                      colSpan={5}
                      className="df-team-empty"
                    >{uiText("Loading company users...")}</td>
                  </tr>
                ) : error ? (
                  <tr>
                    <td
                      colSpan={5}
                      className="df-team-empty"
                    >{uiText("Unable to load company users.")}</td>
                  </tr>
                ) : users.length === 0 ? (
                  <tr>
                    <td
                      colSpan={5}
                      className="df-team-empty"
                    >{uiText("No users match these filters.")}</td>
                  </tr>
                ) : (
                  users.map((member) => (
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
                                  {" "}{uiText("(You)")}</span>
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
                          {ROLE_LABELS[member.role]}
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
                            ? uiText("Active")
                            : uiText("Inactive")}
                        </span>
                      </td>

                      <td className="df-team-date">
                        {date(member.created_at)}
                      </td>

                      <td className="df-team-actions-cell">
                        <button
                          type="button"
                          className="df-team-btn df-team-btn-small"
                          disabled={busy}
                          onClick={() =>
                            setSelectedId(
                              member.id,
                            )
                          }
                        >
                          <AriesIcon
                            name="eye"
                            size={15}
                          />{uiText("View")}</button>
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>

          {/* Pagination */}

          <footer className="df-team-pagination">
            <span>{uiText("Showing ")}{start}–{end}{uiText(" of ")}{total}
            </span>

            <div className="df-team-pagination-actions">
              <select

                aria-label={uiText("Users per page")}

                value={pageSize}

                disabled={loading || busy}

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
                <option value="5">{uiText("5 / page")}</option>

                <option value="10">{uiText("10 / page")}</option>

                <option value="20">{uiText("20 / page")}</option>
              </select>

              <button

                type="button"
                aria-label={uiText("Previous page")}
                disabled={
                  loading || busy || page <= 1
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
                aria-label={uiText("Next page")}
                disabled={
                  loading ||
                  busy ||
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
            />{uiText("Account permissions are enforced by the backend. Search and filters apply to the company directory.")}</div>
        </section>

        {/* Create employee modal */}

        {showForm && (
          <TeamModal
            title={uiText("Create Employee Account")}
            onClose={closeForm}
            busy={creating}
          >
            <p className="df-team-modal-description">{uiText("Create a new employee account within your company workspace.")}</p>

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
                <label htmlFor="emp-name">{uiText("Full Name")}</label>

                <input
                  id="emp-name"
                  autoComplete="off"
                  maxLength={150}
                  placeholder={uiText("Employee name")}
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
                <label htmlFor="emp-email">{uiText("Email Address")}</label>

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
                <label htmlFor="emp-role">{uiText("Role")}</label>
                <select id="emp-role" className="df-team-btn" value={form.role} disabled={creating}
                  aria-invalid={!!fieldErrors.role}
                  onChange={(event) => update("role", event.target.value as AssignableUserRole)}>
                  <option value="EMPLOYEE">{uiText("Employee")}</option>
                  <option value="MANAGER">{uiText("Manager")}</option>
                  {manageAdmins && <option value="ADMIN">{uiText("Company Administrator")}</option>}
                </select>
                {fieldErrors.role && <small>{fieldErrors.role}</small>}
              </div>
              {form.role === "MANAGER" && (
                <div className="df-team-field">
                  <label htmlFor="emp-limit">{uiText("Approval limit")}</label>
                  <input id="emp-limit" inputMode="decimal" value={form.approval_limit}
                    disabled={creating} aria-invalid={!!fieldErrors.approval_limit}
                    onChange={(event) => update("approval_limit", event.target.value)} />
                  {fieldErrors.approval_limit && <small>{fieldErrors.approval_limit}</small>}
                </div>
              )}
              <p className="df-team-modal-description">{uiText("A temporary password is generated by the server and shown once after creation.")}</p>

              <div className="df-team-modal-actions">
                <button
                  type="button"
                  className="df-team-btn"
                  onClick={closeForm}
                  disabled={creating}
                >{uiText("Cancel")}</button>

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

        {selected && !credential && !showForm && (
          <TeamModal
            title={uiText("Account Information")}
            onClose={() => setSelectedId(null)}
            busy={actionBusy}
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
                <dt>{uiText("Full name")}</dt>
                <dd>{selected.full_name}</dd>
              </div>

              <div>
                <dt>{uiText("Email address")}</dt>
                <dd>{selected.email}</dd>
              </div>

              <div>
                <dt>{uiText("Role")}</dt>
                <dd>
                  {ROLE_LABELS[selected.role]}
                </dd>
              </div>

              <div>
                <dt>{uiText("Account status")}</dt>

                <dd>
                  <span
                    className={`df-team-status ${
                      selected.is_active
                        ? "df-team-status-active"
                        : "df-team-status-inactive"
                    }`}
                  >
                    {selected.is_active
                      ? uiText("Active")
                      : uiText("Inactive")}
                  </span>
                </dd>
              </div>

              <div>
                <dt>{uiText("Joined")}</dt>
                <dd>
                  {date(selected.created_at)}
                </dd>
              </div>

              <div>
                <dt>{uiText("Company ID")}</dt>
                <dd>{selected.company_id}</dd>
              </div>
            </dl>

            {selected.role === "MANAGER" && (
              <dl className="df-team-details"><div><dt>{uiText("Approval limit")}</dt><dd>{selected.approval_limit ?? "Not set"}</dd></div></dl>
            )}
            {actionError && <div className="aries-alert aries-alert--error" role="alert">{actionError}</div>}
            {success && <div className="aries-alert aries-alert--success" role="status">{success}</div>}
            {canManageSelected && editing ? (
              <form className="df-team-form" onSubmit={saveEmployee} noValidate>
                <div className="df-team-field">
                  <label htmlFor="edit-name">{uiText("Full name")}</label>
                  <input id="edit-name" value={editForm.full_name} maxLength={150} disabled={actionBusy}
                    onChange={(event) => setEditForm(previous => ({ ...previous, full_name: event.target.value }))} />
                </div>
                <div className="df-team-field">
                  <label htmlFor="edit-role">{uiText("Role")}</label>
                  <select id="edit-role" className="df-team-btn" value={editForm.role} disabled={actionBusy}
                    onChange={(event) => {
                      const role = event.target.value as AssignableUserRole;
                      setEditForm(previous => ({ ...previous, role, approval_limit: role === "MANAGER" ? previous.approval_limit : "" }));
                    }}>
                    <option value="EMPLOYEE">{uiText("Employee")}</option>
                    <option value="MANAGER">{uiText("Manager")}</option>
                    {manageAdmins && <option value="ADMIN">{uiText("Company Administrator")}</option>}
                  </select>
                </div>
                {editForm.role === "MANAGER" && (
                  <div className="df-team-field">
                    <label htmlFor="edit-limit">{uiText("Approval limit")}</label>
                    <input id="edit-limit" inputMode="decimal" value={editForm.approval_limit} disabled={actionBusy}
                      onChange={(event) => setEditForm(previous => ({ ...previous, approval_limit: event.target.value }))} />
                  </div>
                )}
                <div className="df-team-modal-actions">
                  <button type="button" className="df-team-btn" disabled={actionBusy} onClick={() => setEditing(false)}>{uiText("Cancel edit")}</button>
                  <button type="submit" className="df-team-btn df-team-btn-primary" disabled={actionBusy}>{actionBusy ? "Saving..." : "Save changes"}</button>
                </div>
              </form>
            ) : canManageSelected ? (
              <div className="df-team-form">
                <button type="button" className="df-team-btn" disabled={managementDisabled} onClick={beginEditing}>{uiText("Edit account")}</button>
                <button type="button" className="df-team-btn" disabled={managementDisabled} onClick={() => void toggleEmployeeStatus()}>{selected.is_active ? "Deactivate account" : "Activate account"}</button>
                <button type="button" className="df-team-btn" disabled={managementDisabled} onClick={() => void resetPassword()}>{uiText("Reset password")}</button>
                <button type="button" className="df-team-btn" disabled={managementDisabled} onClick={() => void revokeSessions()}>{uiText("Revoke all sessions")}</button>
              </div>
            ) : (
              <p className="df-team-modal-description">{uiText("You do not have permission to manage this account.")}</p>
            )}

            <div className="df-team-detail-note">
              <AriesIcon
                name="shield"
                size={17}
              />{uiText("Account permissions are enforced by the backend.")}</div>

            <div className="df-team-modal-actions">
              <button
                type="button"
                className="df-team-btn"
                disabled={actionBusy}
                onClick={() =>
                  setSelectedId(null)
                }
              >{uiText("Close")}</button>
            </div>
          </TeamModal>
        )}
        {credential && (
          <TeamModal title={uiText("Temporary password")} onClose={dismissCredential}>
            <p className="df-team-modal-description">{uiText("Share this password securely with the employee. It will not be shown again after closing.")}</p>
            <div className="df-team-form">
              <div className="df-team-field"><label htmlFor="credential-email">{uiText("Email")}</label><input id="credential-email" readOnly value={credential.email} /></div>
              <div className="df-team-field"><label htmlFor="credential-password">{uiText("Temporary password")}</label><input id="credential-password" autoComplete="off" readOnly value={credential.password} /></div>
              {copyError && <p role="alert">{copyError}</p>}
              <div className="df-team-modal-actions">
                <button type="button" className="df-team-btn" onClick={() => void copyPassword()}>{copied ? "Copied" : "Copy password"}</button>
                <button type="button" className="df-team-btn df-team-btn-primary" onClick={dismissCredential}>{uiText("Done")}</button>
              </div>
            </div>
          </TeamModal>
        )}
      </div>
    </AriesWorkspace>

  );
}