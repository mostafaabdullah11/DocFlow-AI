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

import { apiRequest } from "../services/api";

import LiveDocumentUpload from "../components/documents/LiveDocumentUpload";

import OrderLedgerPanel from "../pages/OrderLedgerPanel";

import LiveReportsPanel from "../pages/LiveReportsPanel";

import LiveForecastPanel from "../pages/LiveForecastPanel";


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


const invoice = {
  id: "document-1",

  file_name: "invoice.pdf",

  status: "UPLOADED",

  document_type: "INVOICE",
};


const order = {
  purchase_order_id: "order-1",

  document_id: "document-1",

  po_number: "PO-100",

  supplier_name: "Example Supplier",

  project_name: "Example Project",

  project_code: "PROJECT-1",

  tax_id: "123456789",

  currency: "EGP",

  approval_status: "APPROVED",

  version_no: 1,

  version_status: "ACTIVE",

  po_version_id: "version-1",

  ordered_gross: "1000.00",

  invoiced_gross: "400.00",

  remaining_gross: "600.00",

  invoicing_progress: "40",

  invoicing_status: "PARTIAL",
};


const report = {
  columns: [
    "supplier",
    "currency",
    "gross",
  ],

  items: [
    {
      supplier: "Example Supplier",
      currency: "EGP",
      gross: "1000.00",
    },

    {
      supplier: "Example Supplier",
      currency: "USD",
      gross: "50.00",
    },
  ],

  total: 2,
};


beforeEach(() => {
  api.mockReset();

  api.mockImplementation(
    async (path, options) => {

      if (
        path === "/documents"
        && options?.method === "POST"
      ) {
        return invoice;
      }

      if (path === "/orders/ledger") {
        return {
          items: [order],
          page: 1,
          size: 20,
          total: 1,
        };
      }

      if (path.startsWith("/reports/")) {
        return report;
      }

      if (path === "/analytics/forecast") {
        return {
          status: "OK",

          currency: "EGP",

          explanation: "Forecast based on historical postings.",

          basis: "Posted ledger records",

          method: "Moving average",

          backtest_smape: 12.5,

          history: [
            {
              date: "2026-01-01",
              gross: "100.00",
            },
          ],

          forecast: [
            {
              month: "2026-02",

              forecast: 110,

              lower_80: 90,

              upper_80: 130,
            },
          ],
        };
      }

      throw new Error(
        `Unexpected request: ${path}`,
      );
    },
  );
});


function upload() {
  return render(
    <MemoryRouter>
      <LiveDocumentUpload />
    </MemoryRouter>,
  );
}


function choose(file: File) {
  fireEvent.change(
    screen.getByLabelText(
      "Choose document",
    ),
    {
      target: {
        files: [file],
      },
    },
  );
}


function validFile() {
  return new File(
    ["sample document"],
    "invoice.pdf",
    {
      type: "application/pdf",
    },
  );
}


function ledger() {
  return render(
    <MemoryRouter
      initialEntries={[
        "/operations/business?tab=orders",
      ]}
    >
      <OrderLedgerPanel />
    </MemoryRouter>,
  );
}


describe("Live document upload", () => {

  it("does not submit without a file", () => {
    upload();

    expect(
      screen.getByRole("button", {
        name: "Upload document",
      }),
    ).toBeDisabled();

    expect(api).not.toHaveBeenCalled();
  });


  it("rejects unsupported file types before uploading", () => {
    upload();

    choose(
      new File(
        ["sample"],
        "invoice.txt",
        {
          type: "text/plain",
        },
      ),
    );

    expect(
      screen.getByRole("alert"),
    ).toHaveTextContent(
      /Only PDF, JPG, JPEG, and PNG/,
    );

    expect(api).not.toHaveBeenCalled();
  });


  it("rejects an empty PDF", () => {
    upload();

    choose(
      new File(
        [],
        "invoice.pdf",
        {
          type: "application/pdf",
        },
      ),
    );

    expect(
      screen.getByRole("alert"),
    ).toHaveTextContent(
      /Choose a non-empty file/,
    );

    expect(api).not.toHaveBeenCalled();
  });


  it("rejects files larger than 10 MB", () => {
    upload();

    choose(
      new File(
        [
          new Uint8Array(
            10 * 1024 * 1024 + 1,
          ),
        ],
        "large.pdf",
        {
          type: "application/pdf",
        },
      ),
    );

    expect(
      screen.getByRole("alert"),
    ).toHaveTextContent(
      /no larger than 10 MB/,
    );

    expect(api).not.toHaveBeenCalled();
  });


  it("uploads the selected document and reports persistent storage", async () => {
    upload();

    choose(validFile());

    fireEvent.click(
      screen.getByRole("button", {
        name: "Upload document",
      }),
    );

    expect(api).toHaveBeenCalledWith(
      "/documents",

      expect.objectContaining({
        method: "POST",
        requiresAuth: true,
        body: expect.any(FormData),
      }),
    );

    expect(
      await screen.findByText(
        "Document stored successfully.",
      ),
    ).toBeInTheDocument();

    expect(
      screen.getByRole("link", {
        name: "View your documents",
      }),
    ).toHaveAttribute(
      "href",
      "/documents",
    );
  });


  it("allows selecting the purchase order document type", async () => {
    upload();

    fireEvent.change(
      screen.getByRole("combobox", {
        name: "Document type",
      }),
      {
        target: {
          value: "PO",
        },
      },
    );

    choose(validFile());

    fireEvent.click(
      screen.getByRole("button", {
        name: "Upload document",
      }),
    );

    await screen.findByText(
      "Document stored successfully.",
    );

    const body =
      api.mock.calls[0][1]?.body as FormData;

    expect(
      body.get("document_type"),
    ).toBe("PO");
  });


  it("clears a selected file without uploading", () => {
    upload();

    choose(validFile());

    fireEvent.click(
      screen.getByRole("button", {
        name: "Remove file",
      }),
    );

    expect(
      screen.getByRole("button", {
        name: "Upload document",
      }),
    ).toBeDisabled();

    expect(api).not.toHaveBeenCalled();
  });


  it("reports storage failures and permits another attempt", async () => {
    api.mockRejectedValueOnce(
      new Error("Database unavailable"),
    );

    upload();

    choose(validFile());

    fireEvent.click(
      screen.getByRole("button", {
        name: "Upload document",
      }),
    );

    expect(
      await screen.findByRole("alert"),
    ).toHaveTextContent(
      "Database unavailable",
    );

    expect(
      screen.getByRole("button", {
        name: "Upload document",
      }),
    ).toBeEnabled();

    fireEvent.click(
      screen.getByRole("button", {
        name: "Upload document",
      }),
    );

    expect(
      await screen.findByText(
        "Document stored successfully.",
      ),
    ).toBeInTheDocument();
  });

});


