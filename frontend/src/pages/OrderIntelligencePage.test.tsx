import type { ReactNode } from "react";

import {
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";

import {
  MemoryRouter,
} from "react-router-dom";

import {
  beforeEach,
  describe,
  expect,
  it,
  vi,
} from "vitest";

import {
  apiRequest,
} from "../services/api";

import OrderIntelligencePage from "./OrderIntelligencePage";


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
  "../services/api",
  async (original) => ({
    ...await original<
      typeof import("../services/api")
    >(),

    apiRequest: vi.fn(),
  }),
);


const api = vi.mocked(apiRequest);

const revision = "a".repeat(64);


const order = {
  id: "PO-001",
  number: "PO-001",
  supplier: "Demo",
  currency: "EGP",

  gross: "500000",
  quantity: "50",

  invoiced: "350000",
  remaining: "150000",

  order_status: "ACTIVE",

  invoicing_status: "PARTIALLY_INVOICED",

  execution_status: "NOT_VERIFIED",

  payment_status: "NOT_VERIFIED",

  document_status: "FIXTURE",

  revision,

  version: 1,

  history: [
    {
      version: 1,

      action: "ORIGINAL",

      gross: "500000",

      quantity: "50",

      actor: "fixture",

      reason: "Original order",

      at: null,
    },
  ],

  provenance: ["seed-1"],

  postings: [],
};


const analysis = {
  revision,

  invoice: {
    name: "invoice.png",

    supplier_name: "Demo",

    fixture: true,
  },

  risk_score: 20,

  risk_level: "LOW",

  supplier: {
    matched_name: "Demo",

    similarity: 1,

    is_new: false,
  },

  signals: [
    {
      key: "signal-1",

      code: "A5",

      name: "DATE_ANOMALY",

      severity: "MEDIUM",

      explanation: "Future invoice date",

      resolved: false,
    },
  ],

  duplicates: [],

  candidates: [],

  decisions: [],

  history: [],

  recommendation: {
    decision: "UNMATCHED",

    why: ["NO_CANDIDATES"],
  },

  model: {
    embedder: "test-fixture",

    reason: "Test data",
  },

  candidate_count: 0,

  analysed_count: 0,

  skipped_invalid_documents: 0,

  limitations: [],
};


function show(query: string) {

  return render(

    <MemoryRouter
      initialEntries={[
        `/operations/intelligence${query}`,
      ]}
    >

      <OrderIntelligencePage />

    </MemoryRouter>

  );
}


beforeEach(() => {
  api.mockReset();
});


describe("Order Intelligence", () => {

  it(
    "renders evidence and submits a revision-bound decision",

    async () => {

      api.mockImplementation(
        path => Promise.resolve(

          path === "/operations/intelligence/documents"

            ? [
                {
                  id: "doc-1",

                  name: "invoice.png",

                  fixture: true,
                },
              ]

            : analysis,

        ),
      );


      show("?document=doc-1");


      expect(
        await screen.findByText(
          "Risk: 20/100 — LOW",
        ),
      ).toBeInTheDocument();


      expect(
        screen.getByRole(
          "button",
          {
            name: "Dismiss",
          },
        ),
      ).toBeDisabled();


      fireEvent.change(

        screen.getByLabelText(
          "Review reason (at least 10 characters)",
        ),

        {
          target: {
            value: "Reviewed source date",
          },
        },

      );


      fireEvent.click(
        screen.getByRole(
          "button",
          {
            name: "Dismiss",
          },
        ),
      );


      await waitFor(() =>

        expect(api).toHaveBeenCalledWith(

          "/operations/intelligence/documents/doc-1/decisions",

          expect.objectContaining({

            requiresAuth: true,

            method: "POST",

            body: {
              revision,

              kind: "signal",

              target: "signal-1",

              action: "DISMISS",

              reason: "Reviewed source date",
            },

          }),

        ),

      );

    },
  );


  it(
    "does not apply a change until preview and explicit confirmation",

    async () => {

      api.mockImplementation(

        path => Promise.resolve(

          path.endsWith("/preview")

            ? {
                previous_gross: "500000",

                proposed_gross: "600000",

                previous_quantity: "50",

                proposed_quantity: "60",

                remaining: "250000",

                remaining_quantity: "25",

                applied: false,
              }

            : {
                orders: [order],

                loaded: true,

                mode: "SYNTHETIC",
              },

        ),

      );


      show(
        "?view=orders&order=PO-001",
      );


      expect(
        await screen.findByText(
          "PO-001 · V1",
        ),
      ).toBeInTheDocument();


      fireEvent.change(

        screen.getByLabelText("New gross"),

        {
          target: {
            value: "600000",
          },
        },

      );


      fireEvent.change(

        screen.getByLabelText("New quantity"),

        {
          target: {
            value: "60",
          },
        },

      );


      fireEvent.change(

        screen.getByLabelText("Change reason"),

        {
          target: {
            value: "Increase order amount",
          },
        },

      );


      fireEvent.click(

        screen.getByRole(
          "button",
          {
            name: "Preview change",
          },
        ),

      );


      const confirm =
        await screen.findByRole(
          "button",
          {
            name: "Confirm amendment",
          },
        );


      expect(
        api.mock.calls.some(
          ([path]) => path.endsWith("/apply"),
        ),
      ).toBe(false);


      fireEvent.click(confirm);


      await waitFor(() =>

        expect(api).toHaveBeenCalledWith(

          "/operations/order-history/PO-001/apply",

          expect.objectContaining({

            method: "POST",

            body: {
              revision,

              action: "AMEND",

              gross: "600000",

              quantity: "60",

              reason: "Increase order amount",
            },

          }),

        ),

      );

    },
  );


  it(
    "renders server failures instead of fabricated empty orders",

    async () => {

      api.mockRejectedValue(
        new Error("Backend unavailable"),
      );


      show("?view=orders");


      expect(
        await screen.findByRole("alert"),
      ).toHaveTextContent(
        "Backend unavailable",
      );


      expect(
        screen.queryByText(
          "No orders match the filters.",
        ),
      ).not.toBeInTheDocument();

    },
  );

});