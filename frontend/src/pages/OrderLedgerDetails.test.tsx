import {
  fireEvent,
  render,
  screen,
  within,
} from "@testing-library/react";

import { MemoryRouter } from "react-router-dom";

import {
  beforeEach,
  describe,
  expect,
  it,
  vi,
} from "vitest";

import { apiRequest } from "../services/api";

import OrderLedgerPanel from "./OrderLedgerPanel";


vi.mock("../context/AuthContext", () => ({
  useAuth: () => ({
    user: {
      id: "user-1",
      company_id: "company-1",
      full_name: "Test Administrator",
      email: "admin@example.test",
      role: "ADMIN",
      is_active: true,
      created_at: null,

      permissions: [
        "documents:upload",
        "documents:view",
        "documents:edit",
        "documents:review",
        "documents:comment",
        "documents:approve",
        "documents:reject",
        "documents:archive",
        "documents:restore",
        "matches:manage",
        "flags:resolve",
        "exports:create",
        "reports:view",
        "reports:export",
        "analytics:view",
        "users:manage",
        "company:settings",
        "audit:view",
        "audit:export",
        "audit:verify",
        "profile:self",
      ],
    },

    isAuthenticated: true,
    isInitializing: false,
    isLoading: false,
    isAdmin: true,
    isEmployee: false,
    error: null,

    logout: vi.fn(),
    refreshCurrentUser: vi.fn(),
    clearError: vi.fn(),
  }),
}));


vi.mock(
  "../services/api",
  async original => ({
    ...await original<
      typeof import("../services/api")
    >(),

    apiRequest: vi.fn(),
  }),
);


const api = vi.mocked(apiRequest);


const order = {
  purchase_order_id: "order/1",
  document_id: "original-po",
  po_number: "PO-100",
  supplier_name: "Example Supplier",
  project_name: "Project A",
  project_code: "P-100",
  tax_id: "123456789",
  currency: "EGP",
  approval_status: "APPROVED",
  version_no: 1,
  version_status: "EFFECTIVE",
  po_version_id: "version-1",
  ordered_gross: "1000.00",
  invoiced_gross: "400.00",
  remaining_gross: "600.00",
  invoicing_progress: "0.40",
};


const detailFixture = {
  order,

  lines: [
    {
      po_version_line_id: "line-1",
      line_no: 1,
      item_code: "ITEM-1",
      description: "Industrial equipment",
      uom: "EA",
      unit_price: "100.00",
      ordered_quantity: "10",
      invoiced_quantity: "4",
      remaining_quantity: "6",
      fulfilled_quantity: "2",
      ordered_gross: "1000.00",
      invoiced_gross: "400.00",
      remaining_gross: "600.00",
      discount_amount: "0.00",
      tax_amount: "0.00",
      deadline: "2026-12-30",
    },
  ],

  invoices: [
    {
      id: "invoice-1",
      invoice_number: "INV-100",
      supplier_name: "Example Supplier",
      approval_status: "APPROVED",
      currency: "EGP",
      invoice_gross: "400.00",
      allocated_gross: "400.00",
      credited_gross: "0.00",
      paid_gross: "150.00",
      outstanding_gross: "250.00",
      document_id: "invoice/doc-1",
    },
  ],

  events: [
    {
      id: "event-1",
      posted_at: "2026-12-01",
      event_kind: "INVOICE",
      version_no: 1,
      signed_quantity: "4",
      signed_net: "400.00",
      signed_discount: "0.00",
      signed_tax: "0.00",
      signed_gross: "400.00",
      currency: "EGP",
      reviewer_note: "Verified financial evidence",
      source_document_id: "invoice/doc-1",
      audit_log_id: "audit-1",
    },
  ],

  events_truncated: false,

  versions: [
    {
      id: "version-1",
      version_no: 1,
      status: "EFFECTIVE",
      is_effective: true,
      source_document_id: "original-po",
      parent_version_id: null,
      currency: "EGP",
      change_reason: "Original approved order",
      created_at: "2026-12-01",
      effective_at: "2026-12-01",
    },

    {
      id: "version-2",
      version_no: 2,
      status: "DRAFT",
      is_effective: false,
      source_document_id: "amendment-po",
      parent_version_id: "version-1",
      currency: "EGP",
      change_reason: "Proposed order amendment",
      created_at: "2026-12-02",
      effective_at: null,
    },
  ],

  sources: [
    {
      id: "source-1",
      source_kind: "MANUAL",
      source_version: "1",
      linked_at: "2026-12-01",
      document_id: "source/doc-1",
    },
  ],

  exceptions: [
    {
      id: "exception-1",
      code: "MISSING_DOCUMENT",
      severity: "HIGH",
      status: "OPEN",
      created_at: "2026-12-01",
    },
  ],

  lifecycles: {
    execution: "PARTIALLY_COMPLETED",
    invoicing: "PARTIALLY_INVOICED",
    payment: "PARTIALLY_PAID",
    documents: "REVIEW_REQUIRED",
  },

  payment_scope:
    "Payments are tracked independently.",

  document_status_reason:
    "Supporting documents require review.",

  source: "POSTGRESQL",
};


