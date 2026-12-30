import type { ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import LoginPage from "./LoginPage";

const auth = {
  login: vi.fn(),
  verifyMFALogin: vi.fn(),
  completeTemporaryPassword: vi.fn(),
  clearError: vi.fn(),
  isLoading: false,
  isInitializing: false,
  isAuthenticated: false,
  error: null,
};

vi.mock("../context/AuthContext", () => ({
  useAuth: () => auth,
}));

vi.mock("../components/layout/AriesAuth", () => ({
  default: ({ children }: { children: ReactNode }) => (
    <main>{children}</main>
  ),
}));

const secret = "JBSWY3DPEHPK3PXP";
const token = "example-mfa-challenge-token";

const uri =
  "otpauth://totp/DocFlow%20AI%3Aadmin%40example.com?secret=" +
  secret +
  "&issuer=DocFlow%20AI&digits=6&period=30";

async function signIn(enrollment: boolean, enrollmentUri = uri) {
  auth.login.mockResolvedValue({
    mfa_required: true,
    challenge_token: token,
    enrollment_required: enrollment,
    ...(enrollment
      ? { secret, otpauth_uri: enrollmentUri }
      : {}),
  });

  const user = userEvent.setup();

  render(
    <MemoryRouter>
      <LoginPage />
    </MemoryRouter>
  );

  await user.type(
    screen.getByLabelText("Email address"),
    "admin@example.com"
  );

  await user.type(
    screen.getByLabelText("Password"),
    "Example-password-123"
  );

  await user.click(
    screen.getByRole("button", { name: "Sign In" })
  );

  return user;
}

beforeEach(() => {
  vi.clearAllMocks();
});

describe("MFA login", () => {
  it("changes the store QR without changing the account or submitting the form", async () => {
    const user = await signIn(true);
    const account = screen.getByRole("img", { name: "Scan this authenticator setup QR code" });
    const original = account.innerHTML;
    const toggle = screen.getByRole("button", { name: /Need Google Authenticator/ });
    const panel = document.getElementById(toggle.getAttribute("aria-controls")!)!;
    expect(panel).toHaveAttribute("inert");
    await user.click(toggle);
    expect(panel).not.toHaveAttribute("inert");
    const appQR = screen.getByRole("img", { name: "Google Authenticator mobile app download QR" });
    const android = appQR.innerHTML;
    expect(screen.getByRole("link", { name: "Google Play" })).toHaveAttribute(
      "href", "https://play.google.com/store/apps/details?id=com.google.android.apps.authenticator2",
    );
    await user.click(screen.getByRole("button", { name: "iOS" }));
    expect(appQR.innerHTML).not.toBe(android);
    expect(screen.getByRole("link", { name: "App Store" })).toHaveAttribute(
      "href", "https://apps.apple.com/app/google-authenticator/id388497605",
    );
    await user.click(screen.getByRole("button", { name: "Android" }));
    expect(appQR.innerHTML).toBe(android);
    expect(account.innerHTML).toBe(original);
    expect(auth.verifyMFALogin).not.toHaveBeenCalled();
  });

  it.each(["https://example.com", uri + "x".repeat(2400)])(
    "keeps manual setup available when enrollment cannot be rendered (%#)",
    async (invalidUri) => {
      await signIn(true, invalidUri);
      expect(screen.queryByRole("img", { name: "Scan this authenticator setup QR code" })).toBeNull();
      expect(screen.getByRole("button", { name: /Use a setup key/i })).toHaveAttribute("aria-expanded", "true");
      expect(screen.getByLabelText("Authenticator setup key")).toHaveValue(secret);
    },
  );

  it(
    "generates a QR from otpauth_uri without qr_svg, includes distinct app-download QR, and collapses the setup key",
    async () => {
      await signIn(true);

      const enrollmentQr = screen.getByRole("img", {
        name: "Scan this authenticator setup QR code",
      });
      const appDownloadQr = screen.getByRole("img", {
        name: "Google Authenticator mobile app download QR",
      });

      expect(enrollmentQr).toBeInTheDocument();
      expect(appDownloadQr).toBeInTheDocument();
      expect(enrollmentQr).not.toBe(appDownloadQr);

      const setupKeyToggle = screen.getByRole("button", {
        name: /Can't scan\? Use a setup key/i,
      });
      expect(setupKeyToggle).toHaveAttribute("aria-expanded", "false");

      const key = screen.getByLabelText(
        "Authenticator setup key"
      );

      expect(
        key.closest("[data-accordion-panel]")
      ).toHaveAttribute("data-open", "false");

      expect(key).toHaveValue(secret);
    }
  );

  it(
    "does not display enrollment secrets on normal MFA login",
    async () => {
      await signIn(false);

      expect(
        screen.queryByRole("img", {
          name: "Scan this authenticator setup QR code",
        })
      ).not.toBeInTheDocument();

      expect(
        screen.queryByLabelText("Authenticator setup key")
      ).not.toBeInTheDocument();

      expect(
        screen.getByLabelText("Verification code")
      ).toBeInTheDocument();

      expect(
        screen.getByRole("button", {
          name: "Use a recovery code",
        })
      ).toBeInTheDocument();
    }
  );

  it(
    "submits the original MFA challenge, six-digit code and tenant sign-in email",
    async () => {
      auth.verifyMFALogin.mockResolvedValue({
        recovery_codes: [],
      });

      const user = await signIn(true);

      await user.type(
        screen.getByLabelText("Verification code"),
        "123456"
      );

      await user.click(
        screen.getByRole("button", {
          name: "Verify and sign in",
        })
      );

      expect(auth.verifyMFALogin).toHaveBeenCalledWith({
        challenge_token: token,
        code: "123456",
        email: "admin@example.com",
      });
    }
  );

  it(
    "normalizes pasted verification codes with spaces or hyphens into six digits",
    async () => {
      auth.verifyMFALogin.mockResolvedValue({
        recovery_codes: [],
      });

      const user = await signIn(false);
      const codeInput = screen.getByLabelText("Verification code");

      fireEvent.paste(codeInput, {
        clipboardData: {
          getData: () => "482 - 917",
        },
      });

      expect(codeInput).toHaveValue("482917");

      await user.click(
        screen.getByRole("button", {
          name: "Verify and sign in",
        })
      );

      expect(auth.verifyMFALogin).toHaveBeenCalledWith({
        challenge_token: token,
        code: "482917",
        email: "admin@example.com",
      });
    }
  );

  it(
    "supports recovery-code MFA verification and one-time recovery code acknowledgement",
    async () => {
      const recoveryHex = "a1b2c3d4e5f60718293a4b5c6d7e8f90";
      auth.verifyMFALogin.mockResolvedValue({
        recovery_codes: [recoveryHex, "11112222333344445555666677778888"],
      });

      const user = await signIn(false);

      await user.click(
        screen.getByRole("button", { name: "Use a recovery code" })
      );

      const recoveryInput = screen.getByLabelText("Recovery code");
      await user.type(recoveryInput, "short");
      await user.click(
        screen.getByRole("button", { name: "Verify and sign in" })
      );

      expect(screen.getByRole("alert")).toHaveTextContent(
        "Enter a valid recovery code."
      );

      fireEvent.paste(recoveryInput, {
        clipboardData: {
          getData: () => recoveryHex,
        },
      });

      await user.click(
        screen.getByRole("button", { name: "Verify and sign in" })
      );

      expect(auth.verifyMFALogin).toHaveBeenCalledWith({
        challenge_token: token,
        code: recoveryHex,
        email: "admin@example.com",
      });

      expect(
        await screen.findByRole("heading", {
          name: "Save your recovery codes",
        })
      ).toBeInTheDocument();

      const continueBtn = screen.getByRole("button", {
        name: "Continue to workspace",
      });
      expect(continueBtn).toBeDisabled();

      await user.click(
        screen.getByRole("checkbox", {
          name: "I saved my recovery codes securely.",
        })
      );
      expect(continueBtn).toBeEnabled();
      await user.click(continueBtn);
    }
  );

  it(
    "validates and completes temporary password replacement",
    async () => {
      auth.login.mockRejectedValue(
        new Error("Temporary password change required")
      );
      auth.completeTemporaryPassword.mockResolvedValue(undefined);

      const user = userEvent.setup();
      render(
        <MemoryRouter>
          <LoginPage />
        </MemoryRouter>
      );

      await user.type(
        screen.getByLabelText("Email address"),
        "emp@example.com"
      );
      await user.type(
        screen.getByLabelText("Password"),
        "Temp-Pass-12345"
      );
      await user.click(screen.getByRole("button", { name: "Sign In" }));

      expect(
        await screen.findByRole("heading", { name: "Create a new password" })
      ).toBeInTheDocument();

      await user.type(screen.getByLabelText("New password"), "short");
      await user.type(
        screen.getByLabelText("Confirm new password"),
        "short"
      );
      await user.click(
        screen.getByRole("button", { name: "Update password" })
      );
      expect(screen.getByRole("alert")).toHaveTextContent(
        "Use at least 12 characters."
      );

      await user.clear(screen.getByLabelText("New password"));
      await user.clear(screen.getByLabelText("Confirm new password"));
      await user.type(
        screen.getByLabelText("New password"),
        "Strong-Unique-Pass-2026!"
      );
      await user.type(
        screen.getByLabelText("Confirm new password"),
        "Mismatch-Pass-2026!"
      );
      await user.click(
        screen.getByRole("button", { name: "Update password" })
      );
      expect(screen.getByRole("alert")).toHaveTextContent(
        "Passwords do not match."
      );

      await user.clear(screen.getByLabelText("Confirm new password"));
      await user.type(
        screen.getByLabelText("Confirm new password"),
        "Strong-Unique-Pass-2026!"
      );
      await user.click(
        screen.getByRole("button", { name: "Update password" })
      );

      expect(auth.completeTemporaryPassword).toHaveBeenCalledWith({
        email: "emp@example.com",
        temporary_password: "Temp-Pass-12345",
        new_password: "Strong-Unique-Pass-2026!",
      });
      expect(
        await screen.findByText(
          "Password updated. Sign in with your new password."
        )
      ).toBeInTheDocument();
    }
  );
});
