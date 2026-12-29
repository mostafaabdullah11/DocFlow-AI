import {
  afterEach,
  describe,
  expect,
  it,
  vi,
} from "vitest";
import {
  render,
  screen,
  cleanup,
  fireEvent,
} from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import {
  ThemeProvider,
  V22ThemeQuickToggle,
  commitTheme,
  isTheme,
  readTheme,
  resolveTheme,
} from "../context/ThemeContext";
import {
  LanguageProvider,
  translateUiText,
  useLanguage,
  useUiText,
} from "../context/LanguageContext";
import { OriginalShowcase } from "../components/common/OriginalDesign";
import DocumentTable from "../components/workspace/DocumentTable";
import {
  ConfidenceBadge,
  ConfidenceMiniRing,
  LifecycleBadge,
  OutcomeBadge,
  TonedIcon,
  V22FullScreenState,
  V22HorizontalBars,
  V22Icon,
  V22LifecycleDonut,
  V22LoadingScreen,
  V22Modal,
  V22Sparkline,
  V22VerticalBars,
} from "../components/ui";
import {
  USER_ROLES,
  hasPermission,
  type User,
} from "../types/auth";
import { AuthContext } from "../context/AuthContext";
import type { AuthContextValue } from "../context/AuthContext";
import type { LocalDocument } from "../services/workspaceService";

afterEach(() => {
  cleanup();
  localStorage.removeItem("docflow.theme.v22");
  localStorage.removeItem("docflow.language.v1");
  delete document.documentElement.dataset.theme;
  document.documentElement.dir = "ltr";
  document.documentElement.lang = "en";
});

function LanguageProbe() {
  const { language, setLanguage } = useLanguage();
  const uiText = useUiText();
  return (
    <div>
      <span data-testid="lang">{language}</span>
      <span>{uiText("Upload Financial Document")}</span>
      <span>{uiText("Load test documents")}</span>
      <button type="button" onClick={() => setLanguage("ar")}>
        Switch AR
      </button>
    </div>
  );
}

const sampleInvoice: LocalDocument = {
  document_id: "doc-inv-1",
  company_id: "comp-1",
  uploaded_by: "user-1",
  file_name: "invoice-v22.pdf",
  content_type: "application/pdf",
  file_size: 4096,
  document_type: "INVOICE",
  status: "PENDING_REVIEW",
  created_at: "2026-12-24T10:00:00Z",
  updated_at: "2026-12-24T10:00:00Z",
  page_count: 2,
  is_fixture: true,
  extraction: {
    document_type: "INVOICE",
    method: "HYBRID",
    outcome: "SUCCESS",
    invoice: {
      invoice_number: "INV-2026-022",
      supplier_name: "Nile Horizon Supplies",
      invoice_date: "2026-12-24",
      currency: "EGP",
      total_amount: "42500.00",
      tax_amount: "5950.00",
      discount_amount: "0.00",
      subtotal: "36550.00",
      line_items: [],
    },
    purchase_order: null,
    confidences: [{ field: "total_amount", score: 0.94 }],
    warnings: [],
  },
};