const impactFixture = {
  change_type: "AMENDMENT",
  currency: "EGP",
  before_ordered_gross: "1000.00",
  proposed_ordered_gross: "800.00",
  existing_posted_gross: "400.00",
  existing_ledger_events: 1,

  projected_remaining_if_all_postings_remain:
    "400.00",

  confirmation_available: false,
  requires_reconciliation_review: true,

  line_changes: [
    {
      line_no: 1,
      previous_quantity: "10",
      proposed_quantity: "8",
    },
  ],

  affected_invoices: [
    {
      invoice_number: "INV-100",
      currency: "EGP",
      invoice_gross: "400.00",
      outstanding_gross: "250.00",
      document_id: "invoice/doc-1",
    },
  ],

  warning:
    "Preview only. Existing ledger events are preserved.",
};


let detail: typeof detailFixture;


beforeEach(() => {
  detail = structuredClone(detailFixture);

  api.mockReset();

  api.mockImplementation(
    async (path, options) => {

      if (path === "/orders/ledger") {
        return {
          items: [detail.order],
          total: 1,
          page: 1,
          size: 20,
        };
      }

      if (path === "/orders/ledger/order%2F1") {
        return detail;
      }

      if (path === "/ledger/invoice-lines") {
        return {
          items: [],
          truncated: false,
        };
      }

      if (
        path ===
        "/purchase-orders/order%2F1/impact-preview"
      ) {
        if (options?.query?.cancellation) {
          return {
            ...impactFixture,
            change_type: "CANCELLATION",
            proposed_ordered_gross: "0.00",

            projected_remaining_if_all_postings_remain:
              "-400.00",
          };
        }

        return impactFixture;
      }

      throw new Error(
        `Unexpected request: ${path}`,
      );
    },
  );
});


function setup() {
  return render(
    <MemoryRouter
      initialEntries={[
        "/operations/business?tab=orders&order=order%2F1",
      ]}
    >
      <OrderLedgerPanel />
    </MemoryRouter>,
  );
}


async function loaded() {
  await screen.findByRole("heading", {
    name: "PO-100",
  });
}


function tab(name: string) {
  const navigation = within(
    screen.getByRole("navigation", {
      name: "Order detail sections",
    }),
  );

  fireEvent.click(
    navigation.getByRole("button", {
      name,
    }),
  );
}


function postingRequests() {
  return api.mock.calls.filter(
    ([, options]) =>
      [
        "POST",
        "PUT",
        "PATCH",
        "DELETE",
      ].includes(options?.method ?? ""),
  );
}


