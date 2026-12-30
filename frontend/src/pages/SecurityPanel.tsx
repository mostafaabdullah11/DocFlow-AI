import { useCallback, useState } from "react";
import type { FormEvent } from "react";
import { useUiText } from "../context/LanguageContext";
import { useAuth } from "../context/AuthContext";
import { apiRequest } from "../services/api";
import { useWorkspaceResource } from "../components/workspace/WorkspaceUI";
import { downloadBlob, errorMessage } from "../services/workspaceService";
import { V22Icon } from "../components/ui";
import {
  GoogleAuthenticatorMark,
  AuthenticatorDownload,
  canRenderEnrollment,
  EnrollmentQR,
} from "../components/auth/AuthenticatorQR";
import { SixDigitCodeInput } from "./LoginPage";
import type { MFASetupResponse } from "../types/auth";

type Session = {
  id: string;
  user_agent: string | null;
  ip_address: string | null;
  last_used_at: string;
  is_current: boolean;
};

type Setup = Pick<MFASetupResponse, "secret"> & {
  otpauth_uri?: string;
  qr_svg?: string;
};

export function QRImage({ svg }: { svg?: string }) {
  const uiText = useUiText();

  if (!svg || svg.length > 100000) {
    return null;
  }

  return (
    <div className="flex justify-center">
      <div className="df-qr-safe">
        <img
          className="w-48 h-48 block"
          alt={uiText("Scan this authenticator setup QR code")}
          src={`data:image/svg+xml;charset=utf-8,${encodeURIComponent(svg)}`}
        />
      </div>
    </div>
  );
}

