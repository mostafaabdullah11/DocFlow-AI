import { useUiText } from "../context/LanguageContext";
import { useCallback, useState } from "react";
import type { FormEvent } from "react";

import { useAuth } from "../context/AuthContext";
import { commitTheme } from "../context/ThemeContext";
import SecurityPanel from "./SecurityPanel";

import {
  apiRequest,
  apiRequestBlob,
} from "../services/api";

import {
  errorMessage,
} from "../services/workspaceService";

import {
  ResourceMessage,
  useWorkspaceResource,
} from "../components/workspace/WorkspaceUI";


const panel =
  "rounded-2xl border border-[#EAECF0] bg-white p-5 mb-5";

const button =
  "df-btn df-btn--secondary";

const primary =
  "df-btn df-btn--primary";


const events = [
  ["N1", "Processing completed"],
  ["N2", "Processing failed"],
  ["N3", "Waiting for approval"],
  ["N4", "Final approval needed"],
  ["N5", "Document approved"],
  ["N6", "Document rejected"],
  ["N7", "Duplicate suspected"],
  ["N8", "High-risk anomaly"],
  ["N9", "Security events (required)"],
  ["N10", "Account or role changed"],
] as const;


type Profile = {
  id: string;
  full_name: string;
  email: string;
  role: string;
  phone: string | null;
  theme_preference: "LIGHT" | "DARK" | "SYSTEM";
  must_change_password: boolean;
};


type Preference = {
  event_code: string;
  in_app_enabled: boolean;
};


type Company = {
  id: string;
  name: string;
};


type Policy = {
  company_id: string;
  default_currency: string;
  dual_approval_threshold: string;
  enforce_separation_of_duties: boolean;
  require_2fa_for_privileged: boolean;
  duplicate_window_days: number;
};


function Result({
  error,
  success,
}: {
  error: string;
  success: string;
}) {

  return (
    <>
      {error && (
        <p
          role="alert"
          className="local-message local-message--error"
        >
          {error}
        </p>
      )}

      {success && (
        <p
          role="status"
          className="local-message local-message--success"
        >
          {success}
        </p>
      )}
    </>
  );
}


