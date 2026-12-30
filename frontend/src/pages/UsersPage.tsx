import { useEffect, useLayoutEffect, useRef, useState } from "react";
import type { FormEvent, ReactNode } from "react";
import { Navigate } from "react-router-dom";
import { useLanguage, useUiText } from "../context/LanguageContext";
import { useAuth } from "../context/AuthContext";
import authService from "../services/authService";
import { canManageUsers, canManageAdmins } from "../types/auth";
import type {
  EmployeeDetails,
  AssignableUserRole,
  UserRole,
  EmployeeStatus,
  CreateEmployeeRequest,
} from "../types/auth";
import AriesWorkspace from "../components/layout/AriesWorkspace";
import { TonedIcon, V22Icon, V22LoadingScreen } from "../components/ui";
import type { V22IconName, V22Tone } from "../components/ui";

type FormFields = {
  full_name: string;
  email: string;
  role: AssignableUserRole;
  approval_limit: string;
};

type FormErrors = Partial<Record<keyof FormFields, string>>;

type EditFields = {
  full_name: string;
  role: AssignableUserRole;
  approval_limit: string;
};

type TemporaryCredential = {
  email: string;
  password: string;
};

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

function roleBadgeClasses(role: UserRole): string {
  if (role === "OWNER")
    return "bg-indigo-50 text-indigo-700 border-indigo-200";
  if (role === "ADMIN")
    return "bg-blue-50 text-[#1D63ED] border-blue-200";
  if (role === "MANAGER")
    return "bg-sky-50 text-sky-700 border-sky-200";
  return "bg-slate-100 text-slate-700 border-slate-200";
}

function initials(name: string): string {
  return (
    name
      .trim()
      .split(/\s+/)
      .filter(Boolean)
      .slice(0, 2)
      .map((part) => part[0]?.toUpperCase() ?? "")
      .join("") || "U"
  );
}

