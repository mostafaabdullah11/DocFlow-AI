import { useCallback, useState } from "react";
import { useAuth } from "../../context/AuthContext";
import { ThemeControl } from "../../context/ThemeContext";
import { useUiText } from "../../context/LanguageContext";
import { useWorkspaceResource } from "../../components/workspace/WorkspaceUI";
import { V22Accordion, V22Modal } from "../../components/ui";
import { platformService, usePlatformAvatarUrl } from "../../services/platformService";
import type { PlatformPermissionCatalogItem, PlatformStaffMember } from "../../types/platform";
import { isSuperAdmin } from "../../types/auth";
import { RecoveryCodes } from "../SecurityPanel";
import { PlatformDate, PlatformLabel, PlatformResource, PlatformSection, PlatformTable, usePlatformAction } from "./PlatformUI";

function ActionMessage({ error, saved }: { error: string; saved?: string }) {
  return error ? <p role="alert" className="local-message local-message--error">{error}</p> :
    saved ? <p role="status" className="local-message local-message--success">{saved}</p> : null;
}

export function PlatformProfile() {
  const t = useUiText();
  const { user, refreshCurrentUser, logout } = useAuth();
  const resource = useWorkspaceResource(platformService.profile);
  const sessions = useWorkspaceResource(platformService.activeSessions);
  const data = resource.data;
  const avatar = usePlatformAvatarUrl(data?.id, data?.has_avatar);
  const profileAction = usePlatformAction();
  const securityAction = usePlatformAction();
  const [saved, setSaved] = useState("");
  const [codes, setCodes] = useState<string[]>([]);

  function refreshProfile() {
    resource.refresh();
    void refreshCurrentUser();
    setSaved(t("Profile saved"));
  }

  return <>
    <PlatformSection title={t("Profile")}>
      <PlatformResource {...resource}>{data &&
        <div className="grid gap-5 lg:grid-cols-[1fr_1.5fr]">
          <div className="space-y-3">
            <div className="flex items-center gap-3">
              {avatar ? <img src={avatar} alt="" className="h-14 w-14 rounded-full object-cover" /> : <span className="dfv-avatar !h-14 !w-14" aria-hidden="true">{data.full_name.slice(0, 2).toUpperCase()}</span>}
              <div className="min-w-0"><p className="font-semibold" dir="auto">{data.full_name}</p><p className="break-all text-sm text-[var(--df-muted)]"><bdi>{data.email}</bdi></p></div>
            </div>
            <label className="local-field">{t(data.has_avatar ? "Replace profile picture" : "Upload profile picture")}
              <input type="file" accept="image/jpeg,image/png,image/webp" disabled={profileAction.pending} onChange={(event) => {
                const file = event.currentTarget.files?.[0];
                event.currentTarget.value = "";
                if (file) void profileAction.run(() => platformService.uploadAvatar(file), refreshProfile);
              }} />
            </label>
            {data.has_avatar && <button type="button" className="df-btn df-btn--danger" disabled={profileAction.pending} onClick={() => void profileAction.run(platformService.deleteAvatar, refreshProfile)}>{t("Remove profile picture")}</button>}
          </div>
          <form className="local-form space-y-3" onSubmit={(event) => {
            event.preventDefault();
            const fullName = String(new FormData(event.currentTarget).get("name") ?? "").trim();
            void profileAction.run(() => platformService.updateProfile({ full_name: fullName }), refreshProfile);
          }}>
            <label className="local-field">{t("Full Name")}<input name="name" required minLength={2} maxLength={150} defaultValue={data.full_name} /></label>
            <ThemeControl />
            <div><button className="df-btn df-btn--primary" disabled={profileAction.pending}>{t("Save profile")}</button></div>
            <ActionMessage error={profileAction.error} saved={saved} />
          </form>
        </div>
      }</PlatformResource>
    </PlatformSection>
    <PlatformSection title={t("Account security")} action={<PlatformLabel value={user?.role ?? ""} />}>
      <p className="text-sm text-[var(--df-muted)]">{t("Multi-factor authentication is required for every platform sign-in.")}</p>
      <V22Accordion title={t("Change password")}>
        <form className="local-form space-y-3 pt-3" onSubmit={(event) => {
          event.preventDefault();
          const form = event.currentTarget;
          const values = new FormData(form);
          void securityAction.run(() => platformService.changePassword({
            current_password: String(values.get("current")), new_password: String(values.get("password")), mfa_code: String(values.get("code")),
          }), () => { form.reset(); logout(); });
        }}>
          <label className="local-field">{t("Current password")}<input name="current" type="password" autoComplete="current-password" required /></label>
          <label className="local-field">{t("New password")}<input name="password" type="password" autoComplete="new-password" required minLength={12} maxLength={128} /></label>
          <label className="local-field">{t("Verification code")}<input name="code" inputMode="numeric" autoComplete="one-time-code" pattern="[0-9]{6}" maxLength={6} required dir="ltr" /></label>
          <button className="df-btn df-btn--primary" disabled={securityAction.pending}>{t("Change password")}</button>
        </form>
      </V22Accordion>
      {isSuperAdmin(user) && <V22Accordion title={t("Regenerate recovery codes")}>
        <form className="local-form space-y-3 pt-3" onSubmit={(event) => {
          event.preventDefault();
          const form = event.currentTarget;
          const values = new FormData(form);
          if (!window.confirm(t("Replace all recovery codes and sign out?"))) return;
          void securityAction.run(async () => {
            const result = await platformService.regenerateRecoveryCodes({ password: String(values.get("password")), code: String(values.get("code")) });
            form.reset();
            setCodes(result.recovery_codes);
          });
        }}>
          <label className="local-field">{t("Current password")}<input name="password" type="password" autoComplete="current-password" required /></label>
          <label className="local-field">{t("Verification code")}<input name="code" inputMode="numeric" autoComplete="one-time-code" pattern="[0-9]{6}" maxLength={6} required dir="ltr" /></label>
          <button className="df-btn" disabled={securityAction.pending}>{t("Regenerate recovery codes")}</button>
        </form>
      </V22Accordion>}
      <ActionMessage error={securityAction.error} />
    </PlatformSection>
    <PlatformSection title={t("Active devices")} action={
      <button type="button" className="df-btn" disabled={securityAction.pending} onClick={() => void securityAction.run(platformService.revokeOtherSessions, sessions.refresh)}>{t("Sign out of other devices")}</button>
    }>
      <PlatformResource {...sessions}>{sessions.data && <PlatformTable title={t("Active devices")} rows={sessions.data.items} rowKey={(row) => row.id} columns={[
        { title: t("Device"), render: (row) => <span className="break-all" dir="auto">{row.user_agent || t("Unknown device")}</span> },
        { title: t("Last activity"), render: (row) => <PlatformDate value={row.last_used_at} /> },
        { title: t("Actions"), render: (row) => row.is_current ? <PlatformLabel value="Current session" /> : <button type="button" className="df-btn" onClick={() => void securityAction.run(() => platformService.revokeSession(row.id), sessions.refresh)} disabled={securityAction.pending}>{t("Revoke session")}</button> },
      ]} />}</PlatformResource>
    </PlatformSection>
    {codes.length > 0 && <V22Modal open title={t("Save your recovery codes")} onClose={() => { setCodes([]); logout(); }}>
      <RecoveryCodes codes={codes} done={() => { setCodes([]); logout(); }} />
    </V22Modal>}
  </>;
}

