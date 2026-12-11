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

import type { UserRole } from "../../types/auth";

import {
  apiRequest,
  ApiClientError,
} from "../../services/api";

import IntelligencePanel from "./IntelligencePanel";

const auth = vi.hoisted(() => ({
  role: "ADMIN" as UserRole,
}));

vi.mock("../../context/AuthContext", () => ({
  useAuth: () => ({
    user: {
      id: "user-1",
      company_id: "company-1",
      role: auth.role,
      is_active: true,
      permissions: auth.role === "EMPLOYEE"
        ? ["documents:view"]
        : [
            "documents:view",
            "documents:approve",
            "analytics:view",
            "flags:resolve",
            "matches:manage",
          ],
    },
  }),
}));

vi.mock(
  "../../services/api",
  async original => ({
    ...await original<
      typeof import("../../services/api")
    >(),
    apiRequest: vi.fn(),
    apiRequestBlob: vi.fn(),
  }),
);

const api = vi.mocked(apiRequest);

const base = "/documents/doc%2F1/intelligence";

const fixture = {
  document_id: "doc/1",
  document_type: "INVOICE",
  status: "REVIEWED",
  archived: false,
  revision: "revision-7",

  risk_score: 85,
  risk_level: "HIGH",

  invoice: {
    number: "INV-100",
    supplier: "Example Supplier",
    date: "2026-12-01",
    currency: "EGP",
    total: "500.00",
  },

  anomalies: [
    {
      id: "anomaly/1",
      code: "A1",
      severity: "HIGH",
      explanation: "Unexpected invoice total.",
      evidence: {
        expected: "400.00",
        actual: "500.00",
      },
      status: "OPEN",
      resolution_note: null,
    },
  ],

  duplicates: [
    {
      id: "duplicate/1",
      document_id: "doc/1",
      matched_document_id: "doc/2",
      matched_file_name: "possible-duplicate.pdf",
      matched_document_status: "REVIEWED",
      matched_number: "INV-100",
      matched_supplier: "Example Supplier",
      matched_date: "2026-12-01",
      matched_currency: "EGP",
      matched_total: "500.00",
      basis: "SAME_SUPPLIER_AND_NUMBER",
      similarity_score: "0.95",
      explanation: {
        number_match: true,
      },
      resolution: "UNRESOLVED",
      resolution_note: null,
    },
  ],

  suggestions: [
    {
      id: "suggestion/1",
      po_document_id: "po/1",
      rank: 1,
      score: "0.92",
      stale: false,
      comparison_exists: false,

      breakdown: {
        po_number: "PO-100",
        po_supplier: "Example Supplier",
        po_currency: "EGP",
        po_total: "1000.00",
        reasons: ["Matching supplier"],
        conflicts: [] as string[],
        anchors: ["supplier"],
        ambiguity_margin: 0.20,
        matching_model_version: "test-model",

        breakdown: {
          supplier: 1,
          amount: 0.9,
        },

        proposed_line_links: [
          {
            invoice_line: 0,

            allocations: [
              {
                po_line: 0,
                quantity: "2",
                similarity: 0.9,
              },
            ],

            unallocated_quantity: "0",
            split: false,
          },
        ],
      },
    },
  ],
};

let data: typeof fixture;

beforeEach(() => {
  auth.role = "ADMIN";

  data = structuredClone(fixture);

  api.mockReset();

  vi.spyOn(
    window,
    "confirm",
  ).mockReturnValue(true);

  api.mockImplementation(
    async (path, options) => {
      if (path === base) {
        return data;
      }

      if (options?.method === "POST") {
        return { ok: true };
      }

      throw new Error(
        `Unexpected request: ${path}`,
      );
    },
  );
});

function setup() {
  return render(
    <MemoryRouter>
      <IntelligencePanel id="doc/1" />
    </MemoryRouter>,
  );
}

async function loaded() {
  await screen.findByText(
    "Stored risk score",
  );
}

function tab(name: string) {
  fireEvent.click(
    screen.getByRole("button", {
      name,
    }),
  );
}

function mutations() {
  return api.mock.calls.filter(
    ([, options]) => options?.method === "POST",
  );
}

function confirmDecision() {
  fireEvent.click(
    screen.getByRole("button", {
      name: "Confirm decision",
    }),
  );
}

function enterNote(note: string) {
  fireEvent.change(
    screen.getByLabelText("Resolution note"),
    {
      target: {
        value: note,
      },
    },
  );
}