function ProfileForm({
  profile,
}: {
  profile: Profile;
}) {
  const uiText = useUiText();


  const {
    refreshCurrentUser,
    logout,
  } = useAuth();

  const [name, setName] =
    useState(profile.full_name);

  const [phone, setPhone] =
    useState(profile.phone ?? "");

  const [theme, setTheme] =
    useState(profile.theme_preference);

  const [oldPassword, setOldPassword] =
    useState("");

  const [newPassword, setNewPassword] =
    useState("");

  const [confirmation, setConfirmation] =
    useState("");

  const [busy, setBusy] =
    useState(false);

  const [error, setError] =
    useState("");

  const [success, setSuccess] =
    useState("");


  async function save(
    event: FormEvent<HTMLFormElement>,
  ) {

    event.preventDefault();

    if (busy) return;

    setBusy(true);
    setError("");
    setSuccess("");

    try {

      await apiRequest<Profile>(
        "/account/profile",
        {
          method: "PATCH",
          requiresAuth: true,
          body: {
            full_name: name.trim(),
            phone: phone.trim() || null,
            theme_preference: theme,
          },
        },
      );

      commitTheme(theme);
      await refreshCurrentUser();

      setSuccess("Profile saved.");

    } catch (e) {

      setError(errorMessage(e));

    } finally {

      setBusy(false);

    }

  }


  async function changePassword(
    event: FormEvent<HTMLFormElement>,
  ) {

    event.preventDefault();

    if (busy) return;

    setError("");
    setSuccess("");

    if (newPassword !== confirmation) {

      setError(
        "Passwords do not match."
      );

      return;
    }

    if (
      newPassword.toLowerCase()
      === profile.email.toLowerCase()
    ) {

      setError(
        "Password must not equal your email."
      );

      return;
    }

    setBusy(true);

    try {

      await apiRequest(
        "/account/change-password",
        {
          method: "POST",
          requiresAuth: true,
          body: {
            current_password: oldPassword,
            new_password: newPassword,
          },
        },
      );

      setOldPassword("");
      setNewPassword("");
      setConfirmation("");

      logout();

    } catch (e) {

      setError(errorMessage(e));

    } finally {

      setBusy(false);

    }

  }


  return (

    <section className={panel}>

      <h2 className="font-semibold text-lg mb-4">{uiText("My profile")}</h2>

      <p className="local-muted mb-4">
        {profile.email} · {profile.role}
      </p>

      <Result
        error={error}
        success={success}
      />

      <form
        className="local-form"
        onSubmit={save}
      >

        <label className="local-field">

          <span>{uiText("Full name")}</span>

          <input
            required
            minLength={2}
            maxLength={150}
            value={name}
            onChange={e =>
              setName(e.target.value)
            }
          />

        </label>

        <label className="local-field">

          <span>{uiText("Phone")}</span>

          <input
            type="tel"
            maxLength={40}
            value={phone}
            onChange={e =>
              setPhone(e.target.value)
            }
          />

        </label>

        <label className="local-field">

          <span>{uiText("Preferred theme")}</span>

          <select
            value={theme}
            onChange={e =>
              setTheme(
                e.target.value as Profile["theme_preference"]
              )
            }
          >

            <option>{uiText("LIGHT")}</option>
            <option>{uiText("DARK")}</option>
            <option>{uiText("SYSTEM")}</option>

          </select>

        </label>

        <p className="local-muted">{uiText("Theme preference is saved to your profile. Changes apply after saving.")}</p>

        <div>

          <button
            className={primary}
            disabled={busy}
          >{uiText("Save profile")}</button>

        </div>

      </form>


      <h2 className="font-semibold text-lg mt-8 mb-4">{uiText("Change password")}</h2>

      <form
        className="local-form"
        onSubmit={changePassword}
      >

        <label className="local-field">

          <span>{uiText("Current password")}</span>

          <input
            required
            type="password"
            autoComplete="current-password"
            value={oldPassword}
            onChange={e =>
              setOldPassword(e.target.value)
            }
          />

        </label>

        <label className="local-field">

          <span>{uiText("New password (at least 12 characters)")}</span>

          <input
            required
            type="password"
            minLength={12}
            maxLength={128}
            autoComplete="new-password"
            value={newPassword}
            onChange={e =>
              setNewPassword(e.target.value)
            }
          />

        </label>

        <label className="local-field">

          <span>{uiText("Confirm new password")}</span>

          <input
            required
            type="password"
            autoComplete="new-password"
            value={confirmation}
            onChange={e =>
              setConfirmation(e.target.value)
            }
          />

        </label>

        <div>

          <button
            className={primary}
            disabled={busy}
          >{uiText("Change password and sign out")}</button>

        </div>

      </form>

    </section>

  );

}