describe("V22 design and permission contracts", () => {
  it("renders the editorial authentication showcase without mock statistics or numbered template cards", () => {
    render(
      <MemoryRouter>
        <OriginalShowcase />
      </MemoryRouter>,
    );

    expect(
      screen.getByText("Financial documents, organized with confidence."),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("img", {
        name: "Organized financial documents on a modern desk",
      }),
    ).toBeInTheDocument();
    expect(screen.queryByText("Sample data")).not.toBeInTheDocument();
    expect(screen.queryByText("98.4%")).not.toBeInTheDocument();
    expect(screen.queryByText("01")).not.toBeInTheDocument();
  });

  it("resolves system and explicit themes", () => {
    expect(resolveTheme("LIGHT", true)).toBe("light");
    expect(resolveTheme("DARK", false)).toBe("dark");
    expect(resolveTheme("SYSTEM", true)).toBe("dark");
    expect(isTheme("invalid")).toBe(false);
  });

  it("persists only the non-secret preference", () => {
    commitTheme("DARK");

    expect(readTheme()).toBe("DARK");
    expect(document.documentElement.dataset.theme).toBe("dark");
  });

  it("fails closed without a server permission", () => {
    const user: User = {
      id: "u",
      company_id: "c",
      full_name: "User",
      email: "u@example.com",
      role: "OWNER",
      is_active: true,
      created_at: null,
    };

    expect(hasPermission(user, "audit:view")).toBe(false);
    expect(
      hasPermission(
        {
          ...user,
          permissions: ["audit:view"],
        },
        "audit:view",
      ),
    ).toBe(true);
    expect(
      hasPermission(
        {
          ...user,
          is_active: false,
          permissions: ["audit:view"],
        },
        "audit:view",
      ),
    ).toBe(false);
  });

  it("preserves the exact 4 company roles and excludes Super Admin roles", () => {
    const roles = Object.values(USER_ROLES);
    expect(roles).toEqual(["OWNER", "ADMIN", "MANAGER", "EMPLOYEE"]);
    expect(roles).not.toContain("SUPER_ADMIN");
    expect(roles).not.toContain("PLATFORM_OWNER");
  });

  it("toggles V22 light and dark mode cleanly through ThemeProvider", async () => {
    commitTheme("LIGHT");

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

    render(
      <AuthContext.Provider value={guestAuth}>
        <LanguageProvider>
          <ThemeProvider>
            <V22ThemeQuickToggle />
          </ThemeProvider>
        </LanguageProvider>
      </AuthContext.Provider>,
    );

    expect(document.documentElement.dataset.theme).toBe("light");

    const darkBtn = screen.getByRole("button", { name: /dark mode/i });
    expect(darkBtn.textContent).toBe("");
    fireEvent.click(darkBtn);
    expect(document.documentElement.dataset.theme).toBe("dark");
    expect(readTheme()).toBe("DARK");

    const lightBtn = await screen.findByRole("button", { name: /light mode/i });
    expect(lightBtn.textContent).toBe("");
    await vi.waitFor(() => expect(lightBtn).toBeEnabled());
    fireEvent.click(lightBtn);
    expect(document.documentElement.dataset.theme).toBe("light");
    expect(readTheme()).toBe("LIGHT");
  });

  it("switches document direction to RTL and translates V22 UI copy in Arabic", () => {
    expect(translateUiText("Recent Upload Activity", "ar")).toBe(
      "نشاط الرفع الأخير",
    );
    expect(translateUiText("Financial Operations", "ar")).toBe(
      "العمليات المالية",
    );

    render(
      <LanguageProvider>
        <LanguageProbe />
      </LanguageProvider>,
    );

    expect(document.documentElement.dir).toBe("ltr");
    fireEvent.click(screen.getByRole("button", { name: "Switch AR" }));

    expect(document.documentElement.dir).toBe("rtl");
    expect(document.documentElement.lang).toBe("ar");
    expect(screen.getByText("رفع مستند مالي")).toBeInTheDocument();
    expect(screen.getByText("تحميل مستندات تجريبية")).toBeInTheDocument();
  });

  it("renders V22 lifecycle, outcome, confidence, and icon primitives across states", () => {
    render(
      <LanguageProvider>
        <div>
          <LifecycleBadge status="APPROVED" />
          <LifecycleBadge status="PENDING_REVIEW" />
          <LifecycleBadge status="DUPLICATE" />
          <OutcomeBadge outcome="SUCCESS" />
          <OutcomeBadge outcome="PARTIAL" />
          <OutcomeBadge outcome="FAILED" />
          <OutcomeBadge outcome={null} />
          <ConfidenceBadge score={null} humanVerified />
          <ConfidenceBadge score={0.92} />
          <ConfidenceBadge score={0.64} />
          <ConfidenceBadge score={0.28} />
          <ConfidenceBadge score={null} />
          <ConfidenceMiniRing value={91} />
          <ConfidenceMiniRing value={null} />
          <TonedIcon name="dashboard" tone="blue" />
          <V22Icon name="po-matching" size={18} />
        </div>
      </LanguageProvider>,
    );

    expect(screen.getByText("Approved")).toBeInTheDocument();
    expect(screen.getByText("Pending review")).toBeInTheDocument();
    expect(screen.getByText("Duplicate")).toBeInTheDocument();
    expect(screen.getByText("Success")).toBeInTheDocument();
    expect(screen.getByText("Partial")).toBeInTheDocument();
    expect(screen.getByText("Failed")).toBeInTheDocument();
    expect(screen.getByText("Not extracted")).toBeInTheDocument();
    expect(screen.getByText(/Human Verified/)).toBeInTheDocument();
    expect(screen.getByText("92% High")).toBeInTheDocument();
    expect(screen.getByText("64% Med")).toBeInTheDocument();
    expect(screen.getByText("28% Low")).toBeInTheDocument();
    expect(screen.getByText("Not scored")).toBeInTheDocument();
    expect(screen.getByText("91%")).toBeInTheDocument();
  });

  it("renders V22 chart primitives in both empty and populated states", () => {
    render(
      <div>
        <V22Sparkline points={[]} id="empty" />
        <V22Sparkline
          points={[72, 85, 96]}
          id="trend"
          ariaLabel="Extraction trend"
        />
        <V22VerticalBars values={[]} emptyLabel="No chart bars" />
        <V22VerticalBars values={[80, 95, 100]} />
        <V22LifecycleDonut
          total={5}
          segments={[
            {
              label: "Approved",
              count: 3,
              color: "#10B981",
              dotClass: "bg-emerald-500",
              valueText: "EGP 12,000",
            },
            {
              label: "Pending Review",
              count: 2,
              color: "#F59E0B",
              dotClass: "bg-amber-500",
            },
          ]}
        />
        <V22HorizontalBars rows={[]} emptyLabel="No horizontal rows" />
        <V22HorizontalBars
          rows={[
            { label: "Nile Supplier", value: 42500 },
            { label: "Cairo Paper", value: 18200 },
          ]}
        />
      </div>,
    );

    expect(
      screen.getByRole("img", { name: "Extraction trend" }),
    ).toBeInTheDocument();
    expect(screen.getByText("No chart bars")).toBeInTheDocument();
    expect(screen.getByText("Docs 3")).toBeInTheDocument();
    expect(screen.getByText("No horizontal rows")).toBeInTheDocument();
    expect(screen.getByText("Nile Supplier")).toBeInTheDocument();
    expect(screen.getByText("42,500")).toBeInTheDocument();
  });

  it("shows chart hover and focus details while preserving zero and single data points", () => {
    const { container } = render(
      <>
        <V22Sparkline points={[80]} id="single" ariaLabel="Single observation" />
        <V22VerticalBars values={[0, 90]} formatTooltip={(value) => `Confidence ${value}%`} />
        <V22VerticalBars values={[70]} />
        <V22HorizontalBars rows={[{ label: "Zero spend", value: 0 }]} />
        <V22LifecycleDonut total={2} segments={[
          { label: "Approved", count: 2, color: "#10B981", dotClass: "bg-emerald-500" },
          { label: "Pending", count: 0, color: "#1D63ED", dotClass: "bg-blue-500" },
        ]} />
      </>,
    );

    const trend = screen.getByRole("img", { name: "Single observation" });
    expect(trend.querySelector("path[stroke]")).toHaveAttribute("d", "M0.0,40.0 L128.0,40.0");
    const zero = screen.getByLabelText("Confidence 0%");
    expect(zero.firstElementChild).toHaveStyle({ height: "0%" });
    expect(container.querySelector('[title="Zero spend: 0"] > span')).toHaveStyle({ width: "0%" });
    fireEvent.focus(zero);
    expect(screen.getByText("Confidence 0%")).toBeInTheDocument();
    fireEvent.blur(zero);
    expect(screen.queryByText("Confidence 0%")).toBeNull();
    const bar = screen.getByLabelText("Sample 1: 70.0%");
    fireEvent.mouseEnter(bar);
    expect(screen.getByText("Sample 1: 70.0%")).toBeInTheDocument();
    fireEvent.mouseLeave(bar);
    expect(screen.queryByText("Sample 1: 70.0%")).toBeNull();
    const segment = screen.getByText("Approved: 2").parentElement!;
    fireEvent.mouseEnter(segment);
    expect(screen.getByText("100%")).toBeInTheDocument();
    fireEvent.mouseLeave(segment.closest("svg")!.parentElement!);
    expect(screen.queryByText("100%")).toBeNull();
  });

  it("handles V22 modal Escape/close interactions and full-screen states", () => {
    const onClose = vi.fn();

    const { rerender } = render(
      <V22Modal
        open
        title="Confirm V22 Action"
        subtitle="Audit verification"
        onClose={onClose}
      >
        <p>Modal payload</p>
      </V22Modal>,
    );

    expect(
      screen.getByRole("dialog", { name: "Confirm V22 Action" }),
    ).toBeInTheDocument();
    fireEvent.keyDown(document, { key: "Escape" });
    expect(onClose).toHaveBeenCalledTimes(1);

    rerender(
      <div>
        <V22FullScreenState
          tone="red"
          eyebrow="Error 403"
          title="Restricted Workspace"
          message="Insufficient permissions."
          isAlert
        />
        <V22LoadingScreen label="Synchronizing ledger..." />
      </div>,
    );

    expect(screen.getByRole("alert")).toHaveTextContent(
      "Restricted Workspace",
    );
    expect(screen.getByRole("status")).toHaveTextContent(
      "Synchronizing ledger...",
    );
  });

  it("applies compact vs full V22 table geometry in DocumentTable", () => {
    const { container, rerender } = render(
      <MemoryRouter>
        <LanguageProvider>
          <DocumentTable documents={[sampleInvoice]} compact />
        </LanguageProvider>
      </MemoryRouter>,
    );

    const compactTable = container.querySelector("table");
    expect(compactTable).toHaveClass("df-doc-table--compact");
    expect(screen.getByText("INV-2026-022")).toBeInTheDocument();
    expect(screen.queryByText("Supplier & Date")).not.toBeInTheDocument();

    rerender(
      <MemoryRouter>
        <LanguageProvider>
          <DocumentTable documents={[sampleInvoice]} />
        </LanguageProvider>
      </MemoryRouter>,
    );

    const fullTable = container.querySelector("table");
    expect(fullTable).not.toHaveClass("df-doc-table--compact");
    expect(screen.getByText("Supplier & Date")).toBeInTheDocument();
    expect(screen.getByText("Nile Horizon Supplies")).toBeInTheDocument();
    expect(screen.getByText("42500.00 EGP")).toBeInTheDocument();
  });
});