describe("Purchase order lifecycle and stored balances", () => {

  it("loads authenticated purchase order details", async () => {
    setup();

    await loaded();

    expect(api).toHaveBeenCalledWith(
      "/orders/ledger/order%2F1",

      expect.objectContaining({
        requiresAuth: true,
        cache: "no-store",
        signal: expect.any(AbortSignal),
      }),
    );

    expect(
      screen.getByText("1,000.00 EGP"),
    ).toBeInTheDocument();

    expect(
      screen.getByText("400.00 EGP"),
    ).toBeInTheDocument();

    expect(
      screen.getByText("600.00 EGP"),
    ).toBeInTheDocument();

    expect(
      screen.getByRole("link", {
        name: "Open original purchase order",
      }),
    ).toHaveAttribute(
      "href",
      "/documents/original-po",
    );
  });


  it("keeps execution, invoicing, payment and document lifecycles separate", async () => {
    setup();

    await loaded();

    for (const status of [
      "PARTIALLY COMPLETED",
      "PARTIALLY INVOICED",
      "PARTIALLY PAID",
      "REVIEW REQUIRED",
    ]) {
      expect(
        screen.getByText(status),
      ).toBeInTheDocument();
    }

    expect(
      screen.getByText(
        "Invoice issuance does not establish payment or delivery.",
      ),
    ).toBeInTheDocument();

    expect(
      screen.getByRole("meter", {
        name: "Invoicing progress",
      }),
    ).toHaveAttribute(
      "aria-valuenow",
      "40",
    );
  });


  it("shows over-invoicing without hiding the negative balance", async () => {
    detail.order.remaining_gross = "-200.00";

    detail.order.invoicing_progress = "1.20";

    detail.order.invoiced_gross = "1200.00";

    setup();

    await loaded();

    expect(
      screen.getByText("-200.00 EGP"),
    ).toBeInTheDocument();

    const meter = screen.getByRole(
      "meter",
      {
        name: "Invoicing progress",
      },
    );

    expect(meter).toHaveAttribute(
      "aria-valuenow",
      "100",
    );

    expect(meter).toHaveAttribute(
      "aria-valuetext",
      "120.0 percent",
    );

    expect(
      screen.getByText("120.0%"),
    ).toBeInTheDocument();
  });


  it("renders line-level quantities and financial values", async () => {
    setup();

    await loaded();

    expect(
      screen.getByRole("heading", {
        name: "Effective version line balances",
      }),
    ).toBeInTheDocument();

    const table = within(
      screen.getByRole("table"),
    );

    expect(
      table.getByText(
        "Industrial equipment",
      ),
    ).toBeInTheDocument();

    expect(
      table.getByRole("columnheader", {
        name: "Remaining qty",
      }),
    ).toBeInTheDocument();

    expect(
      table.getByRole("columnheader", {
        name: "Fulfilled qty",
      }),
    ).toBeInTheDocument();
  });


  it("shows linked invoice obligations and source evidence", async () => {
    setup();

    await loaded();

    tab("Linked invoices");

    const table = within(
      screen.getByRole("table"),
    );

    expect(
      table.getByText("INV-100"),
    ).toBeInTheDocument();

    expect(
      table.getByText("150.00"),
    ).toBeInTheDocument();

    expect(
      table.getByText("250.00"),
    ).toBeInTheDocument();

    expect(
      table.getByRole("link", {
        name: "View source",
      }),
    ).toHaveAttribute(
      "href",
      "/documents/invoice%2Fdoc-1",
    );
  });


  it("shows immutable reconciliation events and audit evidence", async () => {
    detail.events_truncated = true;

    setup();

    await loaded();

    tab("Ledger");

    expect(
      screen.getByRole("heading", {
        name: "Immutable reconciliation ledger",
      }),
    ).toBeInTheDocument();

    expect(
      screen.getByText(
        "Verified financial evidence",
      ),
    ).toBeInTheDocument();

    expect(
      screen.getByText("audit-1"),
    ).toBeInTheDocument();

    expect(
      screen.getByText(
        /Showing the latest 200 ledger events/,
      ),
    ).toBeInTheDocument();

    expect(postingRequests()).toHaveLength(0);
  });


  it("shows provenance and unresolved exceptions", async () => {
    setup();

    await loaded();

    tab("Sources & exceptions");

    expect(
      screen.getByRole("heading", {
        name: "Canonical document provenance",
      }),
    ).toBeInTheDocument();

    expect(
      screen.getByText("MISSING_DOCUMENT"),
    ).toBeInTheDocument();

    expect(
      screen.getByRole("link", {
        name: "View source",
      }),
    ).toHaveAttribute(
      "href",
      "/documents/source%2Fdoc-1",
    );
  });


  it("reports an empty ledger without inventing events", async () => {
    detail.events = [];

    setup();

    await loaded();

    tab("Ledger");

    expect(
      screen.getByText(
        "No stored records.",
      ),
    ).toBeInTheDocument();

    expect(
      screen.queryByText("audit-1"),
    ).not.toBeInTheDocument();
  });

});


