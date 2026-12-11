import { useState } from "react";
import type { FormEvent } from "react";

import {
    Link,
    Navigate,
    useLocation,
} from "react-router-dom";

import { useAuth } from "../context/AuthContext";

import { isMFAChallenge } from "../types/auth";

import type {
    MFAChallengeResponse,
    LoginResponse,
} from "../types/auth";

import AriesAuth from "../components/layout/AriesAuth";
import { QRImage } from "./SecurityPanel";
import { downloadBlob } from "../services/workspaceService";
import AriesIcon from "../components/common/AriesIcon";

type Challenge = MFAChallengeResponse & {
    enrollment_required?: boolean;
    secret?: string;
    otpauth_uri?: string;
    qr_svg?: string;
};

type VerifiedLogin = LoginResponse & {
    recovery_codes?: string[];
};

type Stage =
    | "credentials"
    | "mfa"
    | "temporary";

function destination(state: unknown): string {
    if (
        state
        && typeof state === "object"
        && "from" in state
        && typeof state.from === "string"
    ) {
        const from = state.from;

        if (
            from.startsWith("/")
            && !from.startsWith("//")
            && !from.includes("\\")
            && !from.startsWith("/login")
            && !from.startsWith("/register")
        ) {
            return from;
        }
    }

    return "/dashboard";
}

