import type {
  ReactNode,
} from "react";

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
  MemoryRouter,
  Route,
  Routes,
} from "react-router-dom";

import DocumentReviewPage from "./DocumentReviewPage";

import {
  workspaceApi,
} from "../services/workspaceService";

import type {
  LocalDocument,
} from "../services/workspaceService";

import {
  workflowApi,
} from "../services/workflowService";

import type {
  WorkflowStatus,
} from "../services/workflowService";


vi.mock(
  "../context/AuthContext",

  () => ({

    useAuth: () => ({
      isAdmin: true,
    }),

  }),
);


vi.mock(
  "../components/layout/AriesWorkspace",

  () => ({

    default: ({
      children,
    }: {
      children: ReactNode;
    }) => (
      <main>
        {children}
      </main>
    ),

  }),
);


vi.mock(
  "../components/workspace/DocumentViewer",

  () => ({

    default: () => (

      <div>
        Original document viewer
      </div>

    ),

  }),
);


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
) {

  vi.spyOn(
    workspaceApi,
    "get",
  ).mockResolvedValue(
    currentDocument,
  );

  vi.spyOn(
    workspaceApi,
    "checks",
  ).mockResolvedValue({

    issues: [],
    duplicates: [],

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

  return render(

    <MemoryRouter
      initialEntries={[
        "/documents/invoice-100/review",
      ]}
    >

      <Routes>

        <Route
          path="/documents/:id/review"
          element={
            <DocumentReviewPage />
          }
        />

      </Routes>

    </MemoryRouter>,

  );

}


afterEach(() => {

  cleanup();

  vi.restoreAllMocks();

});


describe(
  "Document review workflow",

  () => {

    it(
      "displays extracted data and confidence",

      async () => {

        setup();

        renderPage();

        expect(
          await screen.findByDisplayValue(
            "INV-100",
          ),
        ).toBeTruthy();

        expect(
          screen.getByDisplayValue(
            "Workflow Supplier",
          ),
        ).toBeTruthy();

        expect(
          screen.getByText("97%"),
        ).toBeTruthy();

      },
    );


    it(
      "saves corrected data using the document revision",

      async () => {

        setup();

        const save = vi.spyOn(
          workflowApi,
          "save",
        ).mockResolvedValue(
          document,
        );

        renderPage();

        const number =
          await screen.findByDisplayValue(
            "INV-100",
          );

        fireEvent.change(
          number,
          {
            target: {
              value: "INV-CORRECTED",
            },
          },
        );

        fireEvent.change(

          screen.getByLabelText(
            "Manual verification note",
          ),

          {
            target: {
              value: "Corrected invoice number.",
            },
          },

        );

        fireEvent.click(

          screen.getByRole(
            "button",
            {
              name: "Save verified data",
            },
          ),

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

      },
    );


    it(
      "prevents editing an approved document",

      async () => {

        setup({
          ...document,
          status: "APPROVED",
        });

        renderPage();

        const input =
          await screen.findByDisplayValue(
            "INV-100",
          ) as HTMLInputElement;

        expect(
          input.disabled,
        ).toBe(true);

        const saveButton =
          screen.getByRole(
            "button",
            {
              name: "Save verified data",
            },
          ) as HTMLButtonElement;

        expect(
          saveButton.disabled,
        ).toBe(true);

        expect(
          screen.getByText(
            "Read-only document",
          ),
        ).toBeTruthy();

      },
    );

  },
);