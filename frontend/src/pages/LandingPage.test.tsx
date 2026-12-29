import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { AuthContext } from "../context/AuthContext";
import type { AuthContextValue } from "../context/AuthContext";
import { LanguageProvider } from "../context/LanguageContext";
import { ThemeProvider } from "../context/ThemeContext";
import LandingPage from "./LandingPage";
import LegalPage from "./LegalPage";

afterEach(() => {
  cleanup();
  localStorage.removeItem("docflow.theme.v22");
  localStorage.removeItem("docflow.language.v1");
  delete document.documentElement.dataset.theme;
  document.documentElement.dir = "ltr";
  document.documentElement.lang = "en";
});

const guestAuth: AuthContextValue = {
  user: null,
  isAuthenticated: false,
  isAdmin: false,
  isEmployee: false,
  isLoading: false,
  isInitializing: false,
  error: null,
  login: vi.fn(),
  registerCompany: vi.fn(),
  logout: vi.fn(),
  refreshCurrentUser: vi.fn(),
  clearError: vi.fn(),
};

function renderLanding() {
  return render(
    <MemoryRouter initialEntries={["/"]}>
      <AuthContext.Provider value={guestAuth}>
        <LanguageProvider>
          <ThemeProvider>
            <LandingPage />
          </ThemeProvider>
        </LanguageProvider>
      </AuthContext.Provider>
    </MemoryRouter>,
  );
}

