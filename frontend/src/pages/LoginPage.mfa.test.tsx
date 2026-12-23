import type { ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import LoginPage from "./LoginPage";

const auth = {
  login: vi.fn(),
  verifyMFALogin: vi.fn(),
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

async function signIn(enrollment: boolean) {
  auth.login.mockResolvedValue({
    mfa_required: true,
    challenge_token: token,
    enrollment_required: enrollment,
    ...(enrollment
      ? { secret, otpauth_uri: uri }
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
  it(
    "generates a QR from otpauth_uri without qr_svg and hides the setup key",
    async () => {
      await signIn(true);

      expect(
        screen.getByRole("img", {
          name: "Scan this authenticator setup QR code",
        })
      ).toBeInTheDocument();

      const key = screen.getByLabelText(
        "Authenticator setup key"
      );

      expect(
        key.closest("details")
      ).not.toHaveAttribute("open");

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
    "submits the original MFA challenge token with the six-digit code",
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
      });
    }
  );
});