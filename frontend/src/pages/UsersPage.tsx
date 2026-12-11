
import { useEffect, useState } from "react";
import type { FormEvent } from "react";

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

export default function UsersPage() {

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


  // ========================================
  // FILTER STATE
  // ========================================

  const [filter, setFilter] =
    useState<"ALL" | EmployeeStatus>("ALL");

  const [roleFilter, setRoleFilter] =
    useState<"ALL" | UserRole>("ALL");

  const [search, setSearch] =
    useState("");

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
            (item) => item.id === previous
          )
            ? previous
            : response.items[0]?.id ?? null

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
        form.email.trim()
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
    event: FormEvent<HTMLFormElement>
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
        `${created.full_name} was created successfully.`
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

        <span className="aries-spinner" />

        Checking your account...

      </div>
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

  const busy =
    creating ||
    actionBusy ||
    credential !== null;

  const managementDisabled =
    busy || loading || error !== null;


  // ========================================
  // PAGE UI
  // ========================================

  return (

    <AriesWorkspace

      active="users"

      title="Team Management"

      description="Manage people, permissions and accounts in your company."

      action={

        <button

          type="button"

          className="aries-btn aries-btn--primary"

          disabled={busy}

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


      {/* SUCCESS MESSAGE */}

      {success && (

        <div
          className="aries-alert aries-alert--success"
          role="status"
        >

          <AriesIcon name="check" size={18} />

          {success}

        </div>

      )}


      {/* TEMPORARY CREDENTIAL PANEL */}

      {credential && (

        <section
          className="aries-panel aries-create-panel"
          aria-label="Temporary employee password"
        >

          <div className="aries-panel-header">

            <div>

              <span className="aries-eyebrow">
                CONFIDENTIAL CREDENTIAL
              </span>

              <h3>Temporary password</h3>

              <p>
                Share this password securely with the
                employee. They must change it before
                signing in.
              </p>

            </div>

          </div>

          <div className="aries-form">

            <div className="aries-field">

              <label htmlFor="credential-email">
                Employee email
              </label>

              <input
                id="credential-email"
                className="aries-text-input"
                value={credential.email}
                readOnly
              />

            </div>

            <div className="aries-field">

              <label htmlFor="credential-password">
                Temporary password
              </label>

              <input
                id="credential-password"
                className="aries-text-input"
                value={credential.password}
                autoComplete="off"
                spellCheck={false}
                readOnly
              />

            </div>

            <div className="aries-inline-note">

              <AriesIcon name="shield" size={18} />

              <span>
                This password cannot be retrieved after
                closing this panel. If it is lost,
                reset the employee's password again.
              </span>

            </div>

            {copyError && (

              <div
                className="aries-alert aries-alert--error"
                role="alert"
              >

                {copyError}

              </div>

            )}

            <div className="aries-form-actions">

              <button

                type="button"

                className="aries-btn aries-btn--primary"

                onClick={() => {
                  void copyPassword();
                }}

              >

                {copied
                  ? "Copied"
                  : "Copy password"}

              </button>

              <button

                type="button"

                className="aries-btn aries-btn--outline"

                onClick={dismissCredential}

              >

                Close credential

              </button>

            </div>

          </div>

        </section>

      )}


      {/* STATISTICS */}

      <section
        className="aries-stat-grid"
        aria-label="Company user information"
      >

        <article className="aries-stat">

          <div className="aries-stat-label">

            Matching accounts

            <span>
              <AriesIcon name="users" size={19} />
            </span>

          </div>

          <strong>

            {loading
              ? "…"
              : error
                ? "—"
                : total}

          </strong>

          <p>Users matching the current filters</p>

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


      {/* CREATE EMPLOYEE FORM */}

      {showForm && (

        <section className="aries-panel aries-create-panel">

          <div className="aries-panel-header">

            <div>

              <span className="aries-eyebrow">
                NEW TEAM MEMBER
              </span>

              <h3>Create employee account</h3>

              <p>
                Create a company account with a
                securely generated temporary password.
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
                  update(
                    "full_name",
                    event.target.value
                  )
                }

                aria-invalid={
                  !!fieldErrors.full_name
                }

                disabled={busy}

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
                  update(
                    "email",
                    event.target.value
                  )
                }

                aria-invalid={
                  !!fieldErrors.email
                }

                disabled={busy}

              />

              {fieldErrors.email && (

                <small className="aries-field-error">

                  {fieldErrors.email}

                </small>

              )}

            </div>


            <div className="aries-field">

              <label htmlFor="emp-role">
                Role
              </label>

              <select

                id="emp-role"

                className="aries-text-input"

                value={form.role}

                onChange={(event) =>
                  update(
                    "role",
                    event.target.value as AssignableUserRole
                  )
                }

                disabled={busy}

              >

                <option value="EMPLOYEE">
                  Employee
                </option>

                <option value="MANAGER">
                  Manager
                </option>

                {manageAdmins && (

                  <option value="ADMIN">
                    Administrator
                  </option>

                )}

              </select>

              {fieldErrors.role && (

                <small className="aries-field-error">

                  {fieldErrors.role}

                </small>

              )}

            </div>


            {form.role === "MANAGER" && (

              <div className="aries-field">

                <label htmlFor="emp-approval-limit">
                  Approval limit
                </label>

                <input

                  id="emp-approval-limit"

                  className="aries-text-input"

                  type="text"

                  inputMode="decimal"

                  maxLength={15}

                  placeholder="0.00"

                  value={form.approval_limit}

                  onChange={(event) =>
                    update(
                      "approval_limit",
                      event.target.value
                    )
                  }

                  aria-invalid={
                    !!fieldErrors.approval_limit
                  }

                  disabled={busy}

                />

                {fieldErrors.approval_limit && (

                  <small className="aries-field-error">

                    {fieldErrors.approval_limit}

                  </small>

                )}

              </div>

            )}


            <div className="aries-inline-note">

              <AriesIcon name="shield" size={18} />

              <span>
                A temporary password will be generated
                automatically by the server.
              </span>

            </div>


            <div className="aries-form-actions">

              <button

                type="submit"

                className="aries-btn aries-btn--primary"

                disabled={busy}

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


      {/* EMPLOYEE DIRECTORY */}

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


          {/* SEARCH AND FILTERS */}

          <div className="aries-people-filter">

            <label

              className="aries-search"

              htmlFor="people-search"

            >

              <AriesIcon name="search" size={16} />

              <input

                id="people-search"

                placeholder="Search company users..."

                maxLength={150}

                value={search}

                disabled={busy}

                onChange={(event) =>
                  setSearch(event.target.value)
                }

              />

            </label>


            <select

              className="aries-text-input"

              aria-label="Filter users by role"

              value={roleFilter}

              disabled={busy}

              onChange={(event) => {

                setRoleFilter(
                  event.target.value as "ALL" | UserRole
                );

                setPage(1);

              }}

            >

              <option value="ALL">
                All roles
              </option>

              <option value="OWNER">
                Owner
              </option>

              <option value="ADMIN">
                Administrator
              </option>

              <option value="MANAGER">
                Manager
              </option>

              <option value="EMPLOYEE">
                Employee
              </option>

            </select>


            <div

              className="aries-tabs"

              role="group"

              aria-label="Filter users by account status"

            >

              {(
                [
                  ["ALL", "All"],
                  ["ACTIVE", "Active"],
                  ["INACTIVE", "Inactive"],
                ] as const
              ).map(([value, label]) => (

                <button

                  key={value}

                  type="button"

                  className={
                    filter === value
                      ? "is-active"
                      : ""
                  }

                  aria-pressed={
                    filter === value
                  }

                  disabled={busy}

                  onClick={() => {

                    setFilter(value);
                    setPage(1);

                  }}

                >

                  {label}

                </button>

              ))}

            </div>

          </div>


          {/* DIRECTORY ERROR */}

          {error && (

            <div
              className="aries-alert aries-alert--error"
              role="alert"
            >

              {error}

              <button
                type="button"
                onClick={reloadUsers}
              >

                Retry

              </button>

            </div>

          )}


          {/* USER LIST */}

          <div

            className="aries-person-list"

            aria-live="polite"

          >

            {loading ? (

              <div className="aries-empty">

                Loading company users...

              </div>

            ) : !error && users.length === 0 ? (

              <div className="aries-empty">

                No users match the current filters.

              </div>

            ) : (

              users.map((listedUser) => (

                <button

                  type="button"

                  key={listedUser.id}

                  disabled={busy}

                  onClick={() =>
                    setSelectedId(listedUser.id)
                  }

                  className={`aries-person ${selected?.id === listedUser.id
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

                    <small>

                      {ROLE_LABELS[listedUser.role]}

                    </small>

                  </span>

                  <span

                    className={`aries-presence ${listedUser.is_active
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


          {/* PAGINATION */}

          <div className="aries-paginator">

            <div>

              Showing {start}–{end} of {total}

            </div>

            <div className="aries-paginator-actions">

              <select

                aria-label="Users per page"

                value={pageSize}

                disabled={loading || busy}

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

                <option value="50">50 / page</option>

              </select>

              <button

                type="button"

                disabled={
                  loading ||
                  busy ||
                  page <= 1
                }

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
                  busy ||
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


        {/* SELECTED EMPLOYEE DETAILS */}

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

                  {ROLE_LABELS[selected.role]}

                </span>

                <span

                  className={`aries-tag ${selected.is_active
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

                    <dt>Phone</dt>

                    <dd>

                      {selected.phone || "—"}

                    </dd>

                  </div>

                  {selected.role === "MANAGER" && (

                    <div>

                      <dt>Approval limit</dt>

                      <dd>

                        {selected.approval_limit ?? "—"}

                      </dd>

                    </div>

                  )}

                  <div>

                    <dt>Password status</dt>

                    <dd>

                      {selected.must_change_password

                        ? "Password change required"

                        : "Password configured"}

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


                {/* MANAGEMENT ERRORS */}

                {actionError && (

                  <div

                    className="aries-alert aries-alert--error"

                    role="alert"

                  >

                    {actionError}

                  </div>

                )}


                {/* EMPLOYEE MANAGEMENT ACTIONS */}

                {canManageSelected && !editing && (

                  <div className="aries-form">

                    <div className="aries-eyebrow">

                      ACCOUNT MANAGEMENT

                    </div>

                    <button

                      type="button"

                      className="aries-btn aries-btn--primary"

                      disabled={managementDisabled}

                      onClick={beginEditing}

                    >

                      Edit employee

                    </button>

                    <button

                      type="button"

                      className="aries-btn aries-btn--outline"

                      disabled={managementDisabled}

                      onClick={() => {
                        void toggleEmployeeStatus();
                      }}

                    >

                      {selected.is_active

                        ? "Deactivate account"

                        : "Activate account"}

                    </button>

                    <button

                      type="button"

                      className="aries-btn aries-btn--outline"

                      disabled={managementDisabled}

                      onClick={() => {
                        void resetPassword();
                      }}

                    >

                      Reset password

                    </button>

                    <button

                      type="button"

                      className="aries-btn aries-btn--outline"

                      disabled={managementDisabled}

                      onClick={() => {
                        void revokeSessions();
                      }}

                    >

                      Revoke all sessions

                    </button>

                    {actionBusy && (

                      <div role="status">

                        Processing request...

                      </div>

                    )}

                  </div>

                )}


                {/* EDIT EMPLOYEE FORM */}

                {canManageSelected && editing && (

                  <form

                    className="aries-form"

                    onSubmit={saveEmployee}

                    noValidate

                  >

                    <div className="aries-eyebrow">

                      EDIT EMPLOYEE

                    </div>

                    <div className="aries-field">

                      <label htmlFor="edit-emp-name">

                        Full name

                      </label>

                      <input

                        id="edit-emp-name"

                        className="aries-text-input"

                        maxLength={150}

                        value={editForm.full_name}

                        disabled={busy}

                        onChange={(event) =>

                          setEditForm((previous) => ({

                            ...previous,

                            full_name: event.target.value,

                          }))

                        }

                      />

                    </div>


                    <div className="aries-field">

                      <label htmlFor="edit-emp-role">

                        Role

                      </label>

                      <select

                        id="edit-emp-role"

                        className="aries-text-input"

                        value={editForm.role}

                        disabled={busy}

                        onChange={(event) => {

                          const role =
                            event.target.value as AssignableUserRole;

                          setEditForm((previous) => ({

                            ...previous,

                            role,

                            approval_limit:

                              role === "MANAGER"

                                ? previous.approval_limit

                                : "",

                          }));

                        }}

                      >

                        <option value="EMPLOYEE">

                          Employee

                        </option>

                        <option value="MANAGER">

                          Manager

                        </option>

                        {manageAdmins && (

                          <option value="ADMIN">

                            Administrator

                          </option>

                        )}

                      </select>

                    </div>


                    {editForm.role === "MANAGER" && (

                      <div className="aries-field">

                        <label htmlFor="edit-approval-limit">

                          Approval limit

                        </label>

                        <input

                          id="edit-approval-limit"

                          className="aries-text-input"

                          type="text"

                          inputMode="decimal"

                          maxLength={15}

                          value={editForm.approval_limit}

                          disabled={busy}

                          onChange={(event) =>

                            setEditForm((previous) => ({

                              ...previous,

                              approval_limit:
                                event.target.value,

                            }))

                          }

                        />

                      </div>

                    )}


                    <div className="aries-form-actions">

                      <button

                        type="submit"

                        className="aries-btn aries-btn--primary"

                        disabled={managementDisabled}

                      >

                        {actionBusy

                          ? "Saving..."

                          : "Save changes"}

                      </button>

                      <button

                        type="button"

                        className="aries-btn aries-btn--outline"

                        disabled={actionBusy}

                        onClick={() => {

                          setEditing(false);
                          setActionError(null);

                        }}

                      >

                        Cancel

                      </button>

                    </div>

                  </form>

                )}


                {/* SECURITY INFORMATION */}

                <div className="aries-inline-note">

                  <AriesIcon
                    name="shield"
                    size={18}
                  />

                  <span>

                    Account permissions are enforced
                    by the backend.

                    {!canManageSelected && (
                      " Management actions are restricted for this account."
                    )}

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
