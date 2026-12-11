import {
  useCallback,
  useState,
} from "react";

import type {
  FormEvent,
} from "react";

import {
  useAuth,
} from "../context/AuthContext";

import {
  apiRequest,
} from "../services/api";

import {
  useWorkspaceResource,
} from "../components/workspace/WorkspaceUI";

import {
  downloadBlob,
  errorMessage,
} from "../services/workspaceService";


type Session = {

  id: string;

  user_agent: string | null;

  ip_address: string | null;

  last_used_at: string;

  is_current: boolean;

};


type Setup = {

  secret: string;

  qr_svg?: string;

};


export function QRImage({
  svg,
}: {
  svg?: string;
}) {

  // Render SVG in an isolated image context.
  // Never insert server HTML directly into the DOM.

  if (
    !svg
    || svg.length > 100000
  ) {

    return null;

  }

  return (

    <img
      className="df-mfa-qr"
      alt="Scan this authenticator setup QR code"
      src={
        `data:image/svg+xml;charset=utf-8,${encodeURIComponent(svg)}`
      }
    />

  );

}


export function RecoveryCodes({
  codes,
  done,
}: {
  codes: string[];
  done: () => void;
}) {

  const [saved, setSaved] =
    useState(false);

  const [notice, setNotice] =
    useState("");


  return (

    <section className="df-card df-sec-section">

      <h2>

        Save your recovery codes

      </h2>

      <p>

        Each code is shown once.
        Save them somewhere private
        before continuing.

      </p>


      <div className="df-recovery-grid">

        {codes.map(code => (

          <code
            key={code}
            dir="ltr"
          >

            {code}

          </code>

        ))}

      </div>


      <div className="local-actions">

        <button
          type="button"
          className="df-btn df-btn--secondary"
          onClick={async () => {

            try {

              await navigator.clipboard.writeText(
                codes.join("\n"),
              );

              setNotice(
                "Recovery codes copied.",
              );

            } catch {

              setNotice(
                "Copy failed. Use download or copy manually.",
              );

            }

          }}
        >

          Copy codes

        </button>


        <button
          className="df-btn df-btn--secondary"
          type="button"
          onClick={() => downloadBlob(

            new Blob(
              [codes.join("\n")],
              {
                type: "text/plain",
              },
            ),

            "docflow-recovery-codes.txt",

          )}
        >

          Download codes

        </button>

      </div>


      <p role="status">

        {notice}

      </p>


      <label>

        <input
          type="checkbox"
          checked={saved}
          onChange={event =>
            setSaved(
              event.target.checked,
            )
          }
        />

        {" "}I saved my recovery codes securely.

      </label>


      <button
        className="df-btn df-btn--primary"
        type="button"
        disabled={!saved}
        onClick={done}
      >

        Continue to sign in

      </button>

    </section>

  );

}