function date(value: string | null | undefined, language: string): string {
  if (!value) return "—";
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime())
    ? "—"
    : parsed.toLocaleDateString(language === "ar" ? "ar-EG" : "en-US", {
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
  return /^\d{1,12}(\.\d{1,2})?$/.test(value.trim());
}

function validName(value: string): boolean {
  const length = value.trim().length;
  return length >= 2 && length <= 150;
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
  const uiText = useUiText();
  const dialogRef = useRef<HTMLDialogElement | null>(null);

  useLayoutEffect(() => {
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
      className="m-auto w-full max-w-lg rounded-2xl border border-[#EAECF0] bg-white p-0 text-[#101828] shadow-2xl backdrop:bg-slate-900/40 backdrop:backdrop-blur-[2px]"
      aria-label={title}
      onCancel={(event) => {
        event.preventDefault();
        if (!busy) {
          onClose();
        }
      }}
    >
      <div className="p-6 space-y-4">
        <div className="flex items-center justify-between gap-3 pb-3 border-b border-[#EAECF0]">
          <h3 className="text-[16.5px] font-bold text-[#101828]">{title}</h3>
          <button
            type="button"
            className="w-8 h-8 rounded-lg border border-[#EAECF0] bg-white hover:bg-[#F8FAFC] flex items-center justify-center text-[#667085]"
            aria-label={uiText("Close dialog")}
            disabled={busy}
            onClick={onClose}
          >
            <V22Icon name="close" size={16} />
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
  icon,
  tone,
}: {
  label: string;
  value: number | string;
  description: string;
  icon: V22IconName;
  tone: V22Tone;
}) {
  return (
    <article className="card-crisp p-5 flex items-start justify-between gap-3">
      <div className="min-w-0">
        <div className="text-[12.5px] font-semibold text-[#667085]">
          {label}
        </div>
        <strong className="mt-1.5 block text-[28px] font-extrabold tracking-tight text-[#101828] tabular-nums leading-tight">
          {value}
        </strong>
        <p className="mt-1 text-[12px] text-[#667085]">{description}</p>
      </div>
      <TonedIcon
        name={icon}
        tone={tone}
        className="!w-10 !h-10 !rounded-xl shrink-0"
      />
    </article>
  );
}

export default function UsersPage() {
  const { language } = useLanguage();
  const uiText = useUiText();
  const { user, isAuthenticated, isInitializing } = useAuth();

  const allowed = canManageUsers(user);
  const manageAdmins = canManageAdmins(user);

  const [users, setUsers] = useState<EmployeeDetails[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [refresh, setRefresh] = useState(0);
  const [selectedId, setSelectedId] = useState<string | null>(null);

  const [filter, setFilter] = useState<"ALL" | EmployeeStatus>("ALL");
  const [roleFilter, setRoleFilter] = useState<"ALL" | UserRole>("ALL");
  const [search, setSearch] = useState("");
  const [debouncedSearch, setDebouncedSearch] = useState("");

  const [showForm, setShowForm] = useState(false);
  const [form, setForm] = useState<FormFields>(initial);
  const [fieldErrors, setFieldErrors] = useState<FormErrors>({});
  const [creating, setCreating] = useState(false);
  const [createError, setCreateError] = useState<string | null>(null);

  const [editing, setEditing] = useState(false);
  const [editForm, setEditForm] = useState<EditFields>({
    full_name: "",
    role: "EMPLOYEE",
    approval_limit: "",
  });
  const [actionBusy, setActionBusy] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  const [credential, setCredential] = useState<TemporaryCredential | null>(
    null,
  );
  const [copied, setCopied] = useState(false);
  const [copyError, setCopyError] = useState<string | null>(null);

  useEffect(() => {
    const timer = setTimeout(() => {
      setDebouncedSearch(search.trim());
      setPage(1);
    }, 350);
    return () => clearTimeout(timer);
  }, [search]);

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
        search: debouncedSearch || undefined,
        role: roleFilter === "ALL" ? undefined : roleFilter,
        status: filter === "ALL" ? undefined : filter,
      })
      .then((response) => {
        if (cancelled) return;

        const maxPage = Math.max(1, Math.ceil(response.total / pageSize));
        if (page > maxPage) {
          setPage(maxPage);
          return;
        }

        setUsers(response.items);
        setTotal(response.total);
        setSelectedId((previous) =>
          response.items.some((item) => item.id === previous) ? previous : null,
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

  const selected = users.find((item) => item.id === selectedId) ?? null;

  const canManageSelected = Boolean(
    allowed &&
      user &&
      selected &&
      selected.id !== user.id &&
      selected.role !== "OWNER" &&
      (selected.role !== "ADMIN" || manageAdmins),
  );

  useEffect(() => {
    setEditing(false);
    setActionError(null);
  }, [selectedId]);

  function update<K extends keyof FormFields>(key: K, value: FormFields[K]) {
    setForm((previous) => ({
      ...previous,
      [key]: value,
      ...(key === "role" && value !== "MANAGER" ? { approval_limit: "" } : {}),
    }));
    setFieldErrors((previous) => ({
      ...previous,
      [key]: undefined,
      ...(key === "role" ? { approval_limit: undefined } : {}),
    }));
    setCreateError(null);
  }

  function validate(): boolean {
    const next: FormErrors = {};
    if (!validName(form.full_name)) {
      next.full_name = "Name must contain 2–150 characters.";
    }
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(form.email.trim())) {
      next.email = "Enter a valid email address.";
    }
    if (form.role === "ADMIN" && !manageAdmins) {
      next.role = "Only the company owner can create administrators.";
    }
    if (form.role === "MANAGER" && !validApprovalLimit(form.approval_limit)) {
      next.approval_limit =
        "Enter a non-negative amount with up to two decimal places.";
    }
    setFieldErrors(next);
    return Object.keys(next).length === 0;
  }

  function reloadUsers() {
    setRefresh((value) => value + 1);
  }

  function showCredential(email: string, password: string) {
    setCopied(false);
    setCopyError(null);
    setCredential({ email, password });
  }

  async function createEmployee(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();

    if (!allowed || creating || actionBusy || credential || !validate()) {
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
              approval_limit: form.approval_limit.trim(),
            }
          : {
              ...identity,
              role: form.role,
            };

      const created = await authService.createEmployee(payload);

      if (
        typeof created.temporary_password !== "string" ||
        !created.temporary_password
      ) {
        setShowForm(false);
        setForm(initial);
        reloadUsers();
        setSuccess(
          "The account was created, but the temporary password was not returned. Select the account and reset its password.",
        );
        return;
      }

      showCredential(created.email, created.temporary_password);
      setSuccess(`${created.full_name} was created successfully.`);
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
      setCreateError(message(requestError));
    } finally {
      setCreating(false);
    }
  }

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
      approval_limit: selected.approval_limit ?? "",
    });
    setEditing(true);
  }

  async function saveEmployee(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selected || !canManageSelected || actionBusy || credential) {
      return;
    }

    setActionError(null);

    if (!validName(editForm.full_name)) {
      setActionError("Name must contain 2–150 characters.");
      return;
    }
    if (editForm.role === "ADMIN" && !manageAdmins) {
      setActionError("Only the owner can assign the administrator role.");
      return;
    }
    if (
      editForm.role === "MANAGER" &&
      !validApprovalLimit(editForm.approval_limit)
    ) {
      setActionError("Managers require a valid approval limit.");
      return;
    }

    const changes: {
      full_name?: string;
      role?: AssignableUserRole;
      approval_limit?: string | null;
    } = {};

    if (editForm.full_name.trim() !== selected.full_name) {
      changes.full_name = editForm.full_name.trim();
    }
    if (editForm.role !== selected.role) {
      changes.role = editForm.role;
    }
    if (editForm.role === "MANAGER") {
      if (
        selected.approval_limit === null ||
        selected.approval_limit === undefined ||
        Number(editForm.approval_limit) !== Number(selected.approval_limit)
      ) {
        changes.approval_limit = editForm.approval_limit.trim();
      }
    } else if (selected.role === "MANAGER" || selected.approval_limit != null) {
      changes.approval_limit = null;
    }

    if (Object.keys(changes).length === 0) {
      setEditing(false);
      return;
    }

    setActionBusy(true);
    setSuccess(null);

    try {
      const updated = await authService.updateEmployee(selected.id, changes);
      setSuccess(`${updated.full_name} was updated successfully.`);
      setEditing(false);
      reloadUsers();
    } catch (requestError) {
      setActionError(message(requestError));
    } finally {
      setActionBusy(false);
    }
  }

  async function toggleEmployeeStatus() {
    if (!selected || !canManageSelected || actionBusy || credential) {
      return;
    }

    const nextStatus = !selected.is_active;
    const confirmed = window.confirm(
      nextStatus
        ? `Activate ${selected.full_name}'s account?`
        : `Deactivate ${selected.full_name}'s account? Existing sessions will be revoked.`,
    );
    if (!confirmed) return;

    setActionBusy(true);
    setActionError(null);
    setSuccess(null);

    try {
      await authService.updateEmployeeStatus(selected.id, {
        is_active: nextStatus,
      });
      setSuccess(
        nextStatus
          ? "Account activated successfully."
          : "Account deactivated successfully.",
      );
      reloadUsers();
    } catch (requestError) {
      setActionError(message(requestError));
    } finally {
      setActionBusy(false);
    }
  }

  async function resetPassword() {
    if (!selected || !canManageSelected || actionBusy || credential) {
      return;
    }

    const confirmed = window.confirm(
      `Reset the password for ${selected.full_name}? Existing sessions will be revoked and a new temporary password will be generated.`,
    );
    if (!confirmed) return;

    setActionBusy(true);
    setActionError(null);
    setSuccess(null);

    try {
      const result = await authService.resetEmployeePassword(selected.id);
      showCredential(selected.email, result.temporary_password);
      setSuccess("Password reset successfully.");
      reloadUsers();
    } catch (requestError) {
      setActionError(message(requestError));
    } finally {
      setActionBusy(false);
    }
  }

  async function revokeSessions() {
    if (!selected || !canManageSelected || actionBusy || credential) {
      return;
    }

    const confirmed = window.confirm(
      `Revoke all sessions for ${selected.full_name}? They will need to sign in again.`,
    );
    if (!confirmed) return;

    setActionBusy(true);
    setActionError(null);
    setSuccess(null);

    try {
      await authService.revokeEmployeeSessions(selected.id);
      setSuccess("Employee sessions revoked successfully.");
    } catch (requestError) {
      setActionError(message(requestError));
    } finally {
      setActionBusy(false);
    }
  }

  async function copyPassword() {
    if (!credential) return;
    setCopyError(null);
    try {
      await navigator.clipboard.writeText(credential.password);
      setCopied(true);
    } catch {
      setCopyError(
        "Clipboard access failed. Select and copy the password manually.",
      );
    }
  }

  function dismissCredential() {
    setCredential(null);
    setCopied(false);
    setCopyError(null);
  }

  if (isInitializing) {
    return <V22LoadingScreen label={uiText("Checking your account...")} />;
  }

  if (!isAuthenticated || !user) {
    return <Navigate to="/login" replace />;
  }

  if (!allowed) {
    return <Navigate to="/dashboard" replace />;
  }

  const totalPages = Math.max(1, Math.ceil(total / pageSize));
  const start = total === 0 ? 0 : (page - 1) * pageSize + 1;
  const end = Math.min(total, page * pageSize);

  const activeOnPage = users.filter((item) => item.is_active).length;
  const inactiveOnPage = users.filter((item) => !item.is_active).length;
  const countAdmins = users.filter((item) => item.role === "ADMIN").length;

  const busy = creating || actionBusy || credential !== null;
  const managementDisabled = busy || loading || error !== null;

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
      <div className="space-y-5">
        {success && (
          <div
            className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 flex items-center justify-between gap-3 text-[13px] font-semibold text-emerald-800"
            role="status"
          >
            <div className="flex items-center gap-2">
              <V22Icon name="check" size={16} className="text-emerald-600" />
              <span>{success}</span>
            </div>
            <button
              type="button"
              className="text-[12px] font-bold underline"
              onClick={() => setSuccess(null)}
            >
              {uiText("Dismiss")}
            </button>
          </div>
        )}

        {/* KPI STRIP */}
        <section
          className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4"
          aria-label={uiText("Company user information")}
        >
          <TeamMetric
            label={uiText("Team members")}
            value={metricValue(total)}
            description={uiText("Company accounts")}
            icon="team"
            tone="blue"
          />
          <TeamMetric
            label={uiText("Administrators")}
            value={metricValue(countAdmins)}
            description={uiText("Admins on this page")}
            icon="shield"
            tone="purple"
          />
          <TeamMetric
            label={uiText("Active")}
            value={metricValue(activeOnPage)}
            description={uiText("Active accounts · current page")}
            icon="validation"
            tone="green"
          />
          <TeamMetric
            label={uiText("Inactive")}
            value={metricValue(inactiveOnPage)}
            description={uiText("Sign-in disabled · current page")}
            icon="lock"
            tone="amber"
          />
        </section>

        {/* TEAM DIRECTORY CARD */}
        <section className="card-crisp overflow-hidden">
          <header className="px-6 py-4 border-b border-[#EAECF0] flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-[16px] font-bold text-[#101828]">
                {uiText("Company Team Directory")}
              </h2>
              <p className="text-[12.5px] text-[#667085] mt-0.5">
                {uiText(
                  "Manage employees and view role-based account permissions.",
                )}
              </p>
            </div>

            <button
              type="button"
              className="df-btn df-btn--primary"
              disabled={managementDisabled}
              onClick={() => {
                setShowForm(true);
                setCreateError(null);
                setSuccess(null);
              }}
            >
              <V22Icon name="plus" size={16} />
              <span>{uiText("Add Employee")}</span>
            </button>
          </header>

          {/* FILTERS */}
          <div className="px-6 py-4 bg-[#FCFCFD] border-b border-[#EAECF0] flex flex-wrap items-center gap-3">
            <label className="flex-[2_1_240px] relative">
              <span className="absolute inset-y-0 start-3 flex items-center text-[#98A2B3] pointer-events-none">
                <V22Icon name="search" size={15} />
              </span>
              <input
                id="team-search"
                aria-label={uiText("Search company users")}
                placeholder={uiText("Search name or email")}
                value={search}
                disabled={busy}
                onChange={(event) => setSearch(event.target.value)}
                className="w-full h-10 rounded-xl border border-[#D0D5DD] bg-white ps-9 pe-3.5 text-[13px] text-[#101828] placeholder:text-[#98A2B3] focus:outline-none focus:border-[#1D63ED]"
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
              className="flex-[1_1_170px] h-10 rounded-xl border border-[#D0D5DD] bg-white px-3 text-[13px] font-medium text-[#101828]"
            >
              <option value="ALL">{uiText("All account states")}</option>
              <option value="ACTIVE">{uiText("Active")}</option>
              <option value="INACTIVE">{uiText("Inactive")}</option>
            </select>

            <select
              aria-label={uiText("Account role")}
              value={roleFilter}
              disabled={busy}
              onChange={(event) => {
                setRoleFilter(event.target.value as "ALL" | UserRole);
                setPage(1);
                setSelectedId(null);
              }}
              className="flex-[1_1_180px] h-10 rounded-xl border border-[#D0D5DD] bg-white px-3 text-[13px] font-medium text-[#101828]"
            >
              <option value="ALL">{uiText("All roles")}</option>
              {Object.entries(ROLE_LABELS).map(([role, label]) => (
                <option key={role} value={role}>
                  {uiText(label)}
                </option>
              ))}
            </select>
          </div>

          {error && (
            <div
              className="m-6 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 flex items-center justify-between gap-3 text-[13px] font-medium text-rose-800"
              role="alert"
            >
              <div className="flex items-center gap-2">
                <V22Icon name="alert" size={16} className="text-rose-600" />
                <span>{error}</span>
              </div>
              <button
                type="button"
                className="df-btn !min-h-[32px] !px-3 !text-[12px]"
                onClick={() => setRefresh((value) => value + 1)}
              >
                {uiText("Retry")}
              </button>
            </div>
          )}

          {/* DIRECTORY TABLE */}
          <div className="overflow-x-auto">
            <table className="w-full min-w-[760px] border-collapse text-start">
              <thead className="bg-[#F8FAFC] border-b border-[#EAECF0] text-[11px] font-semibold uppercase tracking-wider text-[#667085]">
                <tr>
                  <th className="py-3 px-5 text-start">{uiText("User")}</th>
                  <th className="py-3 px-5 text-start">{uiText("Role")}</th>
                  <th className="py-3 px-5 text-start">
                    {uiText("Account status")}
                  </th>
                  <th className="py-3 px-5 text-start">{uiText("Joined")}</th>
                  <th className="py-3 px-5 text-center">{uiText("Actions")}</th>
                </tr>
              </thead>

              <tbody className="divide-y divide-[#F2F4F7] text-[13px]">
                {loading ? (
                  <tr>
                    <td
                      colSpan={5}
                      className="py-10 px-6 text-center text-[#667085]"
                    >
                      {uiText("Loading company users...")}
                    </td>
                  </tr>
                ) : error ? (
                  <tr>
                    <td
                      colSpan={5}
                      className="py-10 px-6 text-center text-[#667085]"
                    >
                      {uiText("Unable to load company users.")}
                    </td>
                  </tr>
                ) : users.length === 0 ? (
                  <tr>
                    <td
                      colSpan={5}
                      className="py-10 px-6 text-center text-[#667085]"
                    >
                      {uiText("No users match these filters.")}
                    </td>
                  </tr>
                ) : (
                  users.map((member) => (
                    <tr
                      key={member.id}
                      className="hover:bg-[#F8FAFC] transition-colors"
                    >
                      <td className="py-3.5 px-5">
                        <div className="flex items-center gap-3">
                          <span
                            className="dfv-avatar shrink-0"
                            data-tone={
                              member.role === "OWNER"
                                ? "purple"
                                : member.role === "ADMIN"
                                  ? "blue"
                                  : "cyan"
                            }
                          >
                            {initials(member.full_name)}
                          </span>

                          <div className="min-w-0">
                            <strong className="font-semibold text-[#101828] block truncate">
                              {member.full_name}
                              {member.id === user.id && (
                                <span className="ms-1.5 px-1.5 py-0.5 rounded text-[10.5px] font-bold bg-blue-50 text-[#1D63ED]">
                                  {uiText("(You)")}
                                </span>
                              )}
                            </strong>
                            <p className="text-[12px] text-[#667085] truncate">
                              {member.email}
                            </p>
                          </div>
                        </div>
                      </td>

                      <td className="py-3.5 px-5">
                        <span
                          className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-[11.5px] font-semibold border ${roleBadgeClasses(member.role)}`}
                        >
                          {uiText(ROLE_LABELS[member.role])}
                        </span>
                      </td>

                      <td className="py-3.5 px-5">
                        <span
                          className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11.5px] font-semibold border ${
                            member.is_active
                              ? "bg-emerald-50 text-emerald-700 border-emerald-200"
                              : "bg-slate-100 text-slate-600 border-slate-200"
                          }`}
                        >
                          <span
                            className={`w-1.5 h-1.5 rounded-full ${
                              member.is_active
                                ? "bg-emerald-500"
                                : "bg-slate-400"
                            }`}
                          />
                          {member.is_active
                            ? uiText("Active")
                            : uiText("Inactive")}
                        </span>
                      </td>

                      <td className="py-3.5 px-5 text-[#667085] tabular-nums whitespace-nowrap">
                        {date(member.created_at, language)}
                      </td>

                      <td className="py-3.5 px-5 text-center">
                        <button
                          type="button"
                          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-[#EAECF0] bg-white hover:border-[#1D63ED] hover:bg-[#EFF6FF] hover:text-[#1D63ED] text-[#344054] text-[12px] font-semibold"
                          disabled={busy}
                          onClick={() => setSelectedId(member.id)}
                        >
                          <V22Icon name="eye" size={14} />
                          <span>{uiText("View")}</span>
                        </button>
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>

          {/* PAGINATION */}
          <footer className="px-6 py-3.5 border-t border-[#EAECF0] bg-[#FCFCFD] flex flex-wrap items-center justify-between gap-3 text-[12.5px] text-[#667085]">
            <span className="tabular-nums">
              {uiText("Showing ")}
              {start}–{end}
              {uiText(" of ")}
              {total}
            </span>

            <div className="flex items-center gap-2">
              <select
                aria-label={uiText("Users per page")}
                value={pageSize}
                disabled={loading || busy}
                onChange={(event) => {
                  setSelectedId(null);
                  setPageSize(Number(event.target.value));
                  setPage(1);
                }}
                className="h-8 rounded-lg border border-[#D0D5DD] bg-white px-2 text-[12px] font-medium text-[#344054]"
              >
                <option value="5">{uiText("5 / page")}</option>
                <option value="10">{uiText("10 / page")}</option>
                <option value="20">{uiText("20 / page")}</option>
              </select>

              <button
                type="button"
                aria-label={uiText("Previous page")}
                disabled={loading || busy || page <= 1}
                onClick={() => {
                  setSelectedId(null);
                  setPage((value) => value - 1);
                }}
                className="w-8 h-8 rounded-lg border border-[#EAECF0] bg-white hover:bg-[#F8FAFC] flex items-center justify-center text-[#344054] disabled:opacity-45"
              >
                ‹
              </button>

              <span className="px-1.5 font-medium text-[#344054] tabular-nums">
                {page}/{totalPages}
              </span>

              <button
                type="button"
                aria-label={uiText("Next page")}
                disabled={loading || busy || page >= totalPages}
                onClick={() => {
                  setSelectedId(null);
                  setPage((value) => value + 1);
                }}
                className="w-8 h-8 rounded-lg border border-[#EAECF0] bg-white hover:bg-[#F8FAFC] flex items-center justify-center text-[#344054] disabled:opacity-45"
              >
                ›
              </button>
            </div>
          </footer>

          <div className="px-6 py-3 border-t border-[#F2F4F7] flex items-center gap-2 text-[12px] text-[#667085]">
            <V22Icon name="shield" size={14} className="text-[#1D63ED]" />
            <span>
              {uiText(
                "Search and filters apply to your company directory.",
              )}
            </span>
          </div>
        </section>

        {/* CREATE EMPLOYEE MODAL */}
        {showForm && (
          <TeamModal
            title={uiText("Create Employee Account")}
            onClose={closeForm}
            busy={creating}
          >
            <p className="text-[13px] text-[#667085]">
              {uiText(
                "Create a new employee account within your company workspace.",
              )}
            </p>

            {createError && (
              <div
                className="rounded-xl border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-[13px] font-medium text-rose-800"
                role="alert"
              >
                {uiText(createError)}
              </div>
            )}

            <form className="space-y-4" onSubmit={createEmployee} noValidate>
              <div>
                <label
                  htmlFor="emp-name"
                  className="block text-[12.5px] font-semibold text-[#344054] mb-1.5"
                >
                  {uiText("Full Name")}
                </label>
                <input
                  id="emp-name"
                  autoComplete="off"
                  maxLength={150}
                  placeholder={uiText("Employee name")}
                  value={form.full_name}
                  disabled={creating}
                  aria-invalid={!!fieldErrors.full_name}
                  onChange={(event) => update("full_name", event.target.value)}
                  className="w-full h-10 rounded-xl border border-[#D0D5DD] bg-white px-3.5 text-[13.5px] text-[#101828]"
                />
                {fieldErrors.full_name && (
                  <small className="mt-1 block text-[12px] font-medium text-rose-700">
                    {uiText(fieldErrors.full_name)}
                  </small>
                )}
              </div>

              <div>
                <label
                  htmlFor="emp-email"
                  className="block text-[12.5px] font-semibold text-[#344054] mb-1.5"
                >
                  {uiText("Email Address")}
                </label>
                <input
                  id="emp-email"
                  type="email"
                  autoComplete="off"
                  placeholder="employee@company.com"
                  value={form.email}
                  disabled={creating}
                  aria-invalid={!!fieldErrors.email}
                  onChange={(event) => update("email", event.target.value)}
                  className="w-full h-10 rounded-xl border border-[#D0D5DD] bg-white px-3.5 text-[13.5px] text-[#101828]"
                />
                {fieldErrors.email && (
                  <small className="mt-1 block text-[12px] font-medium text-rose-700">
                    {uiText(fieldErrors.email)}
                  </small>
                )}
              </div>

              <div>
                <label
                  htmlFor="emp-role"
                  className="block text-[12.5px] font-semibold text-[#344054] mb-1.5"
                >
                  {uiText("Role")}
                </label>
                <select
                  id="emp-role"
                  value={form.role}
                  disabled={creating}
                  aria-invalid={!!fieldErrors.role}
                  onChange={(event) =>
                    update("role", event.target.value as AssignableUserRole)
                  }
                  className="w-full h-10 rounded-xl border border-[#D0D5DD] bg-white px-3.5 text-[13.5px] font-medium text-[#101828]"
                >
                  <option value="EMPLOYEE">{uiText("Employee")}</option>
                  <option value="MANAGER">{uiText("Manager")}</option>
                  {manageAdmins && (
                    <option value="ADMIN">
                      {uiText("Company Administrator")}
                    </option>
                  )}
                </select>
                {fieldErrors.role && (
                  <small className="mt-1 block text-[12px] font-medium text-rose-700">
                    {uiText(fieldErrors.role)}
                  </small>
                )}
              </div>

              {form.role === "MANAGER" && (
                <div>
                  <label
                    htmlFor="emp-limit"
                    className="block text-[12.5px] font-semibold text-[#344054] mb-1.5"
                  >
                    {uiText("Approval limit")}
                  </label>
                  <input
                    id="emp-limit"
                    inputMode="decimal"
                    value={form.approval_limit}
                    disabled={creating}
                    aria-invalid={!!fieldErrors.approval_limit}
                    onChange={(event) =>
                      update("approval_limit", event.target.value)
                    }
                    className="w-full h-10 rounded-xl border border-[#D0D5DD] bg-white px-3.5 text-[13.5px] text-[#101828]"
                  />
                  {fieldErrors.approval_limit && (
                    <small className="mt-1 block text-[12px] font-medium text-rose-700">
                      {uiText(fieldErrors.approval_limit)}
                    </small>
                  )}
                </div>
              )}

              <p className="text-[12px] text-[#667085]">
                {uiText(
                  "A temporary password is generated by the server and shown once after creation.",
                )}
              </p>

              <div className="flex items-center justify-end gap-2.5 pt-2 border-t border-[#EAECF0]">
                <button
                  type="button"
                  className="df-btn"
                  onClick={closeForm}
                  disabled={creating}
                >
                  {uiText("Cancel")}
                </button>
                <button
                  type="submit"
                  className="df-btn df-btn--primary"
                  disabled={creating}
                >
                  {uiText(creating ? "Creating..." : "Create Account")}
                </button>
              </div>
            </form>
          </TeamModal>
        )}

        {/* VIEW USER MODAL */}
        {selected && !credential && !showForm && (
          <TeamModal
            title={uiText("Account Information")}
            onClose={() => setSelectedId(null)}
            busy={actionBusy}
          >
            <div className="flex items-center gap-3.5 rounded-xl bg-[#F8FAFC] border border-[#EAECF0] p-3.5">
              <span
                className="dfv-avatar !w-11 !h-11 !text-[13px]"
                data-tone="blue"
              >
                {initials(selected.full_name)}
              </span>
              <div className="min-w-0">
                <h3 className="text-[15px] font-bold text-[#101828] truncate">
                  {selected.full_name}
                </h3>
                <p className="text-[12.5px] text-[#667085] truncate">
                  {selected.email}
                </p>
              </div>
            </div>

            <dl className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-[12.5px]">
              <div className="rounded-lg border border-[#EAECF0] p-2.5">
                <dt className="text-[#667085]">{uiText("Full name")}</dt>
                <dd className="font-semibold text-[#101828] mt-0.5">
                  {selected.full_name}
                </dd>
              </div>
              <div className="sm:col-span-2 rounded-lg border border-[#EAECF0] p-2.5">
                <dt className="text-[#667085]">{uiText("Email address")}</dt>
                <dd className="font-semibold text-[#101828] mt-0.5 break-words">
                  {selected.email}
                </dd>
              </div>
              <div className="rounded-lg border border-[#EAECF0] p-2.5">
                <dt className="text-[#667085]">{uiText("Role")}</dt>
                <dd className="font-semibold text-[#101828] mt-0.5">
                  {uiText(ROLE_LABELS[selected.role])}
                </dd>
              </div>
              <div className="rounded-lg border border-[#EAECF0] p-2.5">
                <dt className="text-[#667085]">{uiText("Account status")}</dt>
                <dd className="mt-0.5">
                  <span
                    className={`inline-flex items-center px-2 py-0.5 rounded-full text-[11px] font-semibold border ${
                      selected.is_active
                        ? "bg-emerald-50 text-emerald-700 border-emerald-200"
                        : "bg-slate-100 text-slate-600 border-slate-200"
                    }`}
                  >
                    {selected.is_active ? uiText("Active") : uiText("Inactive")}
                  </span>
                </dd>
              </div>
              <div className="rounded-lg border border-[#EAECF0] p-2.5">
                <dt className="text-[#667085]">{uiText("Joined")}</dt>
                <dd className="font-semibold text-[#101828] mt-0.5">
                  {date(selected.created_at, language)}
                </dd>
              </div>
              <div className="sm:col-span-2 rounded-lg border border-[#EAECF0] p-2.5">
                <dt className="text-[#667085]">{uiText("Company ID")}</dt>
                <dd className="font-mono text-[11.5px] text-[#344054] mt-0.5 break-all">
                  {selected.company_id}
                </dd>
              </div>
              {selected.role === "MANAGER" && (
                <div className="sm:col-span-2 rounded-lg border border-[#EAECF0] p-2.5">
                  <dt className="text-[#667085]">{uiText("Approval limit")}</dt>
                  <dd className="font-semibold text-[#101828] mt-0.5 tabular-nums">
                    {selected.approval_limit ?? "Not set"}
                  </dd>
                </div>
              )}
            </dl>

            {actionError && (
              <div
                className="rounded-xl border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-[12.5px] font-medium text-rose-800"
                role="alert"
              >
                {uiText(actionError)}
              </div>
            )}

            {success && (
              <div
                className="rounded-xl border border-emerald-200 bg-emerald-50 px-3.5 py-2.5 text-[12.5px] font-semibold text-emerald-800"
                role="status"
              >
                {success}
              </div>
            )}

            {canManageSelected && editing ? (
              <form className="space-y-3" onSubmit={saveEmployee} noValidate>
                <div>
                  <label
                    htmlFor="edit-name"
                    className="block text-[12px] font-semibold text-[#344054] mb-1"
                  >
                    {uiText("Full name")}
                  </label>
                  <input
                    id="edit-name"
                    value={editForm.full_name}
                    maxLength={150}
                    disabled={actionBusy}
                    onChange={(event) =>
                      setEditForm((previous) => ({
                        ...previous,
                        full_name: event.target.value,
                      }))
                    }
                    className="w-full h-9 rounded-lg border border-[#D0D5DD] bg-white px-3 text-[13px]"
                  />
                </div>

                <div>
                  <label
                    htmlFor="edit-role"
                    className="block text-[12px] font-semibold text-[#344054] mb-1"
                  >
                    {uiText("Role")}
                  </label>
                  <select
                    id="edit-role"
                    value={editForm.role}
                    disabled={actionBusy}
                    onChange={(event) => {
                      const role = event.target.value as AssignableUserRole;
                      setEditForm((previous) => ({
                        ...previous,
                        role,
                        approval_limit:
                          role === "MANAGER" ? previous.approval_limit : "",
                      }));
                    }}
                    className="w-full h-9 rounded-lg border border-[#D0D5DD] bg-white px-3 text-[13px]"
                  >
                    <option value="EMPLOYEE">{uiText("Employee")}</option>
                    <option value="MANAGER">{uiText("Manager")}</option>
                    {manageAdmins && (
                      <option value="ADMIN">
                        {uiText("Company Administrator")}
                      </option>
                    )}
                  </select>
                </div>

                {editForm.role === "MANAGER" && (
                  <div>
                    <label
                      htmlFor="edit-limit"
                      className="block text-[12px] font-semibold text-[#344054] mb-1"
                    >
                      {uiText("Approval limit")}
                    </label>
                    <input
                      id="edit-limit"
                      inputMode="decimal"
                      value={editForm.approval_limit}
                      disabled={actionBusy}
                      onChange={(event) =>
                        setEditForm((previous) => ({
                          ...previous,
                          approval_limit: event.target.value,
                        }))
                      }
                      className="w-full h-9 rounded-lg border border-[#D0D5DD] bg-white px-3 text-[13px]"
                    />
                  </div>
                )}

                <div className="flex items-center justify-end gap-2 pt-2">
                  <button
                    type="button"
                    className="df-btn !min-h-[34px]"
                    disabled={actionBusy}
                    onClick={() => setEditing(false)}
                  >
                    {uiText("Cancel edit")}
                  </button>
                  <button
                    type="submit"
                    className="df-btn df-btn--primary !min-h-[34px]"
                    disabled={actionBusy}
                  >
                    {actionBusy ? "Saving..." : "Save changes"}
                  </button>
                </div>
              </form>
            ) : canManageSelected ? (
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                <button
                  type="button"
                  className="df-btn !min-h-[36px]"
                  disabled={managementDisabled}
                  onClick={beginEditing}
                >
                  {uiText("Edit account")}
                </button>
                <button
                  type="button"
                  className={`df-btn !min-h-[36px] ${
                    selected.is_active ? "df-btn--danger" : ""
                  }`}
                  disabled={managementDisabled}
                  onClick={() => void toggleEmployeeStatus()}
                >
                  {selected.is_active
                    ? "Deactivate account"
                    : "Activate account"}
                </button>
                <button
                  type="button"
                  className="df-btn !min-h-[36px]"
                  disabled={managementDisabled}
                  onClick={() => void resetPassword()}
                >
                  {uiText("Reset password")}
                </button>
                <button
                  type="button"
                  className="df-btn !min-h-[36px]"
                  disabled={managementDisabled}
                  onClick={() => void revokeSessions()}
                >
                  {uiText("Revoke all sessions")}
                </button>
              </div>
            ) : (
              <p className="text-[12.5px] text-[#667085]">
                {uiText("You do not have permission to manage this account.")}
              </p>
            )}

            <div className="pt-2 border-t border-[#EAECF0] flex items-center justify-between gap-2">
              <span className="inline-flex items-center gap-1.5 text-[11.5px] text-[#667085]">
                <V22Icon name="shield" size={14} className="text-[#1D63ED]" />
                {uiText("Your role determines which accounts you can manage.")}
              </span>

              <button
                type="button"
                className="df-btn !min-h-[34px]"
                disabled={actionBusy}
                onClick={() => setSelectedId(null)}
              >
                {uiText("Close")}
              </button>
            </div>
          </TeamModal>
        )}

        {/* TEMPORARY PASSWORD MODAL */}
        {credential && (
          <TeamModal
            title={uiText("Temporary password")}
            onClose={dismissCredential}
          >
            <p className="text-[13px] text-[#667085]">
              {uiText(
                "Share this password securely with the employee. It will not be shown again after closing.",
              )}
            </p>

            <div className="space-y-3">
              <div>
                <label
                  htmlFor="credential-email"
                  className="block text-[12px] font-semibold text-[#344054] mb-1"
                >
                  {uiText("Email")}
                </label>
                <input
                  id="credential-email"
                  readOnly
                  value={credential.email}
                  className="w-full h-10 rounded-xl border border-[#EAECF0] bg-[#F8FAFC] px-3.5 text-[13px] text-[#101828]"
                />
              </div>

              <div>
                <label
                  htmlFor="credential-password"
                  className="block text-[12px] font-semibold text-[#344054] mb-1"
                >
                  {uiText("Temporary password")}
                </label>
                <input
                  id="credential-password"
                  autoComplete="off"
                  readOnly
                  value={credential.password}
                  className="w-full h-10 rounded-xl border border-blue-200 bg-[#EFF6FF] px-3.5 font-mono text-[13.5px] font-bold text-[#1D4ED8]"
                />
              </div>

              {copyError && (
                <p
                  role="alert"
                  className="text-[12.5px] font-medium text-rose-700"
                >
                  {uiText(copyError)}
                </p>
              )}

              <div className="flex items-center justify-end gap-2 pt-2 border-t border-[#EAECF0]">
                <button
                  type="button"
                  className="df-btn"
                  onClick={() => void copyPassword()}
                >
                  <V22Icon name="copy" size={14} />
                  <span>{uiText(copied ? "Copied" : "Copy password")}</span>
                </button>
                <button
                  type="button"
                  className="df-btn df-btn--primary"
                  onClick={dismissCredential}
                >
                  {uiText("Done")}
                </button>
              </div>
            </div>
          </TeamModal>
        )}
      </div>
    </AriesWorkspace>
  );
}
