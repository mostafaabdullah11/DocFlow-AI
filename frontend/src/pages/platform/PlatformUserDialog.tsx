import { useCallback, useState } from "react";
import { V22Modal } from "../../components/ui";
import { useWorkspaceResource } from "../../components/workspace/WorkspaceUI";
import { useUiText } from "../../context/LanguageContext";
import { platformService } from "../../services/platformService";
import type { CompanyUserAction, PlatformCompanyMember } from "../../types/platform";
import { PlatformDate, PlatformLabel, PlatformResource, PlatformTable, usePlatformAction } from "./PlatformUI";

export type CompanyUserView = "details" | "activity" | "manage";

const actionLabels: Record<CompanyUserAction, string> = {
  activate: "Activate account",
  deactivate: "Deactivate account",
  "revoke-sessions": "Revoke sessions",
  remove: "Delete user",
};
const actionMessages: Record<CompanyUserAction, string> = {
  activate: "The user can sign in after completing the required verification.",
  deactivate: "The user will be signed out and blocked from signing in until reactivated.",
  "revoke-sessions": "The user will be signed out of all devices.",
  remove: "The user will be signed out and removed from the directory. Documents and audit history will be kept.",
};

function companyUserStatus(user: PlatformCompanyMember) {
  if (user.registration_pending) return "Pending registration";
  return user.is_active ? "ACTIVE" : "INACTIVE";
}

function UserDetails({ row }: { row: PlatformCompanyMember }) {
  const t = useUiText();
  const load = useCallback((signal: AbortSignal) =>
    platformService.companyUser(row.user_id, row.company_id, signal), [row.user_id, row.company_id]);
  const resource = useWorkspaceResource(load);
  const user = resource.data;
  return <PlatformResource {...resource}>{user && (
    <dl className="grid gap-x-6 gap-y-4 sm:grid-cols-2">
      {[
        ["Full Name", <bdi>{user.full_name}</bdi>],
        ["Email Address", <bdi className="break-all">{user.email}</bdi>],
        ["Company", <bdi>{user.company_name}</bdi>],
        ["Role", t(user.role)],
        ["Status", <PlatformLabel value={companyUserStatus(user)} />],
        ["Company status", <PlatformLabel value={user.company_status} />],
        ["Created", <PlatformDate value={user.created_at} withTime />],
        ["Last sign-in", <PlatformDate value={user.last_login_at} withTime />],
        ["Multi-factor authentication", t(user.mfa_enabled ? "Enrolled" : "Not enrolled")],
      ].map(([label, value]) => <div key={String(label)}>
        <dt className="text-xs font-semibold text-[var(--df-muted)]">{t(String(label))}</dt>
        <dd className="mt-1 text-sm font-medium">{value}</dd>
      </div>)}
    </dl>
  )}</PlatformResource>;
}

function UserActivity({ row }: { row: PlatformCompanyMember }) {
  const t = useUiText();
  const load = useCallback((signal: AbortSignal) =>
    platformService.companyUserActivity(row.user_id, row.company_id, signal), [row.user_id, row.company_id]);
  const resource = useWorkspaceResource(load);
  return <PlatformResource {...resource}>{resource.data && (
    <PlatformTable title={t("Account activity")} rows={resource.data.items}
      rowKey={(item, index) => `${item.occurred_at}-${item.action}-${index}`}
      columns={[
        { title: t("Date"), render: (item) => <PlatformDate value={item.occurred_at} withTime /> },
        { title: t("Action"), render: (item) => item.action === "auth.session_created" ? t("Successful sign-in") : <bdi>{item.action}</bdi> },
        { title: t("Outcome"), render: (item) => <PlatformLabel value={item.outcome} /> },
      ]} />
  )}</PlatformResource>;
}

export default function PlatformUserDialog({ row, view, onClose, onChanged }: {
  row: PlatformCompanyMember;
  view: CompanyUserView;
  onClose: () => void;
  onChanged: () => void;
}) {
  const t = useUiText();
  const [confirmation, setConfirmation] = useState<CompanyUserAction | null>(null);
  const action = usePlatformAction();
  const title = confirmation ? actionLabels[confirmation] :
    view === "details" ? "User details" : view === "activity" ? "Account activity" : "Manage account";
  const protectedOwner = row.role === "OWNER";
  const canActivate = !row.registration_pending && row.company_status === "ACTIVE";

  return <V22Modal open onClose={onClose} title={t(title)} busy={action.pending} maxWidthClass="max-w-2xl">
    <div className="space-y-4">
      <p className="break-all text-sm text-[var(--df-text-secondary)]"><bdi>{row.email}</bdi></p>
      {view === "details" && <UserDetails row={row} />}
      {view === "activity" && <UserActivity row={row} />}
      {view === "manage" && !confirmation && <>
        {protectedOwner && <p className="text-sm">{t("Transfer company ownership before deactivating or removing this owner.")}</p>}
        <div className="flex flex-wrap gap-2">
          {!protectedOwner && <button type="button" className="df-btn"
            disabled={!row.is_active && !canActivate}
            onClick={() => setConfirmation(row.is_active ? "deactivate" : "activate")}>
            {t(row.is_active ? "Deactivate account" : "Activate account")}
          </button>}
          <button type="button" className="df-btn" onClick={() => setConfirmation("revoke-sessions")}>{t("Revoke sessions")}</button>
          {!protectedOwner && <button type="button" className="df-btn df-btn--danger" onClick={() => setConfirmation("remove")}>{t("Delete user")}</button>}
        </div>
      </>}
      {confirmation && <>
        <p className="text-sm">{t(actionMessages[confirmation])}</p>
        {action.error && <p role="alert" className="local-message local-message--error">{t(action.error)}</p>}
        <div className="flex flex-wrap gap-2">
          <button type="button" disabled={action.pending} className="df-btn" onClick={() => { action.clear(); setConfirmation(null); }}>{t("Cancel")}</button>
          <button type="button" disabled={action.pending} className={confirmation === "activate" ? "df-btn df-btn--primary" : "df-btn df-btn--danger"}
            onClick={() => void action.run(() => platformService.changeCompanyUser(row.user_id, confirmation), onChanged)}>
            {t(actionLabels[confirmation])}
          </button>
        </div>
      </>}
    </div>
  </V22Modal>;
}
