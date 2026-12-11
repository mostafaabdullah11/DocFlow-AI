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

import { apiRequest } from "../services/api";

import EtaPanel from "./EtaPanel";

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

const connection = {
  id: "eta/account-1",
  account_label: "Authorized ETA account",
  readiness: "SANDBOX",
  disconnected_at: null as string | null,
  last_error_category: null as string | null,
};

const record = {
  id: "record/1",
  official_uuid: "official-uuid-100",
  internal_id: "INV-100",
  issuer_tax_id: "123456789",
  receiver_tax_id: "987654321",
  record_type: "Invoice",
  external_status: "VALID",
  reported_currency: "EGP",
  reported_total: "500.00",
  status_checked_at: "2026-12-01T12:00:00Z",
  canonical_document_id: "doc/100" as string | null,
  local_approval_status: "PENDING_REVIEW" as string | null,
  archived_at: null as string | null,
};

const event = {
  id: "event-1",
  old_status: "SUBMITTED",
  new_status: "VALID",
  observed_at: "2026-12-01T12:00:00Z",
};

let connections: typeof connection[];
let records: typeof record[];
let events: typeof event[];

beforeEach(() => {
  api.mockReset();

  connections = [
    { ...connection },
  ];

  records = [
    { ...record },
  ];

  events = [
    { ...event },
  ];

  api.mockImplementation(
    async (path, options) => {
      switch (path) {
        case "/eta/sync-status":
          return {
            connections,
            last_record_checked_at:
              "2026-12-01T12:00:00Z",
          };

        case "/eta/documents":
          return {
            items: records,
            page: options?.query?.page ?? 1,
            size: 20,
          };

        case "/eta/documents/record%2F1/timeline":
          return {
            items: events,
            page: options?.query?.page ?? 1,
            size: 50,
          };

        case "/eta/connections/eta%2Faccount-1/sync":
          return {
            observed_records: 4,
            status_events: 2,
          };

        default:
          throw new Error(
            `Unexpected request: ${path}`,
          );
      }
    },
  );
});

function setup() {
  return render(
    <MemoryRouter>
      <EtaPanel />
    </MemoryRouter>,
  );
}

function change(label: string, value: string) {
  fireEvent.change(
    screen.getByLabelText(label),
    {
      target: { value },
    },
  );
}

function syncButton() {
  return screen.getByRole("button", {
    name: "Sync ETA records",
  });
}

function syncRequests() {
  return api.mock.calls.filter(
    ([path]) => path.endsWith("/sync"),
  );
}

async function loaded() {
  await screen.findByText("INV-100");

  await screen.findByRole("button", {
    name: "Sync ETA records",
  });
}

describe("ETA read-only evidence", () => {
  it("keeps external status separate from approval and payment", async () => {
    setup();

    const invoice = await screen.findByText(
      "INV-100",
    );

    const article = invoice.closest("article");

    if (!article) {
      throw new Error("ETA record missing");
    }

    const details = within(article);

    expect(
      details.getByText("VALID"),
    ).toBeInTheDocument();

    expect(article).toHaveTextContent(
      "Local approval: PENDING_REVIEW",
    );

    expect(article).toHaveTextContent(
      "Payment: not established by ETA.",
    );

    expect(article).toHaveTextContent(
      "500.00 EGP",
    );

    expect(
      details.getByRole("link", {
        name: "Open linked internal document",
      }),
    ).toHaveAttribute(
      "href",
      "/documents/doc%2F100",
    );

    expect(
      screen.queryByRole("button", {
        name: /Cancel invoice|Issue invoice|Pay invoice/,
      }),
    ).not.toBeInTheDocument();

    expect(syncRequests()).toHaveLength(0);
  });

  it("reports pending external access when there is no account", async () => {
    connections = [];

    setup();

    expect(
      await screen.findByText(
        /EXTERNAL_ACCESS_PENDING/,
      ),
    ).toBeInTheDocument();

    expect(
      screen.queryByRole("button", {
        name: "Sync ETA records",
      }),
    ).not.toBeInTheDocument();
  });

  it("does not offer disconnected accounts", async () => {
    connections = [
      {
        ...connection,
        disconnected_at: "2026-12-01T00:00:00Z",
      },
    ];

    setup();

    expect(
      await screen.findByText(
        /EXTERNAL_ACCESS_PENDING/,
      ),
    ).toBeInTheDocument();

    expect(
      screen.queryByLabelText("ETA account"),
    ).not.toBeInTheDocument();
  });

  it("requires human review for unlinked records", async () => {
    records[0].canonical_document_id = null;
    records[0].local_approval_status = null;

    setup();

    expect(
      await screen.findByText(
        "Canonical linkage requires human review.",
      ),
    ).toBeInTheDocument();

    expect(
      screen.queryByRole("link", {
        name: "Open linked internal document",
      }),
    ).not.toBeInTheDocument();
  });

  it("shows an honest empty state", async () => {
    records = [];

    setup();

    expect(
      await screen.findByText(
        "No stored ETA records match these filters.",
      ),
    ).toBeInTheDocument();

    expect(
      screen.getByRole("button", {
        name: "Next ETA page",
      }),
    ).toBeDisabled();

    expect(
      screen.getByRole("button", {
        name: "Previous ETA page",
      }),
    ).toBeDisabled();
  });
});

