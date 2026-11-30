import type { ReactNode } from "react";

import {
  afterEach,
  describe,
  expect,
  it,
  vi,
} from "vitest";

import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";

import {
  createMemoryRouter,
  RouterProvider,
} from "react-router-dom";

import DocumentReviewPage from "./DocumentReviewPage";

import { workspaceApi } from "../services/workspaceService";

import type {
  LocalDocument,
  DocumentChecks,
} from "../services/workspaceService";

import { workflowApi } from "../services/workflowService";

import type {
  WorkflowStatus,
} from "../services/workflowService";


vi.mock("../context/AuthContext", () => ({
  useAuth: () => ({
    isAdmin: true,
  }),
}));


vi.mock("../components/layout/AriesWorkspace", () => ({
  default: ({
    children,
    action,
  }: {
    children: ReactNode;
    action?: ReactNode;
  }) => (
    <main>
      {action}
      {children}
    </main>
  ),
}));


vi.mock("../components/workspace/DocumentViewer", () => ({
  default: () => (
    <div>Original document viewer</div>
  ),
}));


const document: LocalDocument = {
  document_id: "invoice-100",
  company_id: "company-100",
  uploaded_by: "user-100",
  document_type: "INVOICE",
  status: "PENDING_REVIEW",
  file_name: "invoice.pdf",
  content_type: "application/pdf",
  file_size: 1024,
  page_count: 1,
  created_at: "2026-11-30T12:00:00Z",
  updated_at: "2026-11-30T12:00:00Z",
  is_fixture: false,

  extraction: {
    document_type: "INVOICE",
    outcome: "SUCCESS",
    method: "PDF_TEXT",
    purchase_order: null,

    invoice: {
      invoice_number: "INV-100",
      supplier_name: "Workflow Supplier",
      invoice_date: "2026-11-30",
      currency: "EGP",
      subtotal: "100",
      tax_amount: "0",
      discount_amount: "0",
      total_amount: "100",

      line_items: [
        {
          description: "Office supplies",
          quantity: "2",
          unit_price: "50",
          line_total: "100",
        },
      ],
    },

    confidences: [
      {
        field: "invoice_number",
        score: 0.97,
      },
      {
        field: "items.0.quantity",
        score: 0.91,
      },
    ],

    warnings: [],
  },
};


const status: WorkflowStatus = {
  document_id: document.document_id,
  status: document.status,
  outcome: "SUCCESS",
  updated_at: document.updated_at,
  message: null,
  reviewed_by: null,
  reviewed_at: null,
  approved_by: null,
  approved_at: null,
  is_mock: false,
  manual_edit: null,
};


function setup(
  currentDocument = document,
  checks: DocumentChecks = {
    issues: [],
    duplicates: [],
  },
) {

  vi.spyOn(
    workspaceApi,
    "get",
  ).mockImplementation(async id => {

    if (id === "matched-200") {
      return {
        ...document,
        document_id: id,

        extraction: {
          ...document.extraction!,

          invoice: {
            ...document.extraction!.invoice!,
            invoice_number: "INV-MATCHED",
            supplier_name: "Matched Supplier Ltd",
          },
        },
      };
    }

    return currentDocument;
  });


  vi.spyOn(
    workspaceApi,
    "checks",
  ).mockResolvedValue(checks);


  vi.spyOn(
    workspaceApi,
    "ocrText",
  ).mockResolvedValue({
    document_id: document.document_id,
    text: "Extracted invoice source text",
  });


  vi.spyOn(
    workflowApi,
    "status",
  ).mockResolvedValue({
    ...status,
    status: currentDocument.status,
  });


  vi.spyOn(
    workflowApi,
    "candidates",
  ).mockResolvedValue([]);


  vi.spyOn(
    workflowApi,
    "matches",
  ).mockResolvedValue([]);
}


function renderPage() {

  const router = createMemoryRouter(
    [
      {
        path: "/documents/:id/review",
        element: <DocumentReviewPage />,
      },
      {
        path: "/documents/:id",
        element: <h1>Document details destination</h1>,
      },
    ],
    {
      initialEntries: [
        "/documents/invoice-100/review",
      ],
    },
  );

  render(
    <RouterProvider router={router} />,
  );

  return router;
}


afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});