export function PlatformSettings() {
  const t = useUiText();
  const resource = useWorkspaceResource(platformService.settings);
  const action = usePlatformAction();
  const [saved, setSaved] = useState("");
  const data = resource.data;
  return <PlatformSection title={t("Platform settings")}>
    <PlatformResource {...resource}>{data && <form className="local-form max-w-2xl space-y-4" onSubmit={(event) => {
      event.preventDefault();
      const values = new FormData(event.currentTarget);
      void action.run(() => platformService.updateSettings({
        platform_name: String(values.get("name")), support_email: String(values.get("email")),
        default_trial_plan: String(values.get("plan")), allow_public_registration: values.has("registration"),
        audit_retention_days: Number(values.get("retention")), session_idle_minutes: Number(values.get("idle")),
      }), () => { setSaved(t("Settings saved")); resource.refresh(); });
    }}>
      <label className="local-field">{t("Platform name")}<input name="name" required minLength={2} maxLength={120} defaultValue={data.platform_name} /></label>
      <label className="local-field">{t("Support email")}<input name="email" type="email" required defaultValue={data.support_email} /></label>
      <label className="local-field">{t("Default trial plan")}<input name="plan" required minLength={2} maxLength={60} defaultValue={data.default_trial_plan} /></label>
      <label className="local-field">{t("Audit retention target (days)")}<input name="retention" type="number" required min={30} max={3650} defaultValue={data.audit_retention_days} /></label>
      <label className="local-field">{t("Platform idle timeout (minutes)")}<input name="idle" type="number" required min={5} max={30} defaultValue={Math.min(30, data.session_idle_minutes)} /></label>
      <label className="flex items-center gap-2"><input type="checkbox" name="registration" defaultChecked={data.allow_public_registration} />{t("Allow public company registration")}</label>
      <ActionMessage error={action.error} saved={saved} />
      <button className="df-btn df-btn--primary" disabled={action.pending}>{t("Save settings")}</button>
    </form>}</PlatformResource>
  </PlatformSection>;
}