export function RecoveryCodes({
  codes,
  done,
}: {
  codes: string[];
  done: () => void;
}) {
  const uiText = useUiText();

  const [saved, setSaved] = useState(false);
  const [notice, setNotice] = useState("");

  return (
    <section className="card-crisp p-6 space-y-4">
      <div>
        <h2 className="text-[16.5px] font-bold text-[#101828]">
          {uiText("Save your recovery codes")}
        </h2>
        <p className="text-[13px] text-[#667085] mt-0.5">
          {uiText(
            "Each code is shown once. Save them somewhere private before continuing.",
          )}
        </p>
      </div>

      <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 rounded-xl border border-[#EAECF0] bg-[#F8FAFC] p-3.5">
        {codes.map((code) => (
          <code
            key={code}
            dir="ltr"
            className="rounded-lg bg-white border border-[#EAECF0] px-2.5 py-1.5 text-center font-mono text-[12.5px] font-bold text-[#101828]"
          >
            {code}
          </code>
        ))}
      </div>

      <div className="flex flex-wrap items-center gap-2.5">
        <button
          type="button"
          className="df-btn"
          onClick={async () => {
            try {
              await navigator.clipboard.writeText(codes.join("\n"));
              setNotice("Recovery codes copied.");
            } catch {
              setNotice("Copy failed. Use download or copy manually.");
            }
          }}
        >
          <V22Icon name="copy" size={14} />
          <span>{uiText("Copy codes")}</span>
        </button>

        <button
          className="df-btn"
          type="button"
          onClick={() =>
            downloadBlob(
              new Blob([codes.join("\n")], { type: "text/plain" }),
              "docflow-recovery-codes.txt",
            )
          }
        >
          <V22Icon name="download" size={14} />
          <span>{uiText("Download codes")}</span>
        </button>
      </div>

      {notice && (
        <p role="status" className="text-[12.5px] font-semibold text-[#1D63ED]">
          {uiText(notice)}
        </p>
      )}

      <label className="flex items-center gap-2 text-[13px] font-medium text-[#344054] cursor-pointer">
        <input
          type="checkbox"
          checked={saved}
          onChange={(event) => setSaved(event.target.checked)}
          className="w-4 h-4 rounded border-[#D0D5DD] text-[#1D63ED]"
        />
        <span>{uiText("I saved my recovery codes securely.")}</span>
      </label>

      <button
        className="df-btn df-btn--primary"
        type="button"
        disabled={!saved}
        onClick={done}
      >
        {uiText("Continue to sign in")}
      </button>
    </section>
  );
}

export default function SecurityPanel() {
  const uiText = useUiText();
  const { logout, user } = useAuth();

  const [setup, setSetup] = useState<Setup | null>(null);
  const [code, setCode] = useState("");
  const [password, setPassword] = useState("");
  const [codes, setCodes] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [action, setAction] = useState<"disable" | "recovery-codes">(
    "recovery-codes",
  );

  const load = useCallback(async (signal: AbortSignal) => {
    const [mfa, sessions] = await Promise.all([
      apiRequest<{ enabled: boolean }>("/auth/mfa/status", {
        requiresAuth: true,
        signal,
      }),
      apiRequest<{ items: Session[] }>("/auth/sessions", {
        requiresAuth: true,
        signal,
      }),
    ]);

    return { mfa, sessions: sessions.items };
  }, []);

  const resource = useWorkspaceResource(load);

  async function perform<T>(
    work: () => Promise<T>,
    success: (result: T) => void,
  ) {
    if (busy) return;
    setBusy(true);
    setError("");

    try {
      success(await work());
    } catch (reason) {
      setError(errorMessage(reason));
    } finally {
      setBusy(false);
    }
  }

  function startSetup() {
    void perform(
      () =>
        apiRequest<Setup>("/auth/mfa/setup", {
          method: "POST",
          requiresAuth: true,
        }),
      (result) => {
        setCode("");
        setSetup(result);
      },
    );
  }

  function submit(event: FormEvent) {
    event.preventDefault();

    if (!/^\d{6}$/.test(code)) {
      setError("Enter six ASCII digits.");
      return;
    }

    if (!setup && !password) {
      setError("Current password is required.");
      return;
    }

    if (
      !setup &&
      !window.confirm(
        uiText(action === "disable"
          ? "Disable MFA and sign out?"
          : "Replace all recovery codes and sign out?"),
      )
    ) {
      return;
    }

    const endpoint = setup ? "/auth/mfa/enable" : `/auth/mfa/${action}`;

    void perform(
      () =>
        apiRequest<{ recovery_codes?: string[] } | undefined>(endpoint, {
          method: "POST",
          requiresAuth: true,
          body: setup ? { code, email: user?.email } : { code, password },
        }),
      (result) => {
        setSetup(null);
        setCode("");
        setPassword("");

        if (result?.recovery_codes?.length) {
          setCodes(result.recovery_codes);
        } else {
          logout();
        }
      },
    );
  }

  function revoke(session?: Session) {
    if (
      !window.confirm(
        uiText(session ? "Revoke this session?" : "Sign out of all devices?"),
      )
    ) {
      return;
    }

    void perform(
      () =>
        apiRequest(
          session
            ? `/auth/sessions/${encodeURIComponent(session.id)}`
            : "/auth/logout-all",
          {
            method: session ? "DELETE" : "POST",
            requiresAuth: true,
          },
        ),
      () => {
        if (!session || session.is_current) {
          logout();
        } else {
          resource.refresh();
        }
      },
    );
  }

  if (codes.length) {
    return (
      <RecoveryCodes
        codes={codes}
        done={() => {
          setCodes([]);
          logout();
        }}
      />
    );
  }

  return (
    <section
      className="card-crisp p-6 space-y-5"
      aria-label={uiText("Account security")}
    >
      <h2 className="text-[16px] font-bold text-[#101828]">
        {uiText("Security and active sessions")}
      </h2>

      {error && (
        <p role="alert" className="local-message local-message--error">
          {uiText(error)}
        </p>
      )}

      {resource.loading && (
        <p role="status" className="text-[13px] text-[#667085]">
          {uiText("Loading security settings…")}
        </p>
      )}

      {resource.error && (
        <p
          role="alert"
          className="local-message local-message--error flex items-center justify-between gap-2"
        >
          <span>{resource.error}</span>
          <button type="button" className="df-btn" onClick={resource.refresh}>
            {uiText("Retry")}
          </button>
        </p>
      )}

      {resource.data && (
        <div className="space-y-5">
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[#EAECF0] bg-[#F8FAFC] p-4">
            <p className="text-[13.5px] text-[#344054]">
              {uiText("Two-factor authentication:")}{" "}
              <strong
                className={`ms-1 inline-flex items-center px-2.5 py-0.5 rounded-full text-[11.5px] font-semibold border ${
                  resource.data.mfa.enabled
                    ? "bg-emerald-50 text-emerald-700 border-emerald-200"
                    : "bg-amber-50 text-amber-700 border-amber-200"
                }`}
              >
                {resource.data.mfa.enabled
                  ? uiText("Enabled")
                  : uiText("Disabled")}
              </strong>
            </p>

            {!resource.data.mfa.enabled && !setup && (
              <button
                className="df-btn df-btn--primary"
                disabled={busy}
                type="button"
                onClick={startSetup}
              >
                <V22Icon name="shield" size={15} />
                <span>{uiText("Set up authenticator")}</span>
              </button>
            )}
          </div>

          {(setup || resource.data.mfa.enabled) && (
            <form className="local-form space-y-4" onSubmit={submit}>
              {setup ? (
                <div className="space-y-3">
                  <div className="rounded-xl border border-[#EAECF0] bg-[#F8FAFC] p-4 space-y-3.5">
                    <div className="flex items-center gap-2 text-[13.5px] font-bold text-[#101828]">
                      <GoogleAuthenticatorMark size={18} />
                      <span>{uiText("Account Enrollment QR")}</span>
                    </div>

                    {canRenderEnrollment(setup.otpauth_uri) ? (
                      <div className="flex justify-center">
                        <EnrollmentQR uri={setup.otpauth_uri} />
                      </div>
                    ) : (
                      <QRImage svg={setup.qr_svg} />
                    )}

                    <label className="local-field">
                      <span>{uiText("Manual setup key")}</span>
                      <input
                        value={setup.secret}
                        readOnly
                        dir="ltr"
                        className="font-mono"
                      />
                    </label>

                    <p className="text-[12px] text-[#667085]">
                      {uiText(
                        "Use your authenticator to generate a code. Never share this key.",
                      )}
                    </p>
                  </div>

                  <AuthenticatorDownload />
                </div>
              ) : (
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                  <label className="local-field">
                    <span>{uiText("Security action")}</span>
                    <select
                      value={action}
                      onChange={(event) =>
                        setAction(
                          event.target.value === "disable"
                            ? "disable"
                            : "recovery-codes",
                        )
                      }
                    >
                      <option value="recovery-codes">
                        {uiText("Regenerate recovery codes")}
                      </option>
                      <option value="disable">
                        {uiText("Disable MFA (subject to company policy)")}
                      </option>
                    </select>
                  </label>

                  <label className="local-field">
                    <span>{uiText("Current password")}</span>
                    <input
                      type="password"
                      autoComplete="current-password"
                      value={password}
                      onChange={(event) => setPassword(event.target.value)}
                      required
                    />
                  </label>
                </div>
              )}

              <div className="max-w-xs space-y-1.5">
                <label
                  htmlFor="security-mfa-code"
                  className="block text-[12.5px] font-semibold text-[#344054]"
                >
                  {uiText("Verification code")}
                </label>
                <SixDigitCodeInput
                  id="security-mfa-code"
                  value={code}
                  disabled={busy}
                  onChange={(digits) => setCode(digits)}
                />
              </div>

              <div className="flex flex-wrap items-center gap-2.5">
                <button
                  type="submit"
                  className="df-btn df-btn--primary"
                  disabled={busy}
                >
                  {setup
                    ? uiText("Enable MFA")
                    : uiText("Confirm security action")}
                </button>

                {setup && (
                  <button
                    type="button"
                    className="df-btn"
                    disabled={busy}
                    onClick={() => {
                      setSetup(null);
                      setCode("");
                    }}
                  >
                    {uiText("Cancel setup")}
                  </button>
                )}
              </div>
            </form>
          )}

          <div className="pt-4 border-t border-[#EAECF0] space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-[15px] font-bold text-[#101828]">
                {uiText("Active devices")}
              </h3>

              <button
                type="button"
                className="df-btn !min-h-[34px] !text-[12px]"
                disabled={busy}
                onClick={() => revoke()}
              >
                {uiText("Log out of all devices")}
              </button>
            </div>

            {resource.data.sessions.length === 0 && (
              <p className="text-[13px] text-[#667085]">
                {uiText("No active sessions returned.")}
              </p>
            )}

            <div className="space-y-2.5">
              {resource.data.sessions.map((session) => (
                <article
                  key={session.id}
                  className="rounded-xl border border-[#EAECF0] bg-[#F8FAFC] p-4 flex flex-wrap items-center justify-between gap-3"
                >
                  <div className="space-y-1 min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <strong
                        dir="auto"
                        className="text-[13.5px] font-semibold text-[#101828] break-all"
                      >
                        {session.user_agent || uiText("Unknown device")}
                      </strong>
                      <span
                        className={`px-2 py-0.5 rounded-full text-[10.5px] font-bold border ${
                          session.is_current
                            ? "bg-emerald-50 text-emerald-700 border-emerald-200"
                            : "bg-slate-100 text-slate-600 border-slate-200"
                        }`}
                      >
                        {session.is_current
                          ? uiText("Current session")
                          : uiText("Other session")}
                      </span>
                    </div>
                    <p className="text-[12px] text-[#667085]">
                      {uiText("IP: ")}
                      {session.ip_address || uiText("Unavailable")}
                      {" · "}
                      {uiText("Last used: ")}
                      {session.last_used_at}
                    </p>
                  </div>

                  <button
                    className="df-btn !min-h-[34px] !px-3 !text-[12px]"
                    disabled={busy}
                    onClick={() => revoke(session)}
                    type="button"
                  >
                    {session.is_current
                      ? uiText("Sign out this device")
                      : uiText("Revoke session")}
                  </button>
                </article>
              ))}
            </div>
          </div>
        </div>
      )}
    </section>
  );
}