describe("Document review workflow", () => {

  it("displays extracted data and confidence", async () => {

    setup();
    renderPage();

    expect(
      await screen.findByDisplayValue("INV-100"),
    ).toBeTruthy();

    expect(
      screen.getByDisplayValue("Workflow Supplier"),
    ).toBeTruthy();

    expect(
      screen.getByText("97%"),
    ).toBeTruthy();

    expect(
      screen.getByText("91%"),
    ).toBeTruthy();

    expect(
      await screen.findByText(
        "Extracted invoice source text",
      ),
    ).toBeTruthy();
  });


  it("saves corrected data using the document revision", async () => {

    setup();

    const save = vi.spyOn(
      workflowApi,
      "save",
    ).mockResolvedValue(document);

    renderPage();

    fireEvent.change(
      await screen.findByDisplayValue("INV-100"),
      {
        target: {
          value: "INV-CORRECTED",
        },
      },
    );

    fireEvent.change(
      screen.getByLabelText("Manual verification note"),
      {
        target: {
          value: "Corrected invoice number.",
        },
      },
    );

    fireEvent.click(
      screen.getByRole("button", {
        name: "Save verified data",
      }),
    );

    await waitFor(() => {
      expect(save).toHaveBeenCalledWith(
        "invoice-100",
        document.updated_at,
        expect.objectContaining({
          number: "INV-CORRECTED",
        }),
        "Corrected invoice number.",
      );
    });
  });


  it("prevents editing an approved document", async () => {

    setup({
      ...document,
      status: "APPROVED",
    });

    renderPage();

    const input = await screen.findByDisplayValue(
      "INV-100",
    ) as HTMLInputElement;

    expect(input.disabled).toBe(true);

    const saveButton = screen.getByRole(
      "button",
      {
        name: "Save verified data",
      },
    ) as HTMLButtonElement;

    expect(saveButton.disabled).toBe(true);

    expect(
      screen.getByText("Read-only document"),
    ).toBeTruthy();
  });


  it("blocks internal navigation until the user confirms", async () => {

    setup();

    const confirm = vi.spyOn(
      window,
      "confirm",
    ).mockReturnValue(false);

    const router = renderPage();

    fireEvent.change(
      await screen.findByLabelText("Invoice number"),
      {
        target: {
          value: "UNSAVED",
        },
      },
    );

    fireEvent.click(
      screen.getByRole("link", {
        name: "Back to document",
      }),
    );

    await waitFor(() => {
      expect(confirm).toHaveBeenCalledTimes(1);
    });

    expect(
      router.state.location.pathname,
    ).toBe(
      "/documents/invoice-100/review",
    );

    expect(
      screen.getByDisplayValue("UNSAVED"),
    ).toBeTruthy();

    confirm.mockReturnValue(true);

    fireEvent.click(
      screen.getByRole("link", {
        name: "Back to document",
      }),
    );

    expect(
      await screen.findByText(
        "Document details destination",
      ),
    ).toBeTruthy();
  });


  it("marks affected header and line item fields and displays matched identity", async () => {

    const issue = {
      id: "issue-1",
      document_id: document.document_id,
      rule_code: "R1",
      severity: "ERROR" as const,
      field_key: "total_amount",
      message: "Invalid total",
      acknowledged: false,
      note: null,
      acknowledged_by: null,
      acknowledged_at: null,
    };

    setup(document, {
      issues: [
        issue,
        {
          ...issue,
          id: "issue-2",
          field_key: "line_items[0]",
          line_no: 1,
        },
      ],

      duplicates: [
        {
          id: "flag-1",
          document_id: document.document_id,
          matched_document_id: "matched-200",
          matched_file_name: "other.pdf",
          basis: ["SAME_FILE_HASH"],
          resolution: "UNRESOLVED",
          note: null,
          resolved_by: null,
          resolved_at: null,
        },
      ],
    });

    renderPage();

    const totalInput = await screen.findByLabelText(
      "Total amount",
    );

    expect(
      totalInput.getAttribute("aria-invalid"),
    ).toBe("true");

    expect(
      screen.getByLabelText(
        "Quantity item 1",
      ).getAttribute("aria-invalid"),
    ).toBe("true");

    expect(
      screen.getByLabelText(
        "Supplier",
      ).getAttribute("aria-invalid"),
    ).toBe("false");

    expect(
      await screen.findByText("INV-MATCHED"),
    ).toBeTruthy();

    expect(
      screen.getByText("Matched Supplier Ltd"),
    ).toBeTruthy();
  });


  it("keeps the review usable when OCR text cannot be fetched", async () => {

    setup();

    vi.mocked(
      workspaceApi.ocrText,
    ).mockRejectedValue(
      new Error("Text unavailable"),
    );

    renderPage();

    expect(
      await screen.findByText("Text unavailable"),
    ).toBeTruthy();

    expect(
      screen.getByDisplayValue("INV-100"),
    ).toBeTruthy();
  });

});