describe("Public LandingPage", () => {
  it("renders editorial hero imagery, customer-focused copy, capabilities, workflow steps, and security items without mock dashboards or 01/02 badges", () => {
    const { container } = renderLanding();

    expect(
      screen.getByRole("heading", {
        name: /Financial documents,.*handled with clarity\./i,
      }),
    ).toBeInTheDocument();

    expect(
      screen.getByRole("img", {
        name: "Finance professional reviewing documents at a sunlit desk",
      }),
    ).toBeInTheDocument();

    expect(
      screen.getByRole("img", {
        name: "Structured paper documents and folders on a stone desk",
      }),
    ).toBeInTheDocument();

    const registerLinks = screen
      .getAllByRole("link", { name: /Create Company/i })
      .map((el) => el.getAttribute("href"));
    expect(registerLinks.every((href) => href === "/register")).toBe(true);

    const signInLinks = screen
      .getAllByRole("link", { name: /^Sign In$/i })
      .map((el) => el.getAttribute("href"));
    expect(signInLinks.every((href) => href === "/login")).toBe(true);

    for (const capability of [
      "Invoice & Purchase Order Capture",
      "Arithmetic & Duplicate Checks",
      "Purchase Order Matching",
      "Side-by-Side Document Review",
      "Role-Based Team Approvals",
      "Accounting Exports & Analytics",
    ]) {
      expect(
        screen.getByRole("heading", { name: capability }),
      ).toBeInTheDocument();
    }

    for (const step of [
      "Upload invoices or purchase orders",
      "Verify extracted details",
      "Approve with clear accountability",
      "Export clean, approved records",
    ]) {
      expect(screen.getByRole("heading", { name: step })).toBeInTheDocument();
    }

    for (const security of [
      "Two-Factor Authentication",
      "Role-Based Access Control",
      "Isolated Company Workspaces",
      "Active Session Control",
    ]) {
      expect(
        screen.getByRole("heading", { name: security }),
      ).toBeInTheDocument();
    }

    const themeToggle = screen.getByRole("button", {
      name: "Switch to dark mode",
    });
    expect(themeToggle.textContent).toBe("");

    expect(
      screen.getByRole("link", { name: "Privacy Policy" }),
    ).toHaveAttribute("href", "/privacy");
    expect(
      screen.getByRole("link", { name: "Terms of Service" }),
    ).toHaveAttribute("href", "/terms");

    expect(container.querySelector("details")).toBeNull();
    expect(container.querySelector("summary")).toBeNull();
    expect(
      screen.queryByText("Financial Document Intelligence Platform"),
    ).not.toBeInTheDocument();
    expect(
      screen.queryByText("Document Intelligence Pipeline"),
    ).not.toBeInTheDocument();
    expect(screen.queryByText("Sample data")).not.toBeInTheDocument();
    expect(screen.queryByText("01")).not.toBeInTheDocument();
  });

  it("switches workspace role tabs and toggles hairline FAQ accordions", () => {
    renderLanding();

    fireEvent.click(
      screen.getByRole("tab", { name: "Finance Managers" }),
    );
    expect(
      screen.getByText(
        "Focused approval queues, purchase-order oversight, and spend reports.",
      ),
    ).toBeInTheDocument();

    fireEvent.click(
      screen.getByRole("tab", { name: "Operations & Reviewers" }),
    );
    expect(
      screen.getByText(
        "A calm daily workspace for uploading and verifying documents.",
      ),
    ).toBeInTheDocument();

    const secondFaqButton = screen.getByRole("button", {
      name: /Can our team review and edit extracted fields before approval\?/i,
    });
    expect(secondFaqButton).toHaveAttribute("aria-expanded", "false");

    fireEvent.click(secondFaqButton);
    expect(secondFaqButton).toHaveAttribute("aria-expanded", "true");
  });

  it("moves focus through the role tabs in each reading direction", () => {
    renderLanding();
    const owners = screen.getByRole("tab", { name: "Company Owners & Admins" });
    const managers = screen.getByRole("tab", { name: "Finance Managers" });
    owners.focus();
    fireEvent.keyDown(owners, { key: "ArrowRight" });
    expect(managers).toHaveFocus();
    expect(owners).toHaveAttribute("tabindex", "-1");
    expect(screen.getByRole("tabpanel", { name: "Finance Managers" })).toBeInTheDocument();

    fireEvent.keyDown(managers, { key: "End" });
    const reviewers = screen.getByRole("tab", { name: "Operations & Reviewers" });
    expect(reviewers).toHaveFocus();
    fireEvent.keyDown(reviewers, { key: "Home" });
    expect(owners).toHaveFocus();
    fireEvent.keyDown(owners, { key: "ArrowLeft" });
    expect(reviewers).toHaveFocus();

    fireEvent.click(screen.getByRole("button", { name: "التبديل إلى العربية" }));
    fireEvent.click(managers);
    fireEvent.keyDown(managers, { key: "ArrowRight" });
    expect(owners).toHaveFocus();
    expect(screen.getByRole("tabpanel", { name: "المالكون والمسؤولون" })).toBeInTheDocument();
  });

  it("supports Arabic RTL language switching, icon-only theme toggling, and mobile menu controls", () => {
    renderLanding();

    const menuButton = screen.getByRole("button", { name: "Open menu" });
    fireEvent.click(menuButton);
    expect(
      screen.getByRole("navigation", { name: "Mobile navigation" }),
    ).toBeInTheDocument();

    fireEvent.keyDown(document, { key: "Escape" });
    expect(
      screen.queryByRole("navigation", { name: "Mobile navigation" }),
    ).not.toBeInTheDocument();

    fireEvent.click(
      screen.getByRole("button", { name: "Switch to dark mode" }),
    );
    expect(document.documentElement.dataset.theme).toBe("dark");
    expect(
      screen.getByRole("button", { name: "Switch to light mode" }).textContent,
    ).toBe("");

    fireEvent.click(
      screen.getByRole("button", { name: "التبديل إلى العربية" }),
    );
    expect(document.documentElement.dir).toBe("rtl");
    expect(
      screen.getByRole("heading", {
        name: /مستنداتك المالية،.*بوضوح وتنظيم متكامل\./i,
      }),
    ).toBeInTheDocument();
  });

  it("renders Privacy Policy and Terms of Service pages in English and Arabic", () => {
    const { unmount } = render(
      <MemoryRouter>
        <AuthContext.Provider value={guestAuth}>
          <LanguageProvider>
            <LegalPage kind="privacy" />
          </LanguageProvider>
        </AuthContext.Provider>
      </MemoryRouter>,
    );

    expect(
      screen.getByRole("heading", { name: "Privacy Policy" }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: "Back to home" }),
    ).toHaveAttribute("href", "/");

    unmount();
    localStorage.setItem("docflow.language.v1", "ar");
    render(
      <MemoryRouter>
        <AuthContext.Provider value={guestAuth}>
          <LanguageProvider>
            <LegalPage kind="terms" />
          </LanguageProvider>
        </AuthContext.Provider>
      </MemoryRouter>,
    );

    expect(
      screen.getByRole("heading", { name: "شروط الخدمة" }),
    ).toBeInTheDocument();
  });
});
