// FE-01 §W.1 / §W.2 — Login and company registration pages.

import type { ReactNode } from "react";

import { beforeEach, describe, expect, it, vi } from "vitest";

import { render, screen } from "@testing-library/react";

import userEvent from "@testing-library/user-event";

import { MemoryRouter } from "react-router-dom";

import LoginPage from "./LoginPage";
import RegisterPage from "./RegisterPage";
import { LanguageProvider } from "../context/LanguageContext";

const auth = {
  login: vi.fn(),
  registerCompany: vi.fn(),
  clearError: vi.fn(),
  isLoading: false,
  isInitializing: false,
  isAuthenticated: false,
  error: null as string | null,
};

vi.mock("../context/AuthContext", () => ({
  useAuth: () => auth,
}));

vi.mock("../components/layout/AriesAuth", () => ({
  default: ({ children }: { children: ReactNode }) => <main>{children}</main>,
}));

function renderAt(page: ReactNode) {
  return render(<MemoryRouter>{page}</MemoryRouter>);
}

beforeEach(() => {
  auth.login = vi.fn().mockResolvedValue(undefined);
  auth.registerCompany = vi.fn();
  auth.clearError = vi.fn();
  auth.isLoading = false;
  auth.error = null;
});

describe("Arabic validation", () => {
  it.each([
    [LoginPage, "login-submit-btn", "كلمة المرور مطلوبة."],
    [RegisterPage, "reg-submit-btn", "يجب أن يتراوح اسم الشركة بين حرفين و150 حرفاً."],
  ] as const)("translates errors on %s", async (Page, id, message) => {
    const user = userEvent.setup();
    localStorage.setItem("docflow.language.v1", "ar");
    try {
      const { container } = renderAt(<LanguageProvider><Page /></LanguageProvider>);
      await user.click(container.querySelector<HTMLButtonElement>(`#${id}`)!);
      expect(document.documentElement.dir).toBe("rtl");
      expect(screen.getByText("أدخل بريداً إلكترونياً صالحاً.")).toBeInTheDocument();
      expect(screen.getByText(message)).toBeInTheDocument();
      expect(auth.login).not.toHaveBeenCalled();
      expect(auth.registerCompany).not.toHaveBeenCalled();
    } finally {
      localStorage.removeItem("docflow.language.v1");
      document.documentElement.lang = "en";
      document.documentElement.dir = "ltr";
    }
  });
});

describe("LoginPage", () => {
  it("renders labelled email and password fields", () => {
    renderAt(<LoginPage />);
    expect(screen.getByLabelText("Email address")).toBeInTheDocument();
    expect(screen.getByLabelText("Password")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /sign in/i })).toBeEnabled();
  });

  it("submits normalised credentials", async () => {
    const user = userEvent.setup();
    renderAt(<LoginPage />);
    await user.type(screen.getByLabelText("Email address"), "  Admin@Example.COM ");
    await user.type(screen.getByLabelText("Password"), "Secret-Passw0rd");
    await user.click(screen.getByRole("button", { name: /sign in/i }));
    expect(auth.login).toHaveBeenCalledWith({
      email: "admin@example.com",
      password: "Secret-Passw0rd",
    });
  });

  it("validates input before calling the backend", async () => {
    const user = userEvent.setup();
    renderAt(<LoginPage />);
    await user.type(screen.getByLabelText("Email address"), "not-an-email");
    await user.click(screen.getByRole("button", { name: /sign in/i }));
    expect(screen.getByText("Enter a valid email address.")).toBeInTheDocument();
    expect(screen.getByText("Password is required.")).toBeInTheDocument();
    expect(auth.login).not.toHaveBeenCalled();
  });

  it("shows the backend authentication error", () => {
    auth.error = "Invalid email or password.";
    renderAt(<LoginPage />);
    expect(screen.getByRole("alert")).toHaveTextContent("Invalid email or password.");
  });

  it("prevents duplicate submissions while signing in", () => {
    auth.isLoading = true;
    renderAt(<LoginPage />);
    expect(screen.getByRole("button", { name: /signing in/i })).toBeDisabled();
  });
});

describe("RegisterPage", () => {
  async function fill(confirm = "Secret-Passw0rd", accept = true) {
    const user = userEvent.setup();
    renderAt(<RegisterPage />);
    await user.type(screen.getByLabelText("Company name"), "Acme Trading");
    await user.type(screen.getByLabelText("Administrator full name"), "Mona Admin");
    await user.type(screen.getByLabelText("Email address"), "mona@example.com");
    await user.type(screen.getByLabelText("Password"), "Secret-Passw0rd");
    await user.type(screen.getByLabelText("Confirm password"), confirm);
    if (accept) await user.click(screen.getByRole("checkbox", { name: /I have read and agree/i }));
    await user.click(screen.getByRole("button", { name: /create company/i }));
  }

  it("requires policy consent even when all registration fields are valid", async () => {
    await fill("Secret-Passw0rd", false);
    expect(screen.getByText("You must accept the terms and privacy policy.")).toBeInTheDocument();
    expect(auth.registerCompany).not.toHaveBeenCalled();
  });

  it("requires every field", async () => {
    const user = userEvent.setup();
    renderAt(<RegisterPage />);
    await user.click(screen.getByRole("button", { name: /create company/i }));
    expect(screen.getByText(/company name must contain/i)).toBeInTheDocument();
    expect(screen.getByText(/full name must contain/i)).toBeInTheDocument();
    expect(screen.getByText("Enter a valid email address.")).toBeInTheDocument();
    expect(screen.getByText(/password must contain/i)).toBeInTheDocument();
    expect(auth.registerCompany).not.toHaveBeenCalled();
  });

  it("checks the password confirmation", async () => {
    await fill("Different-Passw0rd");
    expect(screen.getByText("Passwords do not match.")).toBeInTheDocument();
    expect(auth.registerCompany).not.toHaveBeenCalled();
  });

  it("registers the company and shows the result", async () => {
    auth.registerCompany = vi.fn().mockResolvedValue({
      company: { id: "c1", name: "Acme Trading" },
      admin_user: { id: "u1", email: "mona@example.com", full_name: "Mona Admin", role: "ADMIN" },
    });
    await fill();
    expect(auth.registerCompany).toHaveBeenCalledWith({
      company_name: "Acme Trading",
      admin_full_name: "Mona Admin",
      email: "mona@example.com",
      password: "Secret-Passw0rd",
    });
    expect(await screen.findByText("Your company is ready.")).toBeInTheDocument();
  });

  it("displays a duplicate-email error from the backend", () => {
    auth.error = "An account with this email already exists.";
    renderAt(<RegisterPage />);
    expect(screen.getByRole("alert")).toHaveTextContent("already exists");
  });
});
