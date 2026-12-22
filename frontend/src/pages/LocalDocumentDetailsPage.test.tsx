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

import LocalDocumentDetailsPage from "./LocalDocumentDetailsPage";

vi.mock("../context/AuthContext", () => ({
  useAuth: () => ({
    user: { is_active: true, permissions: ["flags:resolve"] },
  }),
}));

import {
  workspaceApi,
} from "../services/workspaceService";

import type {
  LocalDocument,
  DocumentChecks,
} from "../services/workspaceService";


vi.mock(
  "../components/layout/AriesWorkspace",
  () => ({
    default: ({
      children,
    }: {
      children: ReactNode;
    }) => (
      <main>{children}</main>
    ),
  }),
);


vi.mock(
  "../components/workspace/DocumentViewer",
  () => ({
    default: () => (
      <div>Original document viewer</div>
    ),
  }),
);


const document: LocalDocument = {

  document_id: "document-100",
  company_id: "company-100",
  uploaded_by: "user-100",

  document_type: "INVOICE",
  status: "PENDING_REVIEW",

  file_name: "invoice.pdf",
  content_type: "application/pdf",
  file_size: 1000,
  page_count: 1,

  created_at: "2026-11-30T12:00:00Z",
  updated_at: "2026-11-30T12:00:00Z",

  is_fixture: false,

  extraction: {

    document_type: "INVOICE",

    outcome: "SUCCESS",

    method: null,

    purchase_order: null,

    invoice: {

      invoice_number: "INV-100",

      supplier_name: "Integration Supplier",

      invoice_date: "2026-11-30",

      currency: "EGP",

      subtotal: "100",

      tax_amount: "10",

      discount_amount: "0",

      total_amount: "125",

      line_items: [
        {
          description: "Test item",
          quantity: "2",
          unit_price: "50",
          line_total: "100",
        },
      ],

    },

    confidences: [],
    warnings: [],

  },

};


const checks: DocumentChecks = {

  issues: [

    {
      id: "issue-100",
      document_id: "document-100",

      rule_code: "R1",
      severity: "ERROR",

      field_key: "total_amount",

      message:
        "The total does not match the calculation.",

      acknowledged: false,

      note: null,

      acknowledged_by: null,

      acknowledged_at: null,
    },

  ],

  duplicates: [],

};


function renderPage() {

  return render(
    <MemoryRouter
      initialEntries={[
        "/documents/document-100",
      ]}
    >

      <Routes>

        <Route
          path="/documents/:id"
          element={
            <LocalDocumentDetailsPage />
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


describe("PostgreSQL workspace document details", () => {

  it(
    "displays stored document information and validation",
    async () => {

      vi.spyOn(
        workspaceApi,
        "get",
      ).mockResolvedValue(
        document,
      );

      vi.spyOn(
        workspaceApi,
        "checks",
      ).mockResolvedValue(
        checks,
      );

      renderPage();

      expect(
        await screen.findByText(
          "INV-100",
        ),
      ).toBeTruthy();

      expect(
        screen.getByText(
          "Integration Supplier",
        ),
      ).toBeTruthy();

      expect(
        screen.getByText(
          "The total does not match the calculation.",
        ),
      ).toBeTruthy();

      expect(
        screen.getByText(
          "125 EGP",
        ),
      ).toBeTruthy();

    },
  );


  it(
    "runs the validation refresh endpoint",
    async () => {

      vi.spyOn(
        workspaceApi,
        "get",
      ).mockResolvedValue(
        document,
      );

      vi.spyOn(
        workspaceApi,
        "checks",
      ).mockResolvedValue(
        checks,
      );

      const refresh = vi.spyOn(
        workspaceApi,
        "refreshChecks",
      ).mockResolvedValue(
        checks,
      );

      renderPage();

      const button =
        await screen.findByRole(
          "button",
          {
            name: "Run checks",
          },
        );

      fireEvent.click(button);

      await waitFor(() => {

        expect(refresh).toHaveBeenCalledWith(
          "document-100",
        );

      });

    },
  );


  it(
    "requires a note before acknowledging an error",
    async () => {

      vi.spyOn(
        workspaceApi,
        "get",
      ).mockResolvedValue(
        document,
      );

      vi.spyOn(
        workspaceApi,
        "checks",
      ).mockResolvedValue(
        checks,
      );

      const acknowledge = vi.spyOn(
        workspaceApi,
        "acknowledge",
      ).mockResolvedValue(
        checks.issues[0],
      );

      renderPage();

      fireEvent.click(
        await screen.findByRole(
          "button",
          {
            name: "Acknowledge",
          },
        ),
      );

      expect(
        screen.getByRole(
          "alert",
        ).textContent,
      ).toContain(
        "Enter an acknowledgement note.",
      );

      expect(
        acknowledge,
      ).not.toHaveBeenCalled();

    },
  );

});