describe("Intelligence permissions and evidence", () => {
  it("denies company-wide intelligence to employees", () => {
    auth.role = "EMPLOYEE";

    setup();

    expect(
      screen.getByRole("status"),
    ).toHaveTextContent(
      "Company-wide intelligence review requires",
    );

    expect(api).not.toHaveBeenCalled();
  });

  it.each([
    "OWNER",
    "ADMIN",
    "MANAGER",
  ] as const)(
    "loads authorized intelligence for %s",
    async role => {
      auth.role = role;

      setup();

      await loaded();

      expect(api).toHaveBeenCalledWith(
        base,
        expect.objectContaining({
          requiresAuth: true,
          cache: "no-store",
          signal: expect.any(AbortSignal),
        }),
      );

      expect(
        screen.getByRole("meter", {
          name: "Risk points",
        }),
      ).toHaveAttribute(
        "aria-valuenow",
        "85",
      );

      expect(
        screen.getByText("High-risk document"),
      ).toBeInTheDocument();

      expect(
        screen.getByText(
          "Unexpected invoice total.",
        ),
      ).toBeInTheDocument();
    },
  );

  it("shows empty states for all intelligence categories", async () => {
    data.anomalies = [];
    data.duplicates = [];
    data.suggestions = [];

    setup();

    expect(
      await screen.findByText(
        "No stored anomaly signals.",
      ),
    ).toBeInTheDocument();

    tab("Duplicates");

    expect(
      screen.getByText(
        "No stored duplicate candidates.",
      ),
    ).toBeInTheDocument();

    tab("PO matching");

    expect(
      screen.getByText(
        "No active PO suggestions.",
      ),
    ).toBeInTheDocument();
  });

  it.each(["APPROVED", "REJECTED"])(
    "prevents analysis changes for %s",
    async status => {
      data.status = status;

      setup();

      await loaded();

      expect(
        screen.getByRole("button", {
          name: "Run analysis",
        }),
      ).toBeDisabled();

      expect(
        screen.getByRole("button", {
          name: "Resolve",
        }),
      ).toBeDisabled();

      expect(mutations()).toHaveLength(0);
    },
  );

  it("prevents changes to archived documents", async () => {
    data.archived = true;

    setup();

    await loaded();

    expect(
      screen.getByRole("button", {
        name: "Run analysis",
      }),
    ).toBeDisabled();

    expect(
      screen.getByRole("button", {
        name: "Resolve",
      }),
    ).toBeDisabled();
  });

  it("allows retry after an intelligence loading error", async () => {
    api.mockRejectedValueOnce(
      new Error("Intelligence unavailable"),
    );

    setup();

    expect(
      await screen.findByRole("alert"),
    ).toHaveTextContent(
      "Intelligence unavailable",
    );

    fireEvent.click(
      screen.getByRole("button", {
        name: "Retry",
      }),
    );

    await loaded();
  });
});

describe("Revision-bound intelligence decisions", () => {
  it("does not run analysis when confirmation is cancelled", async () => {
    vi.mocked(window.confirm)
      .mockReturnValue(false);

    setup();

    await loaded();

    fireEvent.click(
      screen.getByRole("button", {
        name: "Run analysis",
      }),
    );

    expect(mutations()).toHaveLength(0);
  });

  it("refreshes saved analysis using the current revision", async () => {
    setup();

    await loaded();

    fireEvent.click(
      screen.getByRole("button", {
        name: "Run analysis",
      }),
    );

    expect(api).toHaveBeenCalledWith(
      `${base}/refresh`,
      {
        method: "POST",
        requiresAuth: true,
        timeoutMs: 120000,
        body: {
          revision: "revision-7",
        },
      },
    );

    expect(
      await screen.findByText(
        /Operation saved/,
      ),
    ).toBeInTheDocument();
  });

  it.each([
    ["Resolve", "RESOLVED"],
    ["Dismiss", "DISMISSED"],
  ])(
    "requires a supporting note before %s",
    async (button, status) => {
      setup();

      await loaded();

      fireEvent.click(
        screen.getByRole("button", {
          name: button,
        }),
      );

      const confirm = screen.getByRole(
        "button",
        {
          name: "Confirm decision",
        },
      );

      expect(confirm).toBeDisabled();

      enterNote("   ");

      expect(confirm).toBeDisabled();

      enterNote(
        "  Verified against original invoice.  ",
      );

      expect(confirm).toBeEnabled();

      fireEvent.click(confirm);

      expect(api).toHaveBeenCalledWith(
        "/anomalies/anomaly%2F1/resolve",
        {
          method: "POST",
          requiresAuth: true,
          timeoutMs: 120000,

          body: {
            revision: "revision-7",
            status,
            note: "Verified against original invoice.",
          },
        },
      );

      await screen.findByText(
        /Operation saved/,
      );
    },
  );

  it("cancels an anomaly decision without modifying records", async () => {
    setup();

    await loaded();

    fireEvent.click(
      screen.getByRole("button", {
        name: "Resolve",
      }),
    );

    enterNote("Temporary reviewer note");

    fireEvent.click(
      screen.getByRole("button", {
        name: "Cancel",
      }),
    );

    expect(
      screen.queryByLabelText(
        "Resolution note",
      ),
    ).not.toBeInTheDocument();

    expect(mutations()).toHaveLength(0);
  });

  it("refreshes data after a revision conflict", async () => {
    setup();

    await loaded();

    fireEvent.click(
      screen.getByRole("button", {
        name: "Resolve",
      }),
    );

    enterNote("Reviewed source evidence");

    api.mockRejectedValueOnce(
      new ApiClientError(
        "Revision changed",
        409,
      ),
    );

    confirmDecision();

    expect(
      await screen.findByRole("alert"),
    ).toHaveTextContent(
      "Document or suggestion changed",
    );

    expect(
      screen.queryByLabelText(
        "Resolution note",
      ),
    ).not.toBeInTheDocument();

    await waitFor(() => {
      expect(
        api.mock.calls.filter(
          ([path]) => path === base,
        ).length,
      ).toBeGreaterThan(1);
    });
  });
});

