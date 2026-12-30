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


const auth = vi.hoisted(() => ({
  permissions: ["documents:approve", "flags:resolve"],
}));

vi.mock("../context/AuthContext", () => ({
  useAuth: () => ({
    isAdmin: false,
    user: { is_active: true, permissions: auth.permissions },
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
  auth.permissions = ["documents:approve", "flags:resolve"];
  cleanup();
  vi.restoreAllMocks();
});


describe("Document review workflow", () => {

  it("shows the scanning state until the server returns a new review revision", async () => {
    const processing: LocalDocument = { ...document, status: "PROCESSING", extraction: null };
    const finished = { ...document, updated_at: "2026-11-30T12:00:03Z" };
    setup(processing);
    const get = vi.mocked(workspaceApi.get);
    get.mockResolvedValueOnce(processing).mockResolvedValue(finished);
    const getStatus = vi.mocked(workflowApi.status);
    getStatus
      .mockResolvedValueOnce({ ...status, status: "PROCESSING", outcome: null })
      .mockRejectedValueOnce(new Error("Status temporarily unavailable."))
      .mockResolvedValue({ ...status, updated_at: finished.updated_at });
    renderPage();
    expect(await screen.findByText("Extraction in progress. Status refreshes automatically.")).toBeInTheDocument();
    expect(screen.getByLabelText("Invoice number")).toBeDisabled();
    expect(await screen.findByText("Status temporarily unavailable.", {}, { timeout: 4000 })).toBeInTheDocument();
    await waitFor(() => expect(screen.getByLabelText("Invoice number")).toHaveValue("INV-100"), { timeout: 4000 });
    expect(screen.queryByText("Extraction in progress. Status refreshes automatically.")).toBeNull();
  }, 12000);

  it("can cancel reprocessing and keeps saved fields when a retry fails", async () => {
    setup();
    const confirm = vi.spyOn(window, "confirm").mockReturnValueOnce(false).mockReturnValueOnce(true);
    const retry = vi.spyOn(workflowApi, "reprocess").mockRejectedValue(new Error("Processing is unavailable."));
    renderPage();
    const button = await screen.findByRole("button", { name: "Reprocess document" });
    fireEvent.click(button);
    expect(retry).not.toHaveBeenCalled();
    fireEvent.click(button);
    expect(confirm).toHaveBeenCalledTimes(2);
    expect(await screen.findByRole("alert")).toHaveTextContent("Processing is unavailable.");
    expect(screen.getByLabelText("Invoice number")).toHaveValue("INV-100");
  });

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

    // The server returns the document with a new revision after a save.
    const save = vi.spyOn(
      workflowApi,
      "save",
    ).mockResolvedValue({ ...document, updated_at: "2026-12-23T09:00:00Z" });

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
      screen.getByLabelText("Manual verification note (optional)"),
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

// FE-01 §W.7 / §W.8 / §W.9 — duplicate resolution, PO matching,
// review and approval actions.
describe("Review page actions", () => {

  const flag = {
    id: "flag-1",
    document_id: document.document_id,
    matched_document_id: "matched-200",
    matched_file_name: "earlier-invoice.pdf",
    basis: ["SAME_FILE_HASH"],
    resolution: "UNRESOLVED" as const,
    note: null,
    resolved_by: null,
    resolved_at: null,
  };

  it("hides approval and duplicate resolution without permissions", async () => {
    auth.permissions = [];
    setup(document, { issues: [], duplicates: [flag] });
    renderPage();
    await screen.findByText("Your role does not have permission to approve documents.");
    expect(screen.queryByRole("button", { name: "Approve document" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Confirm duplicate" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Dismiss" })).not.toBeInTheDocument();
  });

  it("requires a reason, then confirms a duplicate", async () => {

    setup(document, { issues: [], duplicates: [flag] });

    const resolve = vi.spyOn(workspaceApi, "resolve")
      .mockResolvedValue({ ...flag, resolution: "CONFIRMED" });

    vi.spyOn(window, "confirm").mockReturnValue(true);

    renderPage();

    fireEvent.click(
      await screen.findByRole("button", { name: "Confirm duplicate" }),
    );

    expect(
      (await screen.findAllByText("A duplicate resolution reason is required.")).length,
    ).toBeGreaterThan(0);

    expect(resolve).not.toHaveBeenCalled();

    fireEvent.change(screen.getByLabelText("Decision note"), {
      target: { value: "Uploaded twice by mistake." },
    });

    fireEvent.click(screen.getByRole("button", { name: "Confirm duplicate" }));

    await waitFor(() => {
      expect(resolve).toHaveBeenCalledWith(
        "flag-1",
        "CONFIRMED",
        "Uploaded twice by mistake.",
      );
    });
  });

  it("dismisses a duplicate without a confirmation dialog", async () => {

    setup(document, { issues: [], duplicates: [flag] });

    const resolve = vi.spyOn(workspaceApi, "resolve")
      .mockResolvedValue({ ...flag, resolution: "DISMISSED" });

    const confirm = vi.spyOn(window, "confirm");

    renderPage();

    fireEvent.change(await screen.findByLabelText("Decision note"), {
      target: { value: "Different delivery." },
    });

    fireEvent.click(screen.getByRole("button", { name: "Dismiss" }));

    await waitFor(() => {
      expect(resolve).toHaveBeenCalledWith("flag-1", "DISMISSED", "Different delivery.");
    });

    expect(confirm).not.toHaveBeenCalled();
  });

  it("compares with a selected purchase order and highlights differences", async () => {

    setup();

    vi.spyOn(workflowApi, "candidates").mockResolvedValue([{
      document_id: "po-300",
      po_number: "PO-300",
      supplier_name: "Workflow Supplier",
      order_date: "2026-11-01",
      currency: "EGP",
      total_amount: "5000.00",
      status: "PENDING_REVIEW",
    }]);

    const comparison = {
      result: "HAS_DIFFERENCES" as const,
      comparisons: [
        { field: "Product A #1: Quantity", invoice: "100", purchase_order: "100",
          difference: "0", matched: true },
        { field: "Product A #1: Unit price", invoice: "55.00", purchase_order: "50.00",
          difference: "5.00", matched: false },
        { field: "Total amount", invoice: "5500.00", purchase_order: "5000.00",
          difference: "500.00", matched: false },
      ],
      differences: [],
      invoice_fingerprint: "a",
      po_fingerprint: "b",
    };

    const match = vi.spyOn(workflowApi, "match").mockResolvedValue({
      ...comparison, id: "match-1", po_document_id: "po-300",
    });

    const matches = vi.spyOn(workflowApi, "matches").mockResolvedValue([]);

    renderPage();

    const select = await screen.findByRole("combobox");

    await screen.findByRole("option", { name: /PO-300/ });

    fireEvent.change(select, { target: { value: "po-300" } });

    matches.mockResolvedValue([{
      id: "match-1",
      po_document_id: "po-300",
      po_number: "PO-300",
      result: "HAS_DIFFERENCES",
      differences: comparison,
      created_at: "2026-11-30T12:00:00Z",
      created_by: "user-100",
      stale: false,
    }]);

    fireEvent.click(screen.getByRole("button", { name: "Compare documents" }));

    await waitFor(() => {
      expect(match).toHaveBeenCalledWith("invoice-100", "po-300", document.updated_at);
    });

    const unitPrice = await screen.findByText("Product A #1: Unit price");

    expect(unitPrice.closest("tr")?.className).toContain("wf-difference");

    expect(screen.getByText("500.00")).toBeTruthy();

    expect(
      screen.getByText("Product A #1: Quantity").closest("tr")?.className,
    ).not.toContain("wf-difference");
  });

  it("marks a pending document as reviewed", async () => {

    setup();

    const review = vi.spyOn(workflowApi, "review")
      .mockResolvedValue({ ...document, status: "REVIEWED" });

    renderPage();

    fireEvent.click(await screen.findByRole("button", { name: "Mark reviewed" }));

    await waitFor(() => {
      expect(review).toHaveBeenCalledWith("invoice-100", document.updated_at);
    });
  });

  it("asks for confirmation before approving", async () => {

    setup({ ...document, status: "REVIEWED" });

    const approve = vi.spyOn(workflowApi, "approve")
      .mockResolvedValue({ ...document, status: "APPROVED" });

    const confirm = vi.spyOn(window, "confirm").mockReturnValue(false);

    renderPage();

    const button = await screen.findByRole("button", { name: "Approve document" });

    await waitFor(() => expect((button as HTMLButtonElement).disabled).toBe(false));

    fireEvent.click(button);

    expect(confirm).toHaveBeenCalledTimes(1);

    expect(approve).not.toHaveBeenCalled();

    confirm.mockReturnValue(true);

    fireEvent.click(button);

    await waitFor(() => {
      expect(approve).toHaveBeenCalledWith("invoice-100", document.updated_at);
    });
  });

  it("explains why an approval was blocked", async () => {

    setup({ ...document, status: "REVIEWED" });

    vi.spyOn(workflowApi, "approve").mockRejectedValue(
      new Error("Resolve all duplicate flags before approval."),
    );

    vi.spyOn(window, "confirm").mockReturnValue(true);

    renderPage();

    const button = await screen.findByRole("button", { name: "Approve document" });

    await waitFor(() => expect((button as HTMLButtonElement).disabled).toBe(false));

    fireEvent.click(button);

    expect(
      (await screen.findAllByText("Resolve all duplicate flags before approval.")).length,
    ).toBeGreaterThan(0);
  });

  it("does not offer another approval after the document is approved", async () => {
    setup({ ...document, status: "APPROVED" });
    renderPage();

    await screen.findByText("Document approved successfully. It is now available for export.");
    expect(screen.queryByRole("button", { name: /approve document|review and approve/i })).not.toBeInTheDocument();
  });

  it("reviews and approves a pending document in one step", async () => {

    setup();

    const reviewed = {
      ...document,
      status: "REVIEWED" as const,
      updated_at: "2026-12-23T10:00:00Z",
    };

    const review = vi.spyOn(workflowApi, "review")
      .mockResolvedValue(reviewed);

    const approve = vi.spyOn(workflowApi, "approve")
      .mockResolvedValue({ ...reviewed, status: "APPROVED" });

    vi.spyOn(window, "confirm").mockReturnValue(true);

    renderPage();

    const button = await screen.findByRole(
      "button",
      { name: "Review and approve" },
    ) as HTMLButtonElement;

    await waitFor(() => expect(button.disabled).toBe(false));

    fireEvent.click(button);

    await waitFor(() => {
      expect(review).toHaveBeenCalledWith("invoice-100", document.updated_at);
      expect(approve).toHaveBeenCalledWith("invoice-100", reviewed.updated_at);
    });
  });

  it("saves verified data without a note, once", async () => {

    setup();

    const save = vi.spyOn(workflowApi, "save")
      .mockResolvedValue({ ...document, updated_at: "2026-12-23T11:00:00Z" });

    renderPage();

    fireEvent.change(
      await screen.findByDisplayValue("INV-100"),
      { target: { value: "INV-NO-NOTE" } },
    );

    const button = screen.getByRole("button", {
      name: "Save verified data",
    }) as HTMLButtonElement;

    fireEvent.click(button);
    fireEvent.click(button);
    fireEvent.click(button);

    await waitFor(() => {
      expect(save).toHaveBeenCalledWith(
        "invoice-100",
        document.updated_at,
        expect.objectContaining({ number: "INV-NO-NOTE" }),
        "",
      );
    });

    expect(save).toHaveBeenCalledTimes(1);
  });

});