describe("Purchase order version impact", () => {

  it("loads version history and requires selecting a draft", async () => {
    setup();

    await loaded();

    tab("Versions");

    expect(
      screen.getByText(
        "Original approved order",
      ),
    ).toBeInTheDocument();

    expect(
      screen.getByText(
        "Proposed order amendment",
      ),
    ).toBeInTheDocument();

    const preview = screen.getByRole(
      "button",
      {
        name: "Preview amendment",
      },
    );

    expect(preview).toBeDisabled();

    fireEvent.change(
      screen.getByLabelText(
        "Proposed version",
      ),
      {
        target: {
          value: "version-2",
        },
      },
    );

    expect(preview).toBeEnabled();
  });


  it("previews an amendment without posting a financial event", async () => {
    setup();

    await loaded();

    tab("Versions");

    fireEvent.change(
      screen.getByLabelText(
        "Proposed version",
      ),
      {
        target: {
          value: "version-2",
        },
      },
    );

    fireEvent.click(
      screen.getByRole("button", {
        name: "Preview amendment",
      }),
    );

    expect(api).toHaveBeenCalledWith(
      "/purchase-orders/order%2F1/impact-preview",
      {
        requiresAuth: true,

        query: {
          proposed_version_id: "version-2",
        },
      },
    );

    expect(
      await screen.findByText(
        "800.00 EGP",
      ),
    ).toBeInTheDocument();

    expect(
      screen.getByText(
        "Financial reconciliation is required.",
      ),
    ).toBeInTheDocument();

    expect(
      screen.getByText(
        /Confirmation is unavailable/,
      ),
    ).toBeInTheDocument();

    expect(postingRequests()).toHaveLength(0);
  });


  it("previews cancellation without deleting existing obligations", async () => {
    setup();

    await loaded();

    tab("Versions");

    fireEvent.click(
      screen.getByRole("button", {
        name: "Preview cancellation",
      }),
    );

    expect(api).toHaveBeenCalledWith(
      "/purchase-orders/order%2F1/impact-preview",
      {
        requiresAuth: true,

        query: {
          cancellation: true,
        },
      },
    );

    expect(
      await screen.findByText(
        "-400.00 EGP",
      ),
    ).toBeInTheDocument();

    expect(
      screen.getByText("INV-100"),
    ).toBeInTheDocument();

    expect(postingRequests()).toHaveLength(0);
  });


  it("reports failed impact previews without inventing balances", async () => {
    setup();

    await loaded();

    tab("Versions");

    api.mockRejectedValueOnce(
      new Error("Impact preview unavailable"),
    );

    fireEvent.click(
      screen.getByRole("button", {
        name: "Preview cancellation",
      }),
    );

    expect(
      await screen.findByRole("alert"),
    ).toHaveTextContent(
      "Impact preview unavailable",
    );

    expect(
      screen.queryByText("-400.00 EGP"),
    ).not.toBeInTheDocument();
  });

});


describe("Financial allocation eligibility", () => {

  it("does not offer allocation for an unapproved purchase order", async () => {
    detail.order.approval_status = "REVIEWED";

    setup();

    await loaded();

    tab("New allocation");

    expect(
      screen.getByText(
        /An approved purchase order with an effective version is required/,
      ),
    ).toBeInTheDocument();

    expect(postingRequests()).toHaveLength(0);
  });


  it("does not offer allocation without an effective version", async () => {
    Object.assign(detail.order, {
      po_version_id: null,
    });

    setup();

    await loaded();

    tab("New allocation");

    expect(
      screen.getByText(
        /An approved purchase order with an effective version is required/,
      ),
    ).toBeInTheDocument();
  });


  it("requires human-confirmed allocation evidence", async () => {
    setup();

    await loaded();

    tab("New allocation");

    expect(
      screen.getByText(
        "This is a human-confirmed financial posting, not an AI matching suggestion.",
      ),
    ).toBeInTheDocument();

    expect(
      screen.getByLabelText(
        "Approved invoice line",
      ),
    ).toBeInTheDocument();

    expect(postingRequests()).toHaveLength(0);
  });

});