describe("Live purchase order ledger", () => {

  it("renders persisted purchase order data", async () => {
    ledger();

    expect(
      await screen.findByText("PO-100"),
    ).toBeInTheDocument();

    expect(
      screen.getByText("Example Supplier"),
    ).toBeInTheDocument();

    expect(api).toHaveBeenCalledWith(
      "/orders/ledger",

      expect.objectContaining({
        requiresAuth: true,

        query: {
          q: "",
          currency: undefined,
          page: 1,
          size: 20,
        },
      }),
    );
  });


  it("applies search and currency filters", async () => {
    ledger();

    await screen.findByText("PO-100");

    fireEvent.change(
      screen.getByLabelText(
        "Search orders",
      ),
      {
        target: {
          value: "  PO-100  ",
        },
      },
    );

    fireEvent.change(
      screen.getByLabelText("Currency"),
      {
        target: {
          value: "usd",
        },
      },
    );

    fireEvent.click(
      screen.getByRole("button", {
        name: "Apply filters",
      }),
    );

    await waitFor(() => {
      expect(api).toHaveBeenCalledWith(
        "/orders/ledger",

        expect.objectContaining({
          query: {
            q: "PO-100",
            currency: "USD",
            page: 1,
            size: 20,
          },
        }),
      );
    });
  });


  it("shows an empty result instead of fabricated orders", async () => {
    api.mockResolvedValueOnce({
      items: [],
      page: 1,
      size: 20,
      total: 0,
    });

    ledger();

    expect(
      await screen.findByText(
        "No purchase orders match your search.",
      ),
    ).toBeInTheDocument();

    expect(
      screen.queryByText("PO-100"),
    ).not.toBeInTheDocument();
  });


  it("loads the next page when more records exist", async () => {
    api.mockResolvedValueOnce({
      items: [order],
      page: 1,
      size: 20,
      total: 25,
    });

    ledger();

    await screen.findByText("PO-100");

    fireEvent.click(
      screen.getByRole("button", {
        name: "Next",
      }),
    );

    await waitFor(() => {
      expect(api).toHaveBeenCalledWith(
        "/orders/ledger",

        expect.objectContaining({
          query: expect.objectContaining({
            page: 2,
            size: 20,
          }),
        }),
      );
    });
  });

});


