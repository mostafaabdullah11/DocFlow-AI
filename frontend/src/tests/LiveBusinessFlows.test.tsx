
import {
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";

import { MemoryRouter } from "react-router-dom";

import {
  afterEach,
  beforeEach,
  describe,
  expect,
  it,
  vi,
} from "vitest";

import type { ReactNode } from "react";

import type {
  CurrentUserResponse,
  UserRole,
} from "../types/auth";

import { apiRequest } from "../services/api";

import LiveBusinessPage from "../pages/LiveBusinessPage";

import ApprovalWorkflowPanel, {
  ApprovalQueuePanel,
} from "../components/workspace/ApprovalWorkflowPanel";


/* ============================================================
   AUTHENTICATION FIXTURES
   ============================================================ */

const auth = vi.hoisted(() => ({
  role: "ADMIN" as UserRole,
}));


const COMMON_PERMISSIONS = [
  "documents:upload",
  "documents:view",
  "documents:edit",
  "documents:review",
  "documents:comment",
  "matches:manage",
  "profile:self",
];


const MANAGER_PERMISSIONS = [
  ...COMMON_PERMISSIONS,

  "flags:resolve",
  "documents:approve",
  "documents:reject",
  "documents:archive",
  "documents:restore",

  "exports:create",
  "reports:view",
  "reports:export",
  "analytics:view",
];


const ADMIN_PERMISSIONS = [
  ...MANAGER_PERMISSIONS,

  "users:manage",
  "company:settings",

  "audit:view",
  "audit:export",
  "audit:verify",
];


const OWNER_PERMISSIONS = [
  ...ADMIN_PERMISSIONS,

  "users:manage_admins",
  "company:transfer_ownership",
  "users:reset_admin_mfa",
];


const ROLE_PERMISSIONS: Record<UserRole, string[]> = {
  OWNER: OWNER_PERMISSIONS,
  ADMIN: ADMIN_PERMISSIONS,
  MANAGER: MANAGER_PERMISSIONS,
  EMPLOYEE: COMMON_PERMISSIONS,
};


function currentUser(): CurrentUserResponse {
  return {
    id: "user-1",
    company_id: "company-1",

    full_name: "Test User",
    email: "user@example.test",

    role: auth.role,
    is_active: true,
    created_at: null,

    permissions: [
      ...ROLE_PERMISSIONS[auth.role],
    ],
  };
}


/* ============================================================
   MODULE MOCKS
   ============================================================ */

vi.mock("../context/AuthContext", () => ({
  useAuth: () => ({
    user: currentUser(),

    isAuthenticated: true,
    isInitializing: false,
    isLoading: false,

    isAdmin:
      auth.role === "OWNER" ||
      auth.role === "ADMIN",

    isEmployee:
      auth.role === "EMPLOYEE",
  }),
}));


vi.mock(
  "../services/api",
  async importOriginal => ({
    ...await importOriginal<
      typeof import("../services/api")
    >(),

    apiRequest: vi.fn(),
  }),
);


vi.mock(
  "../components/layout/AriesWorkspace",
  () => ({
    default: ({
      children,
    }: {
      children: ReactNode;
    }) => <main>{children}</main>,
  }),
);


vi.mock("../pages/LiveAccountPanel", () => ({
  AccountPanel: () => (
    <p>Account settings</p>
  ),

  AuditPanel: () => (
    <p>Audit workspace</p>
  ),
}));


vi.mock("../pages/LiveReportsPanel", () => ({
  default: () => (
    <p>Reporting workspace</p>
  ),
}));


vi.mock("../pages/OrderLedgerPanel", () => ({
  default: () => (
    <p>Purchase order workspace</p>
  ),
}));


vi.mock("../pages/LedgerActionsPanel", () => ({
  default: () => (
    <p>Financial actions workspace</p>
  ),

  BusinessAlertsPanel: () => (
    <p>Business alerts workspace</p>
  ),
}));


const api = vi.mocked(apiRequest);


/* ============================================================
   TEST DATA
   ============================================================ */

const approval = {
  document_id: "document-1",

  status: "REVIEWED",

  revision: "revision-7",

  document_revision: 7,

  required_steps: 2,

  completed_steps: 1,

  next_step_roles: [
    "ADMIN",
    "OWNER",
  ],

  can_approve: true,

  reason: null,

  analysis_status: "SUCCESS",

  risk_level: "HIGH",

  rejection_reason: null,

  counterparty_id: "supplier-1",

  document_type: "INVOICE",

  steps: [],
};


const analytics = {
  source: "postgresql",

  orders: [
    {
      currency: "EGP",
      ordered: "1000.00",
      invoiced: "500.00",
      remaining: "500.00",
    },
  ],

  payables: [],

  exceptions: [],

  orders_without_versions: 0,
};


const notification = {
  id: "note-1",

  title: "Approval required",

  body: "A reviewed document needs approval.",

  code: "N4",

  document_id: "doc/1",

  read: false,

  at: "2026-12-01",
};


/* ============================================================
   TEST SETUP
   ============================================================ */

beforeEach(() => {
  auth.role = "ADMIN";

  api.mockReset();

  vi.spyOn(
    window,
    "confirm",
  ).mockReturnValue(true);

  let read = false;

  api.mockImplementation(
    async (path, options) => {

      if (
        path === "/operations/live/dashboard"
      ) {
        return {
          uploaded: 12,
          approved: 4,
          awaiting_review: 3,
        };
      }

      if (path === "/dashboard/v2") {
        return { my_work: { processing: 17, awaiting_review: 3, approved: 4, rejected: 1 } };
      }

      if (path === "/analytics/overview") {
        return analytics;
      }

      if (
        path === "/notifications" &&
        options?.method !== "POST"
      ) {
        const unreadOnly =
          options?.query?.unread_only === true;

        const items =
          unreadOnly && read
            ? []
            : [{ ...notification, read }];

        return {
          items,
          total: items.length,
          page: 1,
          size: 20,
          unread: read ? 0 : 1,
        };
      }

      if (
        path === "/notifications/note-1/read" ||
        path === "/notifications/read-all"
      ) {
        read = true;

        return { ok: true };
      }

      if (
        path === "/documents/document-1/approval"
      ) {
        return approval;
      }

      if (path === "/approvals/queue") {
        return {
          items: [
            {
              ...approval,
              file_name: "Invoice-100.pdf",
            },
          ],

          has_more_candidates: false,
        };
      }

      if (
        path.startsWith(
          "/documents/document-1/",
        ) &&
        options?.method === "POST"
      ) {
        return { ok: true };
      }

      throw new Error(
        `Unexpected request: ${path}`,
      );
    },
  );
});


afterEach(() => {
  vi.restoreAllMocks();
});


function business(tab = "overview") {
  return render(
    <MemoryRouter
      initialEntries={[
        `/operations/business?tab=${tab}`,
      ]}
    >
      <LiveBusinessPage />
    </MemoryRouter>,
  );
}


function workflow(disabled = false) {
  const onChanged = vi.fn();

  render(
    <MemoryRouter>
      <ApprovalWorkflowPanel
        id="document-1"
        disabled={disabled}
        onChanged={onChanged}
      />
    </MemoryRouter>,
  );

  return onChanged;
}


/* ============================================================
   LIVE BUSINESS WORKSPACE
   ============================================================ */

describe("Live Business Workspace", () => {

  it.each([
    "OWNER",
    "ADMIN",
    "MANAGER",
    "EMPLOYEE",
  ] as const)(
    "enforces visible business features for %s",

    async role => {
      auth.role = role;

      business();

      await screen.findByText(role === "EMPLOYEE" ? "17" : "12");

      const navigation = within(
        screen.getByRole("navigation", {
          name: "Business views",
        }),
      );

      const financial =
        role !== "EMPLOYEE";

      const administrator =
        role === "OWNER" ||
        role === "ADMIN";

      for (const name of [
        "Purchase Orders",
        "Financial Actions",
        "Reports",
        "Business Alerts",
      ]) {
        const item = navigation.queryByRole(
          "button",
          { name },
        );

        if (financial) {
          expect(item).toBeInTheDocument();
        } else {
          expect(item).not.toBeInTheDocument();
        }
      }

      const audit = navigation.queryByRole(
        "button",
        {
          name: "Activity Log",
        },
      );

      if (administrator) {
        expect(audit).toBeInTheDocument();
      } else {
        expect(audit).not.toBeInTheDocument();
      }

      expect(
        navigation.getByRole("button", {
          name: "Notifications",
        }),
      ).toBeInTheDocument();

      expect(
        navigation.getByRole("button", {
          name: "Settings",
        }),
      ).toBeInTheDocument();
    },
  );


  it(
    "denies direct access to financial views for employees",

    () => {
      auth.role = "EMPLOYEE";

      business("orders");

      expect(
        screen.getByRole("alert"),
      ).toHaveTextContent(
        /403.*You do not have permission/,
      );

      expect(
        screen.getByRole("link", {
          name: "Back to overview",
        }),
      ).toHaveAttribute(
        "href",
        "/operations/business",
      );

      expect(
        screen.queryByText(
          "Purchase order workspace",
        ),
      ).not.toBeInTheDocument();

      expect(api).not.toHaveBeenCalled();
    },
  );


  it(
    "loads employee overview without fetching financial analytics",

    async () => {
      auth.role = "EMPLOYEE";

      business();

      await screen.findByText("17");

      expect(api).toHaveBeenCalledWith(
        "/dashboard/v2",

        expect.objectContaining({
          requiresAuth: true,
        }),
      );

      expect(
        api.mock.calls.map(([path]) => path),
      ).not.toContain(
        "/analytics/overview",
      );
      expect(api.mock.calls.map(([path]) => path)).not.toContain("/operations/live/dashboard");

      expect(
        screen.queryByText(
          "Effective purchase orders by currency",
        ),
      ).not.toBeInTheDocument();

      expect(
        screen.getByRole("button", {
          name: "Overview",
        }),
      ).toHaveAttribute(
        "aria-pressed",
        "true",
      );
    },
  );


  it(
    "denies direct audit access for managers",

    () => {
      auth.role = "MANAGER";

      business("audit");

      expect(
        screen.getByRole("alert"),
      ).toHaveTextContent(
        /403.*You do not have permission/,
      );

      expect(
        screen.queryByText(
          "Audit workspace",
        ),
      ).not.toBeInTheDocument();

      expect(api).not.toHaveBeenCalled();
    },
  );


  it(
    "renders actual analytics returned by the API",

    async () => {
      auth.role = "ADMIN";

      business();

      expect(
        await screen.findByText(
          "Effective purchase orders by currency",
        ),
      ).toBeInTheDocument();

      expect(
        screen.getByText("1000.00"),
      ).toBeInTheDocument();

      expect(
        screen.getByText("EGP"),
      ).toBeInTheDocument();

      expect(api).toHaveBeenCalledWith(
        "/analytics/overview",

        expect.objectContaining({
          requiresAuth: true,
        }),
      );
    },
  );


  it(
    "opens the purchase order workspace",

    async () => {
      auth.role = "ADMIN";

      business();

      fireEvent.click(
        screen.getByRole("button", {
          name: "Purchase Orders",
        }),
      );

      expect(
        await screen.findByText(
          "Purchase order workspace",
        ),
      ).toBeInTheDocument();

      expect(
        screen.getByRole("button", {
          name: "Purchase Orders",
        }),
      ).toHaveAttribute(
        "aria-pressed",
        "true",
      );
    },
  );


  it(
    "opens a valid document route from notifications",

    async () => {
      business("notifications");

      expect(
        await screen.findByRole("link", {
          name: "Open document",
        }),
      ).toHaveAttribute(
        "href",
        "/documents/doc%2F1",
      );
    },
  );


  it(
    "marks a notification as read and refreshes the count",

    async () => {
      business("notifications");

      await screen.findByText("Unread: 1");

      fireEvent.click(
        screen.getByRole("button", {
          name: "Mark read",
        }),
      );

      expect(api).toHaveBeenCalledWith(
        "/notifications/note-1/read",

        expect.objectContaining({
          method: "POST",
          requiresAuth: true,
        }),
      );

      expect(
        await screen.findByText("Unread: 0"),
      ).toBeInTheDocument();
    },
  );


  it(
    "requests unread-only notifications",

    async () => {
      business("notifications");

      await screen.findByText("Unread: 1");

      fireEvent.click(
        screen.getByRole("checkbox", {
          name: "Unread only",
        }),
      );

      await waitFor(() => {
        expect(api).toHaveBeenCalledWith(
          "/notifications",

          expect.objectContaining({
            query: {
              page: 1,
              size: 20,
              unread_only: true,
            },
          }),
        );
      });
    },
  );

});


/* ============================================================
   APPROVAL WORKFLOW
   ============================================================ */

describe("Approval workflow", () => {

  it(
    "shows the current approval and risk state",

    async () => {
      workflow();

      expect(
        await screen.findByText(
          "Status: REVIEWED",
        ),
      ).toBeInTheDocument();

      expect(
        screen.getByText("1 / 2"),
      ).toBeInTheDocument();

      expect(
        screen.getByText("HIGH"),
      ).toBeInTheDocument();
    },
  );


  it(
    "does not expose approval controls to employees",

    async () => {
      auth.role = "EMPLOYEE";

      workflow();

      await screen.findByText(
        "Status: REVIEWED",
      );

      expect(
        screen.queryByRole("button", {
          name: "Approve step",
        }),
      ).not.toBeInTheDocument();

      expect(
        screen.queryByRole("button", {
          name: "Reject",
        }),
      ).not.toBeInTheDocument();
    },
  );


  it(
    "disables approval when editing is locked",

    async () => {
      workflow(true);

      expect(
        await screen.findByRole("button", {
          name: "Approve step",
        }),
      ).toBeDisabled();
    },
  );


  it(
    "does not submit when confirmation is cancelled",

    async () => {
      workflow();

      vi.mocked(window.confirm)
        .mockReturnValue(false);

      fireEvent.click(
        await screen.findByRole("button", {
          name: "Approve step",
        }),
      );

      expect(
        api.mock.calls.some(
          ([, options]) =>
            options?.method === "POST",
        ),
      ).toBe(false);
    },
  );


  it(
    "submits approval with the current revision and expected steps",

    async () => {
      const changed = workflow();

      const comment =
        await screen.findByRole("textbox", {
          name: /Approval comment/,
        });

      fireEvent.change(comment, {
        target: {
          value:
            "Verified against original records",
        },
      });

      fireEvent.click(
        screen.getByRole("button", {
          name: "Approve step",
        }),
      );

      expect(api).toHaveBeenCalledWith(
        "/documents/document-1/approval/confirm",

        {
          method: "POST",
          requiresAuth: true,

          body: {
            revision: "revision-7",

            expected_steps: 1,

            comment:
              "Verified against original records",
          },
        },
      );

      await waitFor(() => {
        expect(
          changed,
        ).toHaveBeenCalledTimes(1);
      });
    },
  );


  it(
    "requires a meaningful rejection reason",

    async () => {
      workflow();

      const reject =
        await screen.findByRole("button", {
          name: "Reject",
        });

      expect(reject).toBeDisabled();

      fireEvent.change(
        screen.getByRole("textbox", {
          name: /Approval comment/,
        }),

        {
          target: {
            value:
              "Invalid supplier documentation",
          },
        },
      );

      expect(reject).toBeEnabled();

      fireEvent.click(reject);

      expect(api).toHaveBeenCalledWith(
        "/documents/document-1/reject",

        {
          method: "POST",
          requiresAuth: true,

          body: {
            revision: "revision-7",

            reason:
              "Invalid supplier documentation",
          },
        },
      );
    },
  );


  it(
    "reports server conflicts without reporting successful approval",

    async () => {
      const changed = workflow();

      const button =
        await screen.findByRole("button", {
          name: "Approve step",
        });

      api.mockRejectedValueOnce(
        new Error("Document revision changed"),
      );

      fireEvent.click(button);

      expect(
        await screen.findByRole("alert"),
      ).toHaveTextContent(
        "Document revision changed",
      );

      expect(
        changed,
      ).not.toHaveBeenCalled();
    },
  );


  it(
    "loads the approval queue with correct review links",

    async () => {
      render(
        <MemoryRouter>
          <ApprovalQueuePanel />
        </MemoryRouter>,
      );

      expect(
        await screen.findByText(
          "Invoice-100.pdf",
        ),
      ).toBeInTheDocument();

      expect(
        screen.getByRole("link", {
          name: "Review document",
        }),
      ).toHaveAttribute(
        "href",
        "/documents/document-1/review",
      );

      expect(
        screen.getByRole("button", {
          name: "Next",
        }),
      ).toBeDisabled();
    },
  );

});