describe("ETA synchronization", () => {
  it.each([
    ["2026-12-10", "2026-12-01"],
    ["2026-01-01", "2026-03-01"],
  ])(
    "rejects invalid date range %s to %s",
    async (from, to) => {
      setup();

      await loaded();

      change("From UTC", from);
      change("To UTC", to);

      fireEvent.click(syncButton());

      expect(
        screen.getByText(
          "Choose a UTC date range of at most 30 days.",
        ),
      ).toBeInTheDocument();

      expect(syncRequests()).toHaveLength(0);
    },
  );

  it("synchronizes the selected UTC dates and direction", async () => {
    setup();

    await loaded();

    change("From UTC", "2026-12-01");
    change("To UTC", "2026-12-05");
    change("Sync direction", "Sent");

    fireEvent.click(syncButton());

    expect(api).toHaveBeenCalledWith(
      "/eta/connections/eta%2Faccount-1/sync",
      {
        method: "POST",
        requiresAuth: true,
        timeoutMs: 120000,
        body: {
          start: "2026-12-01T00:00:00.000Z",
          end: "2026-12-05T23:59:59.000Z",
          direction: "Sent",
        },
      },
    );

    expect(
      await screen.findByText(
        /Read-only sync completed: 4 observed records, 2 status changes/,
      ),
    ).toBeInTheDocument();

    await waitFor(() => {
      expect(
        api.mock.calls.filter(
          ([path]) =>
            path === "/eta/sync-status",
        ).length,
      ).toBeGreaterThan(1);

      expect(
        api.mock.calls.filter(
          ([path]) =>
            path === "/eta/documents",
        ).length,
      ).toBeGreaterThan(1);
    });
  });

  it("reports synchronization failure without claiming success", async () => {
    setup();

    await loaded();

    api.mockRejectedValueOnce(
      new Error("Provider unavailable"),
    );

    fireEvent.click(syncButton());

    expect(
      await screen.findByText(
        "Provider unavailable",
      ),
    ).toBeInTheDocument();

    expect(
      screen.queryByText(
        /Read-only sync completed/,
      ),
    ).not.toBeInTheDocument();

    expect(syncButton()).toBeEnabled();
  });
});

describe("ETA filters and status timeline", () => {
  it("requires a tax ID for a direction-specific filter", async () => {
    setup();

    await loaded();

    change(
      "Document direction",
      "Received",
    );

    const input = screen.getByLabelText(
      "Tax ID for direction filter",
    );

    expect(input).toBeRequired();

    const previousCalls = api.mock.calls.length;

    const button = screen.getByRole(
      "button",
      {
        name: "Apply ETA filters",
      },
    );

    const form = button.closest("form");

    if (!form) {
      throw new Error("ETA filter form missing");
    }

    fireEvent.submit(form);

    expect(api.mock.calls).toHaveLength(
      previousCalls,
    );
  });

  it("sends document filters to the authenticated endpoint", async () => {
    setup();

    await loaded();

    change(
      "UUID or internal ID",
      "INV-100",
    );

    change(
      "External status",
      "VALID",
    );

    change(
      "Document direction",
      "Received",
    );

    change(
      "Tax ID for direction filter",
      "987654321",
    );

    fireEvent.click(
      screen.getByRole("button", {
        name: "Apply ETA filters",
      }),
    );

    await waitFor(() => {
      expect(api).toHaveBeenCalledWith(
        "/eta/documents",
        expect.objectContaining({
          requiresAuth: true,

          query: {
            page: 1,
            size: 20,
            status: "VALID",
            direction: "Received",
            tax_id: "987654321",
            q: "INV-100",
          },
        }),
      );
    });
  });

  it("loads the recorded status timeline", async () => {
    setup();

    await loaded();

    fireEvent.click(
      screen.getByRole("button", {
        name: "View status history",
      }),
    );

    expect(
      await screen.findByRole("heading", {
        name: "Status history: official-uuid-100",
      }),
    ).toBeInTheDocument();

    expect(
      await screen.findByText(
        /SUBMITTED → VALID/,
      ),
    ).toBeInTheDocument();

    expect(api).toHaveBeenCalledWith(
      "/eta/documents/record%2F1/timeline",
      expect.objectContaining({
        requiresAuth: true,

        query: {
          page: 1,
          size: 50,
        },
      }),
    );

    expect(
      screen.getByRole("button", {
        name: "Next history",
      }),
    ).toBeDisabled();
  });

  it("supports retry when the status timeline fails", async () => {
    setup();

    await loaded();

    api.mockRejectedValueOnce(
      new Error("History unavailable"),
    );

    fireEvent.click(
      screen.getByRole("button", {
        name: "View status history",
      }),
    );

    expect(
      await screen.findByRole("alert"),
    ).toHaveTextContent(
      "History unavailable",
    );

    fireEvent.click(
      screen.getByRole("button", {
        name: "Retry history",
      }),
    );

    expect(
      await screen.findByText(
        /SUBMITTED → VALID/,
      ),
    ).toBeInTheDocument();
  });

  it("shows when there are no recorded status changes", async () => {
    events = [];

    setup();

    await loaded();

    fireEvent.click(
      screen.getByRole("button", {
        name: "View status history",
      }),
    );

    expect(
      await screen.findByText(
        "No recorded status changes.",
      ),
    ).toBeInTheDocument();
  });

  it("requests the next page of stored ETA records", async () => {
    records = Array.from(
      { length: 20 },
      (_, index) => ({
        ...record,
        id: `record-${index}`,
        internal_id: `Invoice-${index}`,
        official_uuid: `uuid-${index}`,
      }),
    );

    setup();

    await screen.findByText("Invoice-0");

    fireEvent.click(
      screen.getByRole("button", {
        name: "Next ETA page",
      }),
    );

    await waitFor(() => {
      expect(api).toHaveBeenCalledWith(
        "/eta/documents",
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