function PreferencesForm({
  initial,
}: {
  initial: Preference[];
}) {
  const uiText = useUiText();


  const [prefs, setPrefs] =
    useState(initial);

  const [busy, setBusy] =
    useState(false);

  const [error, setError] =
    useState("");

  const [success, setSuccess] =
    useState("");


  async function change(
    code: string,
    enabled: boolean,
  ) {

    if (busy || code === "N9") return;

    setBusy(true);
    setError("");
    setSuccess("");

    try {

      const saved =
        await apiRequest<Preference>(
          "/account/notification-preferences",
          {
            method: "PUT",
            requiresAuth: true,
            body: {
              event_code: code,
              in_app_enabled: enabled,
            },
          },
        );

      setPrefs(prev => [
        ...prev.filter(
          p => p.event_code !== code
        ),
        saved,
      ]);

      setSuccess(
        "Notification preference saved."
      );

    } catch (e) {

      setError(errorMessage(e));

    } finally {

      setBusy(false);

    }

  }


  return (

    <section className={panel}>

      <h2 className="font-semibold text-lg mb-4">{uiText("Notification preferences")}</h2>

      <Result
        error={error}
        success={success}
      />

      {events.map(([code, label]) => (

        <label
          className="flex items-center justify-between gap-3 border-b py-3"
          key={code}
        >

          <span>{uiText(label)}</span>

          <input
            type="checkbox"
            disabled={
              busy || code === "N9"
            }
            checked={
              code === "N9"
              || (
                prefs.find(
                  p => p.event_code === code
                )?.in_app_enabled ?? true
              )
            }
            onChange={e =>
              void change(
                code,
                e.target.checked,
              )
            }
          />

        </label>

      ))}

    </section>

  );

}


function CompanyForm({
  company,
  policy,
}: {
  company: Company;
  policy: Policy;
}) {
  const uiText = useUiText();


  const [name, setName] =
    useState(company.name);

  const [currency, setCurrency] =
    useState(policy.default_currency);

  const [threshold, setThreshold] =
    useState(
      String(policy.dual_approval_threshold)
    );

  const [separation, setSeparation] =
    useState(
      policy.enforce_separation_of_duties
    );

  const [mfaForAll, setMfaForAll] =
    useState(
      policy.require_2fa_for_privileged
    );

  const [days, setDays] =
    useState(
      policy.duplicate_window_days
    );

  const [busy, setBusy] =
    useState(false);

  const [error, setError] =
    useState("");

  const [success, setSuccess] =
    useState("");


  async function save(
    event: FormEvent<HTMLFormElement>,
    nameOnly: boolean,
  ) {

    event.preventDefault();

    if (busy) return;

    setBusy(true);
    setError("");
    setSuccess("");

    try {

      if (nameOnly) {

        await apiRequest(
          "/company",
          {
            method: "PATCH",
            requiresAuth: true,
            body: {
              name: name.trim(),
            },
          },
        );

      } else {

        await apiRequest(
          "/company/settings",
          {
            method: "PUT",
            requiresAuth: true,
            body: {
              default_currency: currency,
              dual_approval_threshold: threshold,
              enforce_separation_of_duties: separation,
              require_2fa_for_privileged: mfaForAll,
              duplicate_window_days: days,
            },
          },
        );

      }

      setSuccess(
        "Company settings saved."
      );

    } catch (e) {

      setError(errorMessage(e));

    } finally {

      setBusy(false);

    }

  }


  return (

    <section className={panel}>

      <h2 className="font-semibold text-lg mb-4">{uiText("Company settings")}</h2>

      <Result
        error={error}
        success={success}
      />

      <form
        className="local-form mb-5"
        onSubmit={e => void save(e, true)}
      >

        <label className="local-field">

          <span>{uiText("Company name")}</span>

          <input
            required
            minLength={2}
            maxLength={150}
            value={name}
            onChange={e =>
              setName(e.target.value)
            }
          />

        </label>

        <div>

          <button
            className={primary}
            disabled={busy}
          >{uiText("Save company name")}</button>

        </div>

      </form>


      <form
        className="local-form"
        onSubmit={e => void save(e, false)}
      >

        <label className="local-field">

          <span>{uiText("Default currency (ISO code)")}</span>

          <input
            required
            pattern="[A-Z]{3}"
            maxLength={3}
            value={currency}
            onChange={e =>
              setCurrency(
                e.target.value.toUpperCase()
              )
            }
          />

        </label>


        <label className="local-field">

          <span>{uiText("Dual approval threshold")}</span>

          <input
            required
            type="number"
            step="0.01"
            min="0"
            max="999999999999.99"
            value={threshold}
            onChange={e =>
              setThreshold(e.target.value)
            }
          />

        </label>


        <label className="flex items-start gap-2">

          <input
            type="checkbox"
            checked={separation}
            onChange={e =>
              setSeparation(e.target.checked)
            }
          />

          <span>
            <strong>{uiText("Separation of duties")}</strong>
            <br />
            <small className="local-muted">{uiText("When on, the person who uploaded or reviewed a document cannot approve it; another user must approve it. Leave off so your company can approve its own documents.")}</small>
          </span>

        </label>


        <label className="flex items-start gap-2">

          <input
            type="checkbox"
            checked={mfaForAll}
            onChange={e =>
              setMfaForAll(e.target.checked)
            }
          />

          <span>
            <strong>{uiText("Require two-step verification (MFA) for every user")}</strong>
            <br />
            <small className="local-muted">{uiText("Applies to owners, admins, managers and employees. Users without an authenticator app set it up at their next sign-in.")}</small>
          </span>

        </label>


        <label className="local-field">

          <span>{uiText("Duplicate detection window (days)")}</span>

          <input
            required
            type="number"
            min={1}
            max={3650}
            value={days}
            onChange={e =>
              setDays(Number(e.target.value))
            }
          />

        </label>


        <p className="local-muted">{uiText("These settings apply to approvals and sign-ins in your company as soon as they are saved.")}</p>


        <div>

          <button
            className={primary}
            disabled={busy}
          >{uiText("Save policy settings")}</button>

        </div>

      </form>

    </section>

  );

}