describe("Duplicate review", () => {
  it("shows duplicate evidence without automatically confirming it", async () => {
    setup();

    await loaded();

    tab("Duplicates");

    expect(
      screen.getByText(
        "possible-duplicate.pdf",
      ),
    ).toBeInTheDocument();

    expect(
      screen.getByRole("meter", {
        name: "Duplicate similarity",
      }),
    ).toHaveAttribute(
      "aria-valuenow",
      "95",
    );

    expect(mutations()).toHaveLength(0);
  });

  it.each([
    ["Confirm duplicate", "CONFIRMED"],
    ["Not a duplicate", "DISMISSED"],
  ])(
    "submits the reviewed duplicate decision %s",
    async (button, resolution) => {
      setup();

      await loaded();

      tab("Duplicates");

      fireEvent.click(
        screen.getByRole("button", {
          name: button,
        }),
      );

      enterNote(
        "Compared both source documents.",
      );

      confirmDecision();

      expect(api).toHaveBeenCalledWith(
        "/duplicate-flags/duplicate%2F1/resolve",
        {
          method: "POST",
          requiresAuth: true,
          timeoutMs: 120000,

          body: {
            resolution,
            note: "Compared both source documents.",
          },
        },
      );

      await screen.findByText(
        /Operation saved/,
      );
    },
  );
});

describe("Purchase order suggestions", () => {
  it("displays matching confidence and source links", async () => {
    setup();

    await loaded();

    tab("PO matching");

    expect(
      screen.getByText("PO-100"),
    ).toBeInTheDocument();

    expect(
      screen.getByRole("meter", {
        name: "Calibrated matching confidence",
      }),
    ).toHaveAttribute(
      "aria-valuenow",
      "92",
    );

    expect(
      screen.getByRole("link", {
        name: "View PO",
      }),
    ).toHaveAttribute(
      "href",
      "/documents/po%2F1",
    );

    expect(
      screen.getByText(
        "These are AI proposals, not financial postings.",
      ),
    ).toBeInTheDocument();
  });

  it("cannot accept a stale suggestion", async () => {
    data.suggestions[0].stale = true;

    setup();

    await loaded();

    tab("PO matching");

    expect(
      screen.getByText(
        "Outdated suggestion. Run analysis again.",
      ),
    ).toBeInTheDocument();

    expect(
      screen.getByRole("button", {
        name: "Accept suggestion",
      }),
    ).toBeDisabled();
  });

  it("cannot accept conflicting matching evidence", async () => {
    data.suggestions[0].breakdown.conflicts = [
      "currency_mismatch",
    ];

    setup();

    await loaded();

    tab("PO matching");

    expect(
      screen.getByText(
        "currency mismatch",
      ),
    ).toBeInTheDocument();

    expect(
      screen.getByRole("button", {
        name: "Accept suggestion",
      }),
    ).toBeDisabled();
  });

  it("requires explicit confirmation before accepting a suggestion", async () => {
    setup();

    await loaded();

    tab("PO matching");

    fireEvent.click(
      screen.getByRole("button", {
        name: "Accept suggestion",
      }),
    );

    const form = screen.getByRole(
      "form",
      {
        name: "Accept purchase order suggestion",
      },
    );

    expect(form).toHaveTextContent(
      "No financial posting will be created.",
    );

    expect(mutations()).toHaveLength(0);

    fireEvent.click(
      within(form).getByRole("button", {
        name: "Confirm decision",
      }),
    );

    expect(api).toHaveBeenCalledWith(
      "/po-suggestions/suggestion%2F1/accept",
      {
        method: "POST",
        requiresAuth: true,
        timeoutMs: 120000,
        body: {
          revision: "revision-7",
        },
      },
    );

    await screen.findByText(
      /Operation saved/,
    );

    expect(
      mutations().some(
        ([path]) => path.includes("/ledger/"),
      ),
    ).toBe(false);
  });

  it("dismisses a suggestion using its encoded identifier", async () => {
    setup();

    await loaded();

    tab("PO matching");

    fireEvent.click(
      screen.getByRole("button", {
        name: "Dismiss",
      }),
    );

    confirmDecision();

    expect(api).toHaveBeenCalledWith(
      "/po-suggestions/suggestion%2F1/dismiss",
      {
        method: "POST",
        requiresAuth: true,
        timeoutMs: 120000,
        body: {
          revision: "revision-7",
        },
      },
    );

    await screen.findByText(
      /Operation saved/,
    );
  });
});