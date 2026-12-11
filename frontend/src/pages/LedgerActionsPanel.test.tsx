import {
  fireEvent,
  render,
  screen,
  waitFor,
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

import type { UserRole } from "../types/auth";

import { apiRequest } from "../services/api";

import LedgerActionsPanel, {
  BusinessAlertsPanel,
} from "./LedgerActionsPanel";

const auth = vi.hoisted(() => ({
  role: "ADMIN" as UserRole,
}));

vi.mock("../context/AuthContext", () => ({
  useAuth: () => ({
    user: {
      id: "user-1",
      company_id: "company-1",
      role: auth.role,
      is_active: true,
      permissions: auth.role === "EMPLOYEE"
        ? ["documents:view", "profile:self"]
        : [
            "analytics:view",
            "documents:approve",
            "reports:view",
          ],
    },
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

const api = vi.mocked(apiRequest);

const order = {
  purchase_order_id: "order/1",
  po_number: "PO-100",
  supplier_name: "Example Supplier",
  currency: "EGP",
};

const detail = {
  order,

  invoices: [
    {
      invoice_id: "invoice-1",
      document_id: "document-1",
      invoice_number: "INV-100",
      invoice_gross: "500.00",
      outstanding_gross: "350.00",
      currency: "EGP",
    },
  ],

  lines: [
    {
      po_version_line_id: "line-1",
      line_no: 1,
      description: "Equipment",
      uom: "EA",
      ordered_quantity: "10",
      fulfilled_quantity: "2",
    },
  ],

  events: [
    {
      id: "event-1",
      allocation_id: "allocation-1",
      event_kind: "INVOICE",
      signed_gross: "500.00",
      currency: "EGP",
      posted_at: "2026-12-01",
    },
  ],

  versions: [
    {
      id: "version-1",
      version_no: 1,
      status: "ACTIVE",
      source_document_id: "original-po",
    },
    {
      id: "version-2",
      version_no: 2,
      status: "DRAFT",
      source_document_id: "amendment-po",
    },
  ],
};

const evidence = {
  items: [
    {
      id: "payment/1",
      original_filename: "payment.pdf",
      doc_type: "PAYMENT_CONFIRMATION",
    },
    {
      id: "delivery-1",
      original_filename: "delivery.pdf",
      doc_type: "DELIVERY_NOTE",
    },
    {
      id: "cancellation-1",
      original_filename: "cancellation.pdf",
      doc_type: "PO_CANCELLATION",
    },
    {
      id: "unsupported-1",
      original_filename: "invoice.pdf",
      doc_type: "INVOICE",
    },
  ],

  truncated: false,
};

const alerts = {
  over_invoiced: [
    {
      id: "alert-1",
      purchase_order_id: "order/1",
      po_number: "PO-100",
      currency: "EGP",
      ordered_gross: "500.00",
      invoiced_gross: "600.00",
      remaining_gross: "-100.00",
    },
  ],

  invoice_review: [
    {
      id: "alert-2",
      document_id: "document/1",
      invoice_number: "INV-100",
      currency: "EGP",
      invoice_gross: "500.00",
      allocated_gross: "400.00",
      credited_gross: "0.00",
      paid_gross: "150.00",
      outstanding_gross: "350.00",
    },
  ],

  open_exceptions: [],
  maximum_per_category: 100,
};

const preview = {
  kind: "PAYMENT",
  impact: {
    currency: "EGP",
    amount: "125.50",
    outstanding_after: "224.50",
  },
  preview_digest: "test-preview-digest",
  posted: false,
};

const confirmation = {
  kind: "PAYMENT",
  event_id: "event-confirmed",
  posted: true,
  replayed: false,
};

beforeEach(() => {
  auth.role = "ADMIN";

  api.mockReset();

  api.mockImplementation(async (path, options) => {
    switch (path) {
      case "/orders/ledger":
        return {
          items: [order],
          total: 1,
        };

      case "/orders/ledger/order%2F1":
        return detail;

      case "/ledger/actions/evidence":
        return evidence;

      case "/ledger/actions/credit-lines":
        return {
          items: [],
          truncated: false,
        };

      case "/ledger/actions/alerts":
        return alerts;

      case "/ledger/actions/preview":
        if (options?.method !== "POST") {
          throw new Error("Invalid preview method");
        }

        return preview;

      case "/ledger/actions/confirm":
        if (options?.method !== "POST") {
          throw new Error("Invalid confirmation method");
        }

        return confirmation;

      default:
        throw new Error(`Unexpected request: ${path}`);
    }
  });
});

function setup() {
  return render(
    <MemoryRouter>
      <LedgerActionsPanel />
    </MemoryRouter>,
  );
}

function alertSetup() {
  return render(
    <MemoryRouter>
      <BusinessAlertsPanel />
    </MemoryRouter>,
  );
}

function change(label: string | RegExp, value: string) {
  fireEvent.change(
    screen.getByLabelText(label),
    {
      target: { value },
    },
  );
}

function previewButton() {
  return screen.getByRole("button", {
    name: "Preview financial impact",
  });
}

function verification() {
  return screen.getByRole("checkbox", {
    name: /I have independently checked/,
  });
}

function requests(path: string) {
  return api.mock.calls.filter(
    ([url]) => url === path,
  );
}

async function selectOrder() {
  await screen.findByRole("option", {
    name: /PO-100/,
  });

  change("Purchase order", "order/1");

  await screen.findByRole("heading", {
    name: "PO-100",
  });
}

async function preparePayment(verify = true) {
  setup();

  await selectOrder();

  await screen.findByRole("option", {
    name: /payment\.pdf/,
  });

  change("Linked approved invoice", "invoice-1");
  change("Actual payment amount", "125.50");
  change("Supporting document", "payment/1");

  change(
    "Reviewer justification",
    "  Verified against approved payment evidence.  ",
  );

  if (verify) {
    fireEvent.click(verification());
  }
}

async function runPreview() {
  fireEvent.click(previewButton());

  expect(
    await screen.findByRole("heading", {
      name: "Review operation impact",
    }),
  ).toBeInTheDocument();
}

describe("Financial action permissions", () => {
  it("denies employees before requesting financial records", () => {
    auth.role = "EMPLOYEE";

    setup();

    expect(
      screen.getByRole("alert"),
    ).toHaveTextContent(
      "Financial operations require an authorized role.",
    );

    expect(api).not.toHaveBeenCalled();
  });

  it.each(["OWNER", "ADMIN"] as const)(
    "exposes authorized operation types to %s",
    async role => {
      auth.role = role;

      setup();

      await screen.findByRole("option", {
        name: /PO-100/,
      });

      const navigation = within(
        screen.getByRole("navigation", {
          name: "Financial action types",
        }),
      );

      for (const action of [
        "Payment",
        "Delivery",
        "Reversal",
        "Credit note",
        "Amendment",
        "Cancellation",
      ]) {
        expect(
          navigation.getByRole("button", {
            name: action,
          }),
        ).toBeInTheDocument();
      }
    },
  );

  it("does not expose amendment or cancellation to managers", async () => {
    auth.role = "MANAGER";

    setup();

    await screen.findByRole("option", {
      name: /PO-100/,
    });

    expect(
      screen.getByRole("button", {
        name: "Payment",
      }),
    ).toBeInTheDocument();

    expect(
      screen.queryByRole("button", {
        name: "Amendment",
      }),
    ).not.toBeInTheDocument();

    expect(
      screen.queryByRole("button", {
        name: "Cancellation",
      }),
    ).not.toBeInTheDocument();
  });
});

describe("Financial action validation", () => {
  it("requires explicit source verification before preview", async () => {
    await preparePayment(false);

    expect(previewButton()).toBeDisabled();

    expect(
      requests("/ledger/actions/preview"),
    ).toHaveLength(0);

    fireEvent.click(verification());

    expect(previewButton()).toBeEnabled();
  });

  it.each([
    "0",
    "-10",
    "12.345",
    "NaN",
    "Infinity",
    "1e3",
  ])("rejects invalid payment amount %s", async amount => {
    await preparePayment();

    change("Actual payment amount", amount);

    fireEvent.click(verification());

    expect(previewButton()).toBeDisabled();

    expect(
      requests("/ledger/actions/preview"),
    ).toHaveLength(0);
  });

  it("invalidates verification after financial values change", async () => {
    await preparePayment();

    expect(previewButton()).toBeEnabled();

    change("Actual payment amount", "150.00");

    expect(verification()).not.toBeChecked();

    expect(previewButton()).toBeDisabled();
  });

  it("requires a meaningful reviewer justification", async () => {
    await preparePayment();

    change("Reviewer justification", "Short");

    fireEvent.click(verification());

    expect(previewButton()).toBeDisabled();
  });

  it("filters evidence by operation type", async () => {
    await preparePayment();

    const supportingDocument = within(
      screen.getByRole("combobox", {
        name: "Supporting document",
      }),
    );

    expect(
      supportingDocument.getByRole("option", {
        name: /payment\.pdf/,
      }),
    ).toBeInTheDocument();

    expect(
      supportingDocument.queryByRole("option", {
        name: /delivery\.pdf/,
      }),
    ).not.toBeInTheDocument();

    expect(
      supportingDocument.queryByRole("option", {
        name: /invoice\.pdf/,
      }),
    ).not.toBeInTheDocument();

    expect(
      screen.getByRole("link", {
        name: "Review supporting document",
      }),
    ).toHaveAttribute(
      "href",
      "/documents/payment%2F1",
    );
  });
});

describe("Financial preview and confirmation", () => {
  it("previews an authenticated operation without posting it", async () => {
    await preparePayment();

    await runPreview();

    expect(api).toHaveBeenCalledWith(
      "/ledger/actions/preview",
      {
        method: "POST",
        requiresAuth: true,
        timeoutMs: 60000,

        body: {
          kind: "PAYMENT",
          target_id: "invoice-1",
          amount: "125.50",
          note: "Verified against approved payment evidence.",
          verified: true,
          occurred_at: expect.any(String),
          evidence_document_id: "payment/1",
          idempotency_key: expect.any(String),
        },
      },
    );

    expect(
      requests("/ledger/actions/confirm"),
    ).toHaveLength(0);

    expect(
      screen.getByText(/Preview only/),
    ).toBeInTheDocument();

    expect(
      screen.getByText("224.50"),
    ).toBeInTheDocument();
  });

  it("cancels a preview without posting a financial event", async () => {
    await preparePayment();

    await runPreview();

    fireEvent.click(
      screen.getByRole("button", {
        name: "Cancel preview",
      }),
    );

    expect(
      screen.queryByRole("heading", {
        name: "Review operation impact",
      }),
    ).not.toBeInTheDocument();

    expect(
      requests("/ledger/actions/confirm"),
    ).toHaveLength(0);
  });

  it("confirms using the same body and preview digest", async () => {
    await preparePayment();

    await runPreview();

    const body =
      requests("/ledger/actions/preview")[0][1]?.body as
        Record<string, unknown>;

    fireEvent.click(
      screen.getByRole("button", {
        name: "Confirm operation",
      }),
    );

    expect(api).toHaveBeenCalledWith(
      "/ledger/actions/confirm",
      {
        method: "POST",
        requiresAuth: true,
        timeoutMs: 60000,

        body: {
          ...body,
          preview_digest: preview.preview_digest,
        },
      },
    );

    expect(
      await screen.findByText(
        /Operation recorded successfully/,
      ),
    ).toHaveTextContent("event-confirmed");

    expect(
      requests("/ledger/actions/confirm"),
    ).toHaveLength(1);
  });

  it("rejects a preview response that claims the operation was posted", async () => {
    await preparePayment();

    api.mockResolvedValueOnce({
      ...preview,
      posted: true,
    });

    fireEvent.click(previewButton());

    expect(
      await screen.findByRole("alert"),
    ).toHaveTextContent(
      "Unexpected preview response.",
    );

    expect(
      screen.queryByRole("button", {
        name: "Confirm operation",
      }),
    ).not.toBeInTheDocument();
  });

  it("does not report success if the server does not confirm posting", async () => {
    await preparePayment();

    await runPreview();

    api.mockResolvedValueOnce({
      ...confirmation,
      posted: false,
    });

    fireEvent.click(
      screen.getByRole("button", {
        name: "Confirm operation",
      }),
    );

    expect(
      await screen.findByRole("alert"),
    ).toHaveTextContent(
      "Server did not confirm the operation.",
    );

    expect(
      screen.queryByText(
        /Operation recorded successfully/,
      ),
    ).not.toBeInTheDocument();
  });

  it("reuses the same idempotency key after an uncertain confirmation", async () => {
    await preparePayment();

    await runPreview();

    api.mockRejectedValueOnce(
      new Error("Connection interrupted"),
    );

    fireEvent.click(
      screen.getByRole("button", {
        name: "Confirm operation",
      }),
    );

    expect(
      await screen.findByRole("alert"),
    ).toHaveTextContent(
      "Do not create another posting.",
    );

    expect(
      screen.getByRole("button", {
        name: "Cancel preview",
      }),
    ).toBeDisabled();

    const first =
      requests("/ledger/actions/confirm")[0][1]?.body;

    fireEvent.click(
      screen.getByRole("button", {
        name: "Retry same confirmation",
      }),
    );

    await screen.findByText(
      /Operation recorded successfully/,
    );

    const confirmations =
      requests("/ledger/actions/confirm");

    expect(confirmations).toHaveLength(2);

    expect(confirmations[1][1]?.body).toEqual(first);

    expect(
      requests("/ledger/actions/preview"),
    ).toHaveLength(1);
  });

  it("locks controls while confirmation is pending", async () => {
    await preparePayment();

    await runPreview();

    let resolve!: (value: typeof confirmation) => void;

    const pending = new Promise<typeof confirmation>(
      done => {
        resolve = done;
      },
    );

    api.mockReturnValueOnce(pending);

    fireEvent.click(
      screen.getByRole("button", {
        name: "Confirm operation",
      }),
    );

    const recording = screen.getByRole("button", {
      name: /Recording/,
    });

    expect(recording).toBeDisabled();

    fireEvent.click(recording);

    expect(
      requests("/ledger/actions/confirm"),
    ).toHaveLength(1);

    resolve(confirmation);

    await screen.findByText(
      /Operation recorded successfully/,
    );
  });
});

describe("Business alerts", () => {
  it("loads authenticated ledger alerts and preserves evidence links", async () => {
    alertSetup();

    expect(
      await screen.findByText("-100.00"),
    ).toBeInTheDocument();

    expect(
      screen.getByText("INV-100"),
    ).toBeInTheDocument();

    expect(api).toHaveBeenCalledWith(
      "/ledger/actions/alerts",
      expect.objectContaining({
        requiresAuth: true,
        cache: "no-store",
      }),
    );

    expect(
      screen.getByRole("link", {
        name: "View order",
      }),
    ).toHaveAttribute(
      "href",
      "/operations/business?tab=orders&order=order%2F1",
    );

    expect(
      screen.getByRole("link", {
        name: "View document",
      }),
    ).toHaveAttribute(
      "href",
      "/documents/document%2F1",
    );

    expect(
      screen.getByText(
        "No matching stored records.",
      ),
    ).toBeInTheDocument();
  });

  it("reports failed loading and permits retry", async () => {
    api.mockRejectedValueOnce(
      new Error("Ledger unavailable"),
    );

    alertSetup();

    expect(
      await screen.findByRole("alert"),
    ).toHaveTextContent("Ledger unavailable");

    fireEvent.click(
      screen.getByRole("button", {
        name: "Retry",
      }),
    );

    expect(
      await screen.findByText("-100.00"),
    ).toBeInTheDocument();
  });

  it("refreshes the financial alert data", async () => {
    alertSetup();

    await screen.findByText("-100.00");

    fireEvent.click(
      screen.getByRole("button", {
        name: "Refresh",
      }),
    );

    await waitFor(() => {
      expect(
        requests("/ledger/actions/alerts"),
      ).toHaveLength(2);
    });
  });
});