export function CompanySettings() {

  const load = useCallback(

    async (signal: AbortSignal) => {

      const [company, policy] =
        await Promise.all([

          apiRequest<Company>(
            "/company",
            {
              requiresAuth: true,
              signal,
            },
          ),

          apiRequest<Policy>(
            "/company/settings",
            {
              requiresAuth: true,
              signal,
            },
          ),

        ]);

      return {
        company,
        policy,
      };

    },

    [],
  );

  const resource =
    useWorkspaceResource(load);

  return (

    <ResourceMessage
      loading={resource.loading}
      error={resource.error}
    >

      {resource.data && (
        <CompanyForm {...resource.data} />
      )}

    </ResourceMessage>

  );

}


export function AccountPanel({ section = "all" }: { section?: "all" | "profile" | "notifications" }) {

  const { user } = useAuth();

  const load = useCallback(

    async (signal: AbortSignal) => {

      const [profile, prefs] =
        await Promise.all([

          apiRequest<Profile>(
            "/account/profile",
            {
              requiresAuth: true,
              signal,
            },
          ),

          apiRequest<Preference[]>(
            "/account/notification-preferences",
            {
              requiresAuth: true,
              signal,
            },
          ),

        ]);

      return {
        profile,
        prefs,
      };

    },

    [],
  );

  const resource =
    useWorkspaceResource(load);

  return (

    <>

      <ResourceMessage
        loading={resource.loading}
        error={resource.error}
      >

        {resource.data && (

          <>

            {(section === "all" || section === "profile") && <ProfileForm profile={resource.data.profile} />}

            {(section === "all" || section === "notifications") && <PreferencesForm initial={resource.data.prefs} />}

            {section === "all" && <SecurityPanel />}

          </>

        )}

      </ResourceMessage>

      {section === "all" && (
        user?.role === "OWNER"
        || user?.role === "ADMIN"
      ) && (
        <CompanySettings />
      )}

    </>

  );

}


type AuditRow = {
  id: string;
  actor_user_id: string | null;
  actor_role: string | null;
  action: string;
  entity_type: string;
  entity_id: string | null;
  outcome: string;
  created_at: string;
  details: Record<string, unknown>;
  ip_address: string | null;
  request_id: string | null;
  user_agent: string | null;
};


type AuditPage = {
  items: AuditRow[];
  total: number;
  page: number;
  size: number;
};