describe("Live financial reporting", () => {

  it("charts approved spend in each currency using the report total", async () => {
    api.mockResolvedValueOnce({
      columns: ["month", "currency", "approved_total", "invoice_count"],
      items: [
        { month: "2026-10", currency: "EGP", approved_total: "1000.00", invoice_count: 3 },
        { month: "2026-10", currency: "USD", approved_total: "50.00", invoice_count: 1 },
      ],
      total: 2,
    });
    render(<LiveReportsPanel />);
    expect(await screen.findByText("1,000.00 EGP")).toBeInTheDocument();
    expect(screen.getByText("50.00 USD")).toBeInTheDocument();
    expect(screen.queryByText("3.00 EGP")).toBeNull();
    expect(screen.getByRole("cell", { name: "3" })).toBeInTheDocument();
  });

  it.each([
    { reportType: "po-matching", metric: "match_rate", value: "0.25", expected: "25%" },
    { reportType: "approval-turnaround", metric: "mean_seconds", value: "10.50", expected: "10.5 seconds" },
    { reportType: "anomalies", metric: "flag_count", value: 4, expected: "4" },
  ])("keeps the correct units in the $reportType chart", async ({ reportType, metric, value, expected }) => {
    const { container } = render(<LiveReportsPanel />);
    await screen.findByText("1000.00");
    api.mockResolvedValueOnce({
      columns: ["currency", metric],
      items: [{ currency: "EGP", [metric]: value }, { currency: "USD", [metric]: null }],
      total: 2,
    });
    fireEvent.change(screen.getByLabelText("Report"), { target: { value: reportType } });
    fireEvent.click(screen.getByRole("button", { name: "Run report" }));
    await waitFor(() => expect(container.querySelector(".dfv-track")).toHaveAttribute("title", expect.stringContaining(`: ${expected}`)));
    expect(container.querySelectorAll(".dfv-track")).toHaveLength(1);
  });

  it("preserves separate currency records", async () => {
    render(<LiveReportsPanel />);

    expect(
      await screen.findByText("1000.00"),
    ).toBeInTheDocument();

    expect(
      screen.getByText("50.00"),
    ).toBeInTheDocument();

    expect(
      screen.getByRole("cell", {
        name: "EGP",
      }),
    ).toBeInTheDocument();

    expect(
      screen.getByRole("cell", {
        name: "USD",
      }),
    ).toBeInTheDocument();
  });


  it("rejects an invalid date range without making another request", async () => {
    render(<LiveReportsPanel />);

    await screen.findByText("1000.00");

    const previousCalls =
      api.mock.calls.length;

    fireEvent.change(
      screen.getByLabelText("From"),
      {
        target: {
          value: "2026-12-01",
        },
      },
    );

    fireEvent.change(
      screen.getByLabelText("To"),
      {
        target: {
          value: "2026-01-01",
        },
      },
    );

    fireEvent.click(
      screen.getByRole("button", {
        name: "Run report",
      }),
    );

    expect(
      screen.getByRole("alert"),
    ).toHaveTextContent(
      "Invalid date range.",
    );

    expect(api.mock.calls).toHaveLength(
      previousCalls,
    );
  });


  it("runs the selected report with its date filters", async () => {
    render(<LiveReportsPanel />);

    await screen.findByText("1000.00");

    fireEvent.change(
      screen.getByLabelText("Report"),
      {
        target: {
          value: "spend-by-supplier",
        },
      },
    );

    fireEvent.change(
      screen.getByLabelText("From"),
      {
        target: {
          value: "2026-01-01",
        },
      },
    );

    fireEvent.change(
      screen.getByLabelText("To"),
      {
        target: {
          value: "2026-12-01",
        },
      },
    );

    fireEvent.click(
      screen.getByRole("button", {
        name: "Run report",
      }),
    );

    await waitFor(() => {
      expect(api).toHaveBeenCalledWith(
        "/reports/spend-by-supplier",

        expect.objectContaining({
          requiresAuth: true,

          query: {
            from: "2026-01-01",
            to: "2026-12-01",
            format: "json",
            page: 1,
            size: 25,
          },
        }),
      );
    });
  });


  it("renders a currency-specific forecast", async () => {
    render(<LiveForecastPanel />);

    fireEvent.click(
      screen.getByRole("button", {
        name: "Calculate forecast",
      }),
    );

    expect(api).toHaveBeenCalledWith(
      "/analytics/forecast",
      {
        requiresAuth: true,

        query: {
          currency: "EGP",
        },
      },
    );

    expect(
      await screen.findByText("110.00"),
    ).toBeInTheDocument();

    expect(
      screen.getByText("90.00"),
    ).toBeInTheDocument();

    expect(
      screen.getByText("130.00"),
    ).toBeInTheDocument();
  });


  it("shows insufficient history without fabricating predictions", async () => {
    api.mockResolvedValueOnce({
      status: "INSUFFICIENT_DATA",

      currency: "EGP",

      explanation: "Not enough historical records.",

      basis: "Posted ledger records",

      history: [],

      forecast: [],
    });

    render(<LiveForecastPanel />);

    fireEvent.click(
      screen.getByRole("button", {
        name: "Calculate forecast",
      }),
    );

    expect(
      await screen.findByText(
        "Insufficient data: Not enough historical records.",
      ),
    ).toBeInTheDocument();

    expect(
      screen.queryByText("110.00"),
    ).not.toBeInTheDocument();
  });


  it("reports forecast failures honestly", async () => {
    api.mockRejectedValueOnce(
      new Error("Forecast unavailable"),
    );

    render(<LiveForecastPanel />);

    fireEvent.click(
      screen.getByRole("button", {
        name: "Calculate forecast",
      }),
    );

    expect(
      await screen.findByRole("alert"),
    ).toHaveTextContent(
      "Forecast unavailable",
    );
  });

});