type StaffDialog = { type: "create" } | { type: "edit" | "reset"; member: PlatformStaffMember };

function StaffForm({ dialog, catalog, done, close }: {
  dialog: StaffDialog;
  catalog: PlatformPermissionCatalogItem[];
  done: () => void;
  close: () => void;
}) {
  const t = useUiText();
  const action = usePlatformAction();
  const member = "member" in dialog ? dialog.member : undefined;
  const canCorrectEmail = dialog.type === "edit" && !dialog.member.mfa_enabled && !dialog.member.last_login_at;
  const title = t(dialog.type === "create" ? "Create Platform Staff" : dialog.type === "reset" ? "Reset temporary password" : "Edit Platform Staff");
  return <V22Modal title={title} open busy={action.pending} onClose={close} maxWidthClass="max-w-2xl">
    <form className="local-form space-y-4" onSubmit={(event) => {
      event.preventDefault();
      const values = new FormData(event.currentTarget);
      const permissions = values.getAll("permissions").map(String);
      const temporary_password = String(values.get("password") ?? "");
      const full_name = String(values.get("name") ?? "").trim();
      if (dialog.type === "create") {
        void action.run(() => platformService.createStaff({
          full_name, email: String(values.get("email")).trim(), temporary_password, require_password_change: true, permissions,
        }), done);
      } else if (dialog.type === "edit") {
        const email = String(values.get("email") ?? "").trim();
        void action.run(() => platformService.updateStaff(dialog.member.id, {
          full_name, permissions, ...(canCorrectEmail && email !== dialog.member.email ? { email } : {}),
        }), done);
      } else {
        void action.run(() => platformService.resetStaffPassword(dialog.member.id, { temporary_password, reset_mfa: values.has("reset-mfa") }), done);
      }
    }}>
      {dialog.type !== "reset" && <label className="local-field">{t("Full Name")}<input name="name" defaultValue={member?.full_name} required minLength={2} maxLength={150} /></label>}
      {dialog.type === "create" && <label className="local-field">{t("Email Address")}<input type="email" name="email" required /></label>}
      {canCorrectEmail && <label className="local-field">{t("Change email before activation")}<input type="email" name="email" defaultValue={member?.email} required /></label>}
      {dialog.type !== "edit" && <>
        <label className="local-field">{t("Temporary password")}<input name="password" type="password" autoComplete="new-password" minLength={12} maxLength={128} required /></label>
        <p className="text-sm text-[var(--df-muted)]">{t("Share the temporary password through a secure channel. The user must replace it and complete MFA before signing in.")}</p>
      </>}
      {dialog.type !== "reset" ? <fieldset className="space-y-2">
        <legend className="font-semibold">{t("Platform permissions")}</legend>
        {catalog.map((item) => <label key={item.key} className="flex items-start gap-2 rounded-lg border border-[var(--df-border)] p-3">
          <input type="checkbox" name="permissions" value={item.key} defaultChecked={member?.permissions.includes(item.key)} className="mt-1" />
          <span><span className="block font-medium">{t(item.label)}</span><span className="text-sm text-[var(--df-muted)]">{t(item.description)}</span></span>
        </label>)}
      </fieldset> : <label className="flex items-center gap-2"><input type="checkbox" name="reset-mfa" />{t("Require authenticator enrollment again")}</label>}
      <ActionMessage error={action.error} />
      <button className="df-btn df-btn--primary" disabled={action.pending}>{t("Save")}</button>
    </form>
  </V22Modal>;
}

