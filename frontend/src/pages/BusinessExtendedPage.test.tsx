import type { ReactNode } from "react";

import {
  fireEvent,
  render,
  screen,
  waitFor,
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

import { apiRequest } from "../services/api";

import BusinessExtendedPage from "./BusinessExtendedPage";

import NotificationBell from "../components/workspace/NotificationBell";


const auth = vi.hoisted(() => ({
  isAdmin: true,
  user: { id: "user-1" },
}));


vi.mock("../context/AuthContext", () => ({
  useAuth: () => auth,
}));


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
  async original =>
    Object.assign(
      {},
      await original<typeof import("../services/api")>(),
      {
        apiRequest: vi.fn(),
      },
    ),
);


const api = vi.mocked(apiRequest);


beforeEach(() => {
  auth.isAdmin = true;
  api.mockReset();
});


afterEach(() => {
  vi.restoreAllMocks();
});


function page(search: string) {

  return render(

    <MemoryRouter
      initialEntries={[
        `/operations/business/extended${search}`,
      ]}
    >

      <BusinessExtendedPage />

    </MemoryRouter>

  );
}


const empty = {
  items: [],
  total: 0,
  size: 10,

  counters: {
    validation_errors: 0,
    low_confidence: 0,
  },
};


describe("Advanced business workspace", () => {

  it(
    "hides financial views from employees even when URL requests one",

    async () => {

      auth.isAdmin = false;

      api.mockResolvedValue(empty);

      page("?view=orders");

      expect(
        await screen.findByText(
          "No matching documents.",
        ),
      ).toBeInTheDocument();

      expect(
        screen.queryByRole(
          "button",
          {
            name: "orders",
          },
        ),
      ).not.toBeInTheDocument();

      expect(
        screen.queryByRole(
          "button",
          {
            name: "matching",
          },
        ),
      ).not.toBeInTheDocument();

      expect(
        api.mock.calls.every(
          ([path]) =>
            path === "/operations/extended/documents",
        ),
      ).toBe(true);
    },
  );


  it(
    "passes the selected language to the backend",

    async () => {

      api.mockResolvedValue(empty);

      page("?view=documents");

      await screen.findByText(
        "No matching documents.",
      );

      fireEvent.change(

        screen.getByLabelText("language"),

        {
          target: {
            value: "AR",
          },
        },

      );

      await waitFor(() =>

        expect(api).toHaveBeenCalledWith(

          "/operations/extended/documents",

          expect.objectContaining({

            query: expect.objectContaining({
              language: "AR",
            }),

          }),

        ),

      );
    },
  );


  it(
    "opens the notification drawer and provides a read action",

    async () => {

      vi.spyOn(
        document,
        "hidden",
        "get",
      ).mockReturnValue(false);

      api.mockImplementation(

        path => Promise.resolve(

          path.endsWith("unread-count")

            ? {
                unread: 1,
              }

            : path.endsWith("/read")

              ? {
                  updated: 1,
                }

              : {
                  unread: 1,

                  items: [
                    {
                      id: "note-1",

                      title: "Review required",

                      code: "N4",

                      read: false,

                      document_id: null,

                      at: "2026-12-09",
                    },
                  ],
                },

        ),

      );

      render(

        <MemoryRouter>

          <NotificationBell />

        </MemoryRouter>,

      );

      fireEvent.click(

        await screen.findByRole(
          "button",
          {
            name: "Notifications, 1 unread",
          },
        ),

      );

      expect(
        await screen.findByText(
          "Review required",
        ),
      ).toBeInTheDocument();

      fireEvent.click(

        screen.getByRole(
          "button",
          {
            name: "Mark read",
          },
        ),

      );

      await waitFor(() =>

        expect(api).toHaveBeenCalledWith(

          "/operations/notifications/note-1/read",

          expect.objectContaining({
            method: "POST",
          }),

        ),

      );
    },
  );

  it("renders admin purchase orders and financial insights views", async () => {
    api.mockImplementation((path) => {
      if (path === "/operations/extended/orders") {
        return Promise.resolve({
          items: [
            {
              id: "po-1",
              number: "PO-2026-01",
              supplier: "Nile Horizon",
              currency: "EGP",
              revision: "rev-1",
              order_status: "ACTIVE",
              gross: "50000.00",
              invoiced: "20000.00",
              remaining: "30000.00",
              progress: "40",
              invoicing_status: "PARTIALLY_INVOICED",
              execution_status: "OPEN",
              payment_status: "UNPAID",
              document_status: "APPROVED",
              lines: [
                {
                  id: "line-1",
                  order_status: "ACTIVE",
                  quantity: "10",
                  net: "40000.00",
                  tax: "10000.00",
                  discount: "0.00",
                  gross: "50000.00",
                },
              ],
              linked_invoices: [{ invoice_id: "inv-1", amount: "20000.00" }],
              timeline: [{ event: "CREATED", at: "2026-12-01" }],
              references: ["REF-1"],
            },
          ],
          total: 1,
        });
      }
      if (path === "/operations/extended/suppliers") {
        return Promise.resolve({
          profiles: [
            {
              supplier: "Nile Horizon",
              gross: "50000.00",
              share: 0.75,
              monthly: [{ month: "2026-12", total: "50000.00" }],
              references: ["INV-1"],
            },
          ],
          forecast: {
            status: "OK",
            explanation: "Historical baseline",
            forecast: [{ month: "2027-01", expected: "48000.00" }],
          },
        });
      }
      if (path === "/operations/extended/metrics") {
        return Promise.resolve({
          currencies: { EGP: { gross: "50000.00", open: "30000.00" } },
          exceptions: [{ code: "OVER_LIMIT", count: 1 }],
          receivables: [],
        });
      }
      if (path === "/operations/extended/alerts/evaluate") {
        return Promise.resolve({ evaluated: 2 });
      }
      return Promise.resolve(empty);
    });

    page("?view=orders&order=po-1");
    expect(await screen.findByText("PO-2026-01")).toBeInTheDocument();
    expect(screen.getAllByText(/30000\.00 EGP/).length).toBeGreaterThan(0);

    fireEvent.click(screen.getByRole("button", { name: "Financial Insights" }));
    expect(
      await screen.findByText(/Supplier profiles — EGP/),
    ).toBeInTheDocument();
    expect(screen.getByText(/75\.0%/)).toBeInTheDocument();

    fireEvent.click(
      screen.getByRole("button", { name: "Evaluate financial alerts" }),
    );
    await waitFor(() =>
      expect(api).toHaveBeenCalledWith(
        "/operations/extended/alerts/evaluate",
        expect.objectContaining({ method: "POST" }),
      ),
    );
  });

  it("submits read-only Copilot queries inside the NotificationBell drawer", async () => {
    vi.spyOn(document, "hidden", "get").mockReturnValue(false);

    api.mockImplementation((path) => {
      if (path.endsWith("unread-count")) {
        return Promise.resolve({ unread: 2 });
      }
      if (path.endsWith("suggestions")) {
        return Promise.resolve([
          {
            intent: "SPEND_SUMMARY",
            en: "Show total approved spend",
            ar: "إجمالي الإنفاق المعتمد",
          },
        ]);
      }
      if (path === "/operations/extended/copilot") {
        return Promise.resolve({
          language: "en",
          answer_text: "Approved spend totals 42,500 EGP.",
          intent: "SPEND_SUMMARY",
          source: "LEDGER",
          explanation: "Aggregated from approved EGP records.",
          data: [{ currency: "EGP", total: "42500.00" }],
          citations: ["INV-2026-022"],
          suggestions: ["Compare with last month"],
          slots: {},
          chart_spec: [{ currency: "EGP", x: ["Dec"], y: ["42500"] }],
        });
      }
      return Promise.resolve({ unread: 2, items: [] });
    });

    const { container } = render(
      <MemoryRouter>
        <NotificationBell />
      </MemoryRouter>,
    );

    fireEvent.click(
      await screen.findByRole("button", { name: "Notifications, 2 unread" }),
    );
    fireEvent.click(screen.getByRole("button", { name: "Copilot" }));

    const suggestionBtn = await screen.findByRole("button", {
      name: "Show total approved spend",
    });
    fireEvent.click(suggestionBtn);

    fireEvent.click(screen.getByRole("button", { name: /Ask/i }));

    expect(
      await screen.findByText("Approved spend totals 42,500 EGP."),
    ).toBeInTheDocument();
    expect(container.querySelector("details")).toBeNull();
  });

});