export default function LoginPage() {
    const {
        login,
        verifyMFALogin,
        completeTemporaryPassword,
        isLoading,
        isInitializing,
        isAuthenticated,
        error,
        clearError,
    } = useAuth();

    const location = useLocation();

    const [stage, setStage] =
        useState<Stage>("credentials");

    const [email, setEmail] = useState("");
    const [password, setPassword] = useState("");
    const [visible, setVisible] = useState(false);

    const [challenge, setChallenge] =
        useState<Challenge | null>(null);

    const [code, setCode] = useState("");
    const [useRecovery, setUseRecovery] =
        useState(false);

    const [newPassword, setNewPassword] =
        useState("");

    const [confirmPassword, setConfirmPassword] =
        useState("");

    const [recoveryCodes, setRecoveryCodes] =
        useState<string[]>([]);

    const [savedCodes, setSavedCodes] =
        useState(false);

    const [localError, setLocalError] =
        useState("");

    const [notice, setNotice] =
        useState("");

    const [errors, setErrors] = useState<{
        email?: string;
        password?: string;
    }>({});

    function resetChallenge() {
        setChallenge(null);
        setCode("");
        setUseRecovery(false);
        setStage("credentials");
        setPassword("");
        setLocalError("");
        clearError();
    }

    async function submitCredentials() {
        const next: typeof errors = {};

        if (
            !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(
                email.trim(),
            )
        ) {
            next.email =
                "Enter a valid email address.";
        }

        if (!password) {
            next.password =
                "Password is required.";
        }

        setErrors(next);

        if (Object.keys(next).length) {
            return;
        }

        try {
            const result = await login({
                email: email.trim().toLowerCase(),
                password,
            });

            if (
                result
                && isMFAChallenge(result)
            ) {
                setChallenge(
                    result as Challenge,
                );

                setStage("mfa");
                setCode("");
                setPassword("");
            }

        } catch (reason) {
            const text =
                reason instanceof Error
                    ? reason.message
                    : "";

            if (
                text.toLowerCase().includes(
                    "password change required",
                )
            ) {
                setStage("temporary");
                clearError();
            }
        }
    }

    async function submitMFA() {
        if (
            !challenge
            || !verifyMFALogin
        ) return;

        const entered = code.trim();

        const valid = useRecovery
            ? /^[a-fA-F0-9]{32}$/.test(entered)
            : /^\d{6}$/.test(entered);

        if (!valid) {
            setLocalError(
                useRecovery
                    ? "Enter a valid recovery code."
                    : "Enter the six-digit verification code.",
            );

            return;
        }

        try {
            const result = (
                await verifyMFALogin({
                    challenge_token:
                        challenge.challenge_token,
                    code: entered,
                })
            ) as VerifiedLogin;

            setChallenge(null);
            setCode("");

            if (result.recovery_codes?.length) {
                setRecoveryCodes(
                    result.recovery_codes,
                );

                setSavedCodes(false);
            }

        } catch {
            setCode("");
        }
    }

    async function submitTemporaryPassword() {
        if (!completeTemporaryPassword) {
            setLocalError(
                "Password completion is unavailable.",
            );

            return;
        }

        if (newPassword.length < 12) {
            setLocalError(
                "Use at least 12 characters.",
            );

            return;
        }

        if (newPassword !== confirmPassword) {
            setLocalError(
                "Passwords do not match.",
            );

            return;
        }

        if (
            newPassword === password
            || newPassword.toLowerCase()
                === email.trim().toLowerCase()
        ) {
            setLocalError(
                "Choose a new, unique password.",
            );

            return;
        }

        try {
            await completeTemporaryPassword({
                email: email.trim().toLowerCase(),
                temporary_password: password,
                new_password: newPassword,
            });

            setPassword("");
            setNewPassword("");
            setConfirmPassword("");

            setStage("credentials");

            setNotice(
                "Password updated. Sign in with your new password.",
            );

        } catch {
            // AuthContext displays server errors.
        }
    }

    async function onSubmit(
        event: FormEvent<HTMLFormElement>,
    ) {
        event.preventDefault();

        if (isLoading || isInitializing) {
            return;
        }

        setLocalError("");
        setNotice("");

        if (stage === "mfa") {
            await submitMFA();
        } else if (stage === "temporary") {
            await submitTemporaryPassword();
        } else {
            await submitCredentials();
        }
    }

    if (isInitializing) {
        return (
            <div
                className="aries-full-loading"
                role="status"
            >
                <span className="aries-spinner" />
                Checking your session...
            </div>
        );
    }

    if (recoveryCodes.length > 0) {
        return (
            <AriesAuth kind="login">
                <h1 className="aries-auth-title">
                    Save your recovery codes
                </h1>

                <p className="aries-auth-description">
                    Each code can be used once if you lose
                    access to your authenticator.
                    Store them securely.
                </p>

                <div
                    style={{
                        display: "grid",
                        gap: 8,
                        margin: "16px 0",
                    }}
                >
                    {recoveryCodes.map(item => (
                        <code
                            key={item}
                            dir="ltr"
                            style={{
                                padding: 8,
                                overflowWrap: "anywhere",
                                border: "1px solid #94a3b8",
                                borderRadius: 8,
                            }}
                        >
                            {item}
                        </code>
                    ))}
                </div>

                <button
                    type="button"
                    className="aries-btn aries-btn--full"
                    onClick={async () => {
                        try {
                            await navigator.clipboard.writeText(
                                recoveryCodes.join("\n"),
                            );

                            setNotice(
                                "Recovery codes copied.",
                            );

                        } catch {
                            setNotice(
                                "Copy the codes manually.",
                            );
                        }
                    }}
                >
                    Copy recovery codes

                </button>

                <button
                    type="button"
                    className="aries-btn aries-btn--full"
                    onClick={() => downloadBlob(

                        new Blob(
                            [recoveryCodes.join("\n")],
                            {
                                type: "text/plain",
                            },
                        ),

                        "docflow-recovery-codes.txt",

                    )}
                >

                    Download recovery codes

                </button>

                {notice && (
                    <p role="status">{notice}</p>
                )}

                <label
                    style={{
                        display: "flex",
                        alignItems: "flex-start",
                        gap: 8,
                        margin: "16px 0",
                    }}
                >
                    <input
                        type="checkbox"
                        checked={savedCodes}
                        onChange={event =>
                            setSavedCodes(
                                event.target.checked,
                            )
                        }
                    />

                    I saved my recovery codes securely.
                </label>

                <button
                    type="button"
                    disabled={!savedCodes}
                    className="aries-btn aries-btn--primary aries-btn--full"
                    onClick={() => {
                        setRecoveryCodes([]);
                        setNotice("");
                    }}
                >
                    Continue to workspace
                </button>
            </AriesAuth>
        );
    }

    if (isAuthenticated) {
        return (
            <Navigate
                to={destination(location.state)}
                replace
            />
        );
    }

    return (
        <AriesAuth kind="login">
            <h1 className="aries-auth-title">
                {stage === "mfa"
                    ? (
                        challenge?.enrollment_required
                            ? "Set up two-factor authentication"
                            : "Two-factor authentication"
                    )
                    : stage === "temporary"
                        ? "Create a new password"
                        : "Sign in to DocFlow AI"}
            </h1>

            <p className="aries-auth-description">
                {stage === "mfa"
                    ? "Verify your identity to access the workspace."
                    : stage === "temporary"
                        ? "Replace your temporary password before continuing."
                        : "Access your company financial automation workspace."}
            </p>

            {(error || localError) && (
                <div
                    className="aries-alert aries-alert--error"
                    role="alert"
                >
                    <AriesIcon
                        name="info"
                        size={17}
                    />

                    <span>{localError || error}</span>
                </div>
            )}

            {notice && (
                <p role="status">{notice}</p>
            )}

            <form
                className="aries-form"
                onSubmit={onSubmit}
                noValidate
            >
                {stage === "credentials" && (
                    <>
                        <div className="aries-field">
                            <label htmlFor="login-email">
                                Work email address
                            </label>

                            <div className="aries-input-icon">
                                <AriesIcon
                                    name="mail"
                                    size={18}
                                />

                                <input
                                    id="login-email"
                                    type="email"
                                    aria-label="Email address"
                                    placeholder="name@company.com"
                                    autoComplete="username"
                                    value={email}
                                    aria-invalid={!!errors.email}
                                    onChange={event => {
                                        setEmail(
                                            event.target.value,
                                        );

                                        setErrors(previous => ({
                                            ...previous,
                                            email: undefined,
                                        }));

                                        clearError();
                                    }}
                                />
                            </div>

                            {errors.email && (
                                <small className="aries-field-error">
                                    {errors.email}
                                </small>
                            )}
                        </div>

                        <div className="aries-field">
                            <label htmlFor="login-password">
                                Password
                            </label>

                            <div className="aries-input-icon">
                                <AriesIcon
                                    name="lock"
                                    size={18}
                                />

                                <input
                                    id="login-password"
                                    type={visible ? "text" : "password"}
                                    autoComplete="current-password"
                                    placeholder="Enter your password"
                                    value={password}
                                    aria-invalid={!!errors.password}
                                    onChange={event => {
                                        setPassword(
                                            event.target.value,
                                        );

                                        setErrors(previous => ({
                                            ...previous,
                                            password: undefined,
                                        }));

                                        clearError();
                                    }}
                                />

                                <button
                                    type="button"
                                    className="aries-eye-button"
                                    aria-label={
                                        visible
                                            ? "Hide password"
                                            : "Show password"
                                    }
                                    onClick={() =>
                                        setVisible(v => !v)
                                    }
                                >
                                    <AriesIcon
                                        name={
                                            visible
                                                ? "eye-off"
                                                : "eye"
                                        }
                                    />
                                </button>
                            </div>

                            {errors.password && (
                                <small className="aries-field-error">
                                    {errors.password}
                                </small>
                            )}
                        </div>
                    </>
                )}

                {stage === "mfa" && challenge && (
                    <>
                        {challenge.enrollment_required && (
                            <div className="aries-field">
                                <p>
                                    Open your authenticator app
                                    and add a time-based account.
                                    Enter the setup key below.
                                </p>

                                <QRImage svg={challenge.qr_svg} />
                                <label htmlFor="mfa-secret">
                                    Authenticator setup key
                                </label>

                                <input
                                    id="mfa-secret"
                                    readOnly
                                    dir="ltr"
                                    value={challenge.secret ?? ""}
                                />

                                <p>
                                    Account: {email}
                                </p>

                                <small>
                                    The setup expires after five minutes.
                                    Never share this key.
                                </small>
                            </div>
                        )}

                        <div className="aries-field">
                            <label htmlFor="login-mfa-code">
                                {useRecovery
                                    ? "Recovery code"
                                    : "Verification code"}
                            </label>

                            <input
                                id="login-mfa-code"
                                type="text"
                                dir="ltr"
                                autoComplete="one-time-code"
                                inputMode={
                                    useRecovery
                                        ? "text"
                                        : "numeric"
                                }
                                maxLength={
                                    useRecovery
                                        ? 32
                                        : 6
                                }
                                value={code}
                                placeholder={
                                    useRecovery
                                        ? "Enter a recovery code"
                                        : "000000"
                                }
                                onChange={event => {
                                    setCode(
                                        useRecovery
                                            ? event.target.value.trim()
                                            : event.target.value.replace(
                                                /\D/g,
                                                "",
                                            ),
                                    );

                                    setLocalError("");
                                    clearError();
                                }}
                            />
                        </div>

                        {!challenge.enrollment_required && (
                            <button
                                type="button"
                                className="aries-btn"
                                disabled={isLoading}
                                onClick={() => {
                                    setUseRecovery(v => !v);
                                    setCode("");
                                    setLocalError("");
                                    clearError();
                                }}
                            >
                                {useRecovery
                                    ? "Use authenticator code"
                                    : "Use a recovery code"}
                            </button>
                        )}
                    </>
                )}

                {stage === "temporary" && (
                    <>
                        <div className="aries-field">
                            <label htmlFor="new-password">
                                New password
                            </label>

                            <input
                                id="new-password"
                                type="password"
                                autoComplete="new-password"
                                minLength={12}
                                maxLength={128}
                                value={newPassword}
                                onChange={event =>
                                    setNewPassword(
                                        event.target.value,
                                    )
                                }
                            />
                        </div>

                        <div className="aries-field">
                            <label htmlFor="confirm-new-password">
                                Confirm new password
                            </label>

                            <input
                                id="confirm-new-password"
                                type="password"
                                autoComplete="new-password"
                                value={confirmPassword}
                                onChange={event =>
                                    setConfirmPassword(
                                        event.target.value,
                                    )
                                }
                            />
                        </div>
                    </>
                )}

                <button
                    type="submit"
                    className="aries-btn aries-btn--primary aries-btn--full"
                    disabled={isLoading}
                >
                    {isLoading
                        ? "Signing in..."
                        : stage === "mfa"
                            ? "Verify and sign in"
                            : stage === "temporary"
                                ? "Update password"
                                : "Sign In"}
                </button>

                {stage !== "credentials" && (
                    <button
                        type="button"
                        className="aries-btn aries-btn--full"
                        disabled={isLoading}
                        onClick={resetChallenge}
                    >
                        Back to sign in
                    </button>
                )}
            </form>

            {stage === "credentials" && (
                <p className="aries-auth-alt">
                    New to DocFlow AI?{" "}

                    <Link to="/register">
                        Create company account
                    </Link>
                </p>
            )}
        </AriesAuth>
    );
}