export function PlatformStaff() {
  const t = useUiText();
  const [dialog, setDialog] = useState<StaffDialog | null>(null);
  const [notice, setNotice] = useState("");
  const load = useCallback(async (signal: AbortSignal) => {
    const [staff, catalog] = await Promise.all([platformService.staffList(signal), platformService.permissionCatalog(signal)]);
    return { staff: staff.items, catalog: catalog.items };
  }, []);
  const resource = useWorkspaceResource(load);
  const action = usePlatformAction();

  function done() {
    setDialog(null);
    setNotice(t("Staff access updated"));
    resource.refresh();
  }

  return <PlatformSection title={t("Platform Staff")} action={
    <button type="button" className="df-btn df-btn--primary" disabled={!resource.data || resource.loading} onClick={() => setDialog({ type: "create" })}>{t("Create Platform Staff")}</button>
  }>
    <ActionMessage error={action.error} saved={notice} />
    <PlatformResource {...resource}>{resource.data && <>
      <PlatformTable title={t("Platform Staff")} rows={resource.data.staff} rowKey={(row) => row.id} columns={[
        { title: t("Full Name"), render: (row) => <><bdi>{row.full_name}</bdi><p className="break-all text-xs text-[var(--df-muted)]"><bdi>{row.email}</bdi></p></> },
        { title: t("Role"), render: (row) => t(row.role) },
        { title: t("Status"), render: (row) => <PlatformLabel value={row.is_active ? row.mfa_enabled && !row.must_change_password ? "ACTIVE" : "Setup required" : "INACTIVE"} /> },
        { title: t("Last sign-in"), render: (row) => <PlatformDate value={row.last_login_at} /> },
        { title: t("Actions"), render: (row) => row.role === "SUPER_ADMIN" ? "—" : <div className="flex min-w-[12rem] flex-wrap gap-1.5">
          <button type="button" className="df-btn" disabled={action.pending} onClick={() => setDialog({ type: "edit", member: row })}>{t("Edit permissions")}</button>
          <button type="button" className="df-btn" disabled={action.pending} onClick={() => setDialog({ type: "reset", member: row })}>{t("Reset password")}</button>
          <button type="button" className="df-btn" disabled={action.pending} onClick={() => {
            if (window.confirm(t(row.is_active ? "Deactivate this staff account?" : "Reactivate this staff account?"))) void action.run(() => platformService.setStaffStatus(row.id, !row.is_active), done);
          }}>{t(row.is_active ? "Deactivate" : "Reactivate")}</button>
          <button type="button" className="df-btn" disabled={action.pending} onClick={() => {
            if (window.confirm(t("Revoke all sessions for this staff account?"))) void action.run(() => platformService.revokeStaffSessions(row.id), done);
          }}>{t("Revoke sessions")}</button>
        </div> },
      ]} />
      {dialog && <StaffForm dialog={dialog} catalog={resource.data.catalog} done={done} close={() => setDialog(null)} />}
    </>}</PlatformResource>
  </PlatformSection>;
}