type Verification = {
  valid: boolean;
  first_broken_id: string | null;
  checked: number;
};


const blank = {
  actor: "",
  action: "",
  entity: "",
  entity_id: "",
  outcome: "",
  from: "",
  to: "",
};


export function AuditPanel() {
  const uiText = useUiText();


  const [draft, setDraft] =
    useState(blank);

  const [query, setQuery] =
    useState(blank);

  const [page, setPage] =
    useState(1);

  const [selected, setSelected] =
    useState<AuditRow | null>(null);

  const [verification, setVerification] =
    useState<Verification | null>(null);

  const [busy, setBusy] =
    useState(false);

  const [error, setError] =
    useState("");


  const normalized = useCallback(

    () => ({
      ...query,

      from: query.from
        ? new Date(query.from).toISOString()
        : undefined,

      to: query.to
        ? new Date(query.to).toISOString()
        : undefined,

      actor:
        query.actor.trim() || undefined,

      action:
        query.action.trim() || undefined,

      entity:
        query.entity.trim() || undefined,

      entity_id:
        query.entity_id.trim() || undefined,

      outcome:
        query.outcome || undefined,
    }),

    [query],
  );


  const load = useCallback(

    (signal: AbortSignal) =>
      apiRequest<AuditPage>(
        "/audit-logs",
        {
          requiresAuth: true,
          signal,
          query: {
            ...normalized(),
            page,
            size: 25,
          },
        },
      ),

    [normalized, page],
  );

  const resource =
    useWorkspaceResource(load);


  async function verify() {

    setBusy(true);
    setError("");
    setVerification(null);

    try {

      setVerification(
        await apiRequest<Verification>(
          "/audit-logs/verify",
          {
            requiresAuth: true,
          },
        )
      );

    } catch (e) {

      setError(errorMessage(e));

    } finally {

      setBusy(false);

    }

  }


  async function download() {

    setBusy(true);
    setError("");

    try {

      const blob =
        await apiRequestBlob(
          "/audit-logs/export",
          {
            requiresAuth: true,
            query: {
              ...normalized(),
              format: "csv",
            },
          },
        );

      const url =
        URL.createObjectURL(blob);

      const a =
        document.createElement("a");

      a.href = url;

      a.download =
        "audit-logs.csv";

      document.body.appendChild(a);

      a.click();

      a.remove();

      window.setTimeout(
        () => URL.revokeObjectURL(url),
        1000,
      );

      resource.refresh();

    } catch (e) {

      setError(errorMessage(e));

    } finally {

      setBusy(false);

    }

  }


  return (

    <section className={panel}>

      <h2 className="font-semibold text-lg mb-4">{uiText("Company activity log")}</h2>


      <form
        className="local-form"
        onSubmit={e => {

          e.preventDefault();

          setSelected(null);

          setQuery({ ...draft });

          setPage(1);

        }}
      >

        <div className="local-filters">

          {([
            "actor",
            "action",
            "entity",
            "entity_id",
          ] as const).map(key => (

            <label
              className="local-field"
              key={key}
            >

              <span>
                {
                  key === "actor"
                    ? "Actor UUID"
                    : key === "entity_id"
                      ? "Entity UUID"
                      : key
                }
              </span>

              <input
                maxLength={100}
                value={draft[key]}
                onChange={e =>
                  setDraft(prev => ({
                    ...prev,
                    [key]: e.target.value,
                  }))
                }
              />

            </label>

          ))}


          <label className="local-field">

            <span>{uiText("Outcome")}</span>

            <select
              value={draft.outcome}
              onChange={e =>
                setDraft(prev => ({
                  ...prev,
                  outcome: e.target.value,
                }))
              }
            >

              <option value="">{uiText("All")}</option>

              <option>{uiText("SUCCESS")}</option>
              <option>{uiText("DENIED")}</option>
              <option>{uiText("FAILURE")}</option>

            </select>

          </label>


          {([
            "from",
            "to",
          ] as const).map(key => (

            <label
              className="local-field"
              key={key}
            >

              <span>{key}</span>

              <input
                type="datetime-local"
                value={draft[key]}
                onChange={e =>
                  setDraft(prev => ({
                    ...prev,
                    [key]: e.target.value,
                  }))
                }
              />

            </label>

          ))}

        </div>


        <div className="local-actions">

          <button className={primary}>{uiText("Apply filters")}</button>

          <button
            className={button}
            type="button"
            onClick={() => {

              setDraft(blank);
              setQuery(blank);
              setPage(1);
              setSelected(null);

            }}
          >{uiText("Reset")}</button>

          <button
            className={button}
            type="button"
            disabled={busy}
            onClick={() => void download()}
          >{uiText("Export CSV")}</button>

          <button
            className={button}
            type="button"
            disabled={busy}
            onClick={() => void verify()}
          >{uiText("Verify integrity")}</button>

        </div>

      </form>


      <Result
        error={error}
        success=""
      />


      {verification && (

        <p
          role="status"
          className={`local-message local-message--${
            verification.valid
              ? "success"
              : "error"
          }`}
        >

          {verification.valid

            ? `Chain valid: ${verification.checked} checked.`

            : `Integrity failure at entry ${verification.first_broken_id}.`

          }

        </p>

      )}


      <ResourceMessage
        loading={resource.loading}
        error={resource.error}
      >

        {resource.data && (

          <>

            <div className="local-table-scroll mt-5">

              <table className="local-table">

                <thead>

                  <tr>

                    {[
                      "Time",
                      "Actor",
                      "Action",
                      "Entity",
                      "Outcome",
                      "Details",
                    ].map(h => (

                      <th
                        key={h}
                        scope="col"
                      >
                        {h}
                      </th>

                    ))}

                  </tr>

                </thead>


                <tbody>

                  {resource.data.items.map(row => (

                    <tr key={row.id}>

                      <td>
                        {new Date(
                          row.created_at
                        ).toLocaleString()}
                      </td>

                      <td>

                        {row.actor_role ?? "—"}

                        <br />

                        {row.actor_user_id ?? "—"}

                      </td>

                      <td>
                        {row.action}
                      </td>

                      <td>
                        {row.entity_type}
                      </td>

                      <td>
                        {row.outcome}
                      </td>

                      <td>

                        <button
                          type="button"
                          className={button}
                          onClick={() =>
                            setSelected(row)
                          }
                        >{uiText("View")}</button>

                      </td>

                    </tr>

                  ))}

                </tbody>

              </table>

            </div>


            {!resource.data.items.length && (

              <p className="local-empty">{uiText("No audit entries found.")}</p>

            )}


            <div className="local-pagination">

              <button
                className={button}
                disabled={page <= 1}
                onClick={() => {

                  setPage(p => p - 1);

                  setSelected(null);

                }}
              >{uiText("Previous")}</button>

              <span>{uiText("Page ")}{page} · {resource.data.total}{uiText(" records")}</span>

              <button
                className={button}
                disabled={
                  page * 25 >= resource.data.total
                }
                onClick={() => {

                  setPage(p => p + 1);

                  setSelected(null);

                }}
              >{uiText("Next")}</button>

            </div>

          </>

        )}

      </ResourceMessage>


      {selected && (

        <div className="border rounded-xl p-4 mt-4">

          <div className="local-actions">

            <h3 className="font-semibold">{uiText("Audit entry ")}{selected.id}

            </h3>

            <button
              className={button}
              type="button"
              onClick={() =>
                setSelected(null)
              }
            >{uiText("Close details")}</button>

          </div>

          <pre className="whitespace-pre-wrap break-all text-xs mt-3">

            {JSON.stringify(
              selected,
              null,
              2,
            )}

          </pre>

        </div>

      )}

    </section>

  );

}