export default function SecurityPanel() {

  const { logout } = useAuth();

  const [setup, setSetup] =
    useState<Setup | null>(null);

  const [code, setCode] =
    useState("");

  const [password, setPassword] =
    useState("");

  const [codes, setCodes] =
    useState<string[]>([]);

  const [busy, setBusy] =
    useState(false);

  const [error, setError] =
    useState("");

  const [action, setAction] =
    useState<
      "disable" | "recovery-codes"
    >("recovery-codes");


  const load = useCallback(

    async (signal: AbortSignal) => {

      const [mfa, sessions] =
        await Promise.all([

          apiRequest<{
            enabled: boolean;
          }>(
            "/auth/mfa/status",
            {
              requiresAuth: true,
              signal,
            },
          ),

          apiRequest<{
            items: Session[];
          }>(
            "/auth/sessions",
            {
              requiresAuth: true,
              signal,
            },
          ),

        ]);

      return {

        mfa,

        sessions: sessions.items,

      };

    },

    [],

  );


  const resource =
    useWorkspaceResource(load);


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

      setError(
        errorMessage(reason),
      );

    } finally {

      setBusy(false);

    }

  }


  function startSetup() {

    void perform(

      () => apiRequest<Setup>(
        "/auth/mfa/setup",
        {
          method: "POST",
          requiresAuth: true,
        },
      ),

      result => {

        setCode("");
        setSetup(result);

      },

    );

  }


  function submit(event: FormEvent) {

    event.preventDefault();

    if (!/^\d{6}$/.test(code)) {

      setError(
        "Enter six ASCII digits.",
      );

      return;

    }

    if (!setup && !password) {

      setError(
        "Current password is required.",
      );

      return;

    }


    if (
      !setup
      && !window.confirm(

        action === "disable"

          ? "Disable MFA and sign out?"

          : "Replace all recovery codes and sign out?",

      )
    ) {

      return;

    }


    const endpoint = setup

      ? "/auth/mfa/enable"

      : `/auth/mfa/${action}`;


    void perform(

      () => apiRequest<{
        recovery_codes?: string[];
      } | undefined>(

        endpoint,

        {
          method: "POST",

          requiresAuth: true,

          body: setup
            ? { code }
            : { code, password },
        },

      ),

      result => {

        setSetup(null);
        setCode("");
        setPassword("");

        if (
          result?.recovery_codes?.length
        ) {

          setCodes(
            result.recovery_codes,
          );

        } else {

          logout();

        }

      },

    );

  }


  function revoke(session?: Session) {

    if (

      !window.confirm(

        session

          ? "Revoke this session?"

          : "Sign out of all devices?",

      )

    ) {

      return;

    }


    void perform(

      () => apiRequest(

        session

          ? `/auth/sessions/${encodeURIComponent(session.id)}`

          : "/auth/logout-all",

        {
          method: session
            ? "DELETE"
            : "POST",

          requiresAuth: true,
        },

      ),

      () => {

        if (
          !session
          || session.is_current
        ) {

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
      className="df-card df-sec-section"
      aria-label="Account security"
    >

      <h2>

        Security and active sessions

      </h2>


      {error && (

        <p
          role="alert"
          className="local-message local-message--error"
        >

          {error}

        </p>

      )}


      {resource.loading && (

        <p role="status">

          Loading security settings…

        </p>

      )}


      {resource.error && (

        <p role="alert">

          {resource.error}

          {" "}

          <button
            type="button"
            className="df-btn df-btn--secondary"
            onClick={resource.refresh}
          >

            Retry

          </button>

        </p>

      )}


      {resource.data && (

        <>

          <p>

            Two-factor authentication:

            {" "}

            <strong>

              {resource.data.mfa.enabled
                ? "Enabled"
                : "Disabled"}

            </strong>

          </p>


          {!resource.data.mfa.enabled
            && !setup && (

              <button
                className="df-btn df-btn--primary"
                disabled={busy}
                type="button"
                onClick={startSetup}
              >

                Set up authenticator

              </button>

          )}


          {(setup || resource.data.mfa.enabled) && (

            <form
              className="local-form"
              onSubmit={submit}
            >

              {setup ? (

                <>

                  <QRImage svg={setup.qr_svg} />

                  <label className="local-field">

                    <span>

                      Manual setup key

                    </span>

                    <input
                      value={setup.secret}
                      readOnly
                      dir="ltr"
                    />

                  </label>

                  <p>

                    Use your authenticator
                    to generate a code.
                    Never share this key.

                  </p>

                </>

              ) : (

                <>

                  <label className="local-field">

                    <span>

                      Security action

                    </span>

                    <select
                      value={action}
                      onChange={event =>
                        setAction(
                          event.target.value === "disable"
                            ? "disable"
                            : "recovery-codes",
                        )
                      }
                    >

                      <option value="recovery-codes">

                        Regenerate recovery codes

                      </option>

                      <option value="disable">

                        Disable MFA
                        (subject to company policy)

                      </option>

                    </select>

                  </label>


                  <label className="local-field">

                    <span>

                      Current password

                    </span>

                    <input
                      type="password"
                      autoComplete="current-password"
                      value={password}
                      onChange={event =>
                        setPassword(event.target.value)
                      }
                      required
                    />

                  </label>

                </>

              )}


              <label className="local-field">

                <span>

                  Verification code

                </span>

                <input
                  dir="ltr"
                  autoComplete="one-time-code"
                  inputMode="numeric"
                  pattern="[0-9]{6}"
                  maxLength={6}
                  value={code}
                  onChange={event =>
                    setCode(event.target.value)
                  }
                  required
                />

              </label>


              <div className="local-actions">

                <button
                  className="df-btn df-btn--primary"
                  disabled={busy}
                >

                  {setup
                    ? "Enable MFA"
                    : "Confirm security action"}

                </button>


                {setup && (

                  <button
                    type="button"
                    className="df-btn df-btn--secondary"
                    disabled={busy}
                    onClick={() => {

                      setSetup(null);

                      setCode("");

                    }}
                  >

                    Cancel setup

                  </button>

                )}

              </div>

            </form>

          )}


          <h3>

            Active devices

          </h3>


          {resource.data.sessions.length === 0 && (

            <p>

              No active sessions returned.

            </p>

          )}


          <div className="df-session-list">

            {resource.data.sessions.map(session => (

              <article key={session.id}>

                <strong dir="auto">

                  {session.user_agent
                    || "Unknown device"}

                </strong>

                <p>

                  IP: {session.ip_address || "Unavailable"}

                  {" · "}

                  {session.is_current
                    ? "Current session"
                    : "Other session"}

                </p>

                <p>

                  Last used: {session.last_used_at}

                </p>

                <button
                  className="df-btn df-btn--secondary"
                  disabled={busy}
                  onClick={() => revoke(session)}
                  type="button"
                >

                  {session.is_current
                    ? "Sign out this device"
                    : "Revoke session"}

                </button>

              </article>

            ))}

          </div>


          <button
            type="button"
            className="df-btn df-btn--secondary"
            disabled={busy}
            onClick={() => revoke()}
          >

            Log out of all devices

          </button>

        </>

      )}

    </section>

  );

}
