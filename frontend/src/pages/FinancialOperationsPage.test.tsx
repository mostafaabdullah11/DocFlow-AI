import type { ReactNode } from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import FinancialOperationsPage from "./FinancialOperationsPage";
import { apiRequest } from "../services/api";

const auth = vi.hoisted(() => ({ isAdmin: true }));

vi.mock("../context/AuthContext", () => ({
  useAuth: () => auth,
}));

vi.mock("../components/layout/AriesWorkspace", () => ({
  default: ({
    children,
    action,
  }: {
    children: ReactNode;
    action: ReactNode;
  }) => (
    <main>
      {action}
      {children}
    </main>
  ),
}));

vi.mock("../services/api", async (importOriginal) => ({
  ...await importOriginal<typeof import("../services/api")>(),
  apiRequest: vi.fn(),
}));

const api = vi.mocked(apiRequest);

const doc = {
  id: "doc-1",
  name: "invoice.png",
  number: "INV-1",
  supplier: "Supplier",
  amount: "110",
  currency: "EGP",
  status: "PENDING_REVIEW",
  archived: false,
  revision: "a".repeat(64),
  can_review: true,
  can_approve: false,
  denial: "NOT_REVIEWED",
  required_steps: 1,
  completed_steps: 0,
  validation_errors: 0,
  low_confidence: 0,
  duplicates: [],
  comments: [],
  timeline: [],
};

const note = {
  id: "note-1",
  document_id: doc.id,
  title: "Document ready",
  code: "N3",
  read: false,
  at: "2026-12-08T00:00:00Z",
};

const snapshot = {
  mode: "MEMORY",
  documents: [doc],
  notifications: [note],
  financial: null,
};

const show = () =>
  render(
    <MemoryRouter>
      <FinancialOperationsPage />
    </MemoryRouter>,
  );

beforeEach(() => {
  auth.isAdmin = true;
  api.mockReset();
  api.mockResolvedValue(snapshot);
});

describe("Financial Operations", () => {
  it("loads authenticated operations and hides financial tabs from employees", async () => {
    auth.isAdmin = false;

    show();

    expect(
      await screen.findByRole("button", { name: doc.name }),
    ).toBeEnabled();

    expect(api).toHaveBeenCalledWith(
      "/operations",
      expect.objectContaining({
        requiresAuth: true,
        method: "GET",
      }),
    );

    expect(
      screen.queryByRole("button", { name: "Matching" }),
    ).not.toBeInTheDocument();

    expect(
      screen.queryByRole("button", { name: "Analytics" }),
    ).not.toBeInTheDocument();
  });

  it("sends the current revision for review and blocks repeat clicks", async () => {
    let complete!: (value: unknown) => void;

    api.mockImplementation((path) =>
      path === "/operations"
        ? Promise.resolve(snapshot)
        : new Promise(resolve => {
            complete = resolve;
          }),
    );

    show();

    fireEvent.click(
      await screen.findByRole("button", { name: doc.name }),
    );

    const button = screen.getByRole("button", {
      name: "Mark reviewed",
    });

    expect(
      screen.getByRole("button", { name: "Approve" }),
    ).toBeDisabled();

    fireEvent.click(button);

    expect(button).toBeDisabled();

    fireEvent.click(button);

    expect(
      api.mock.calls.filter(([path]) =>
        path.endsWith("/actions"),
      ),
    ).toHaveLength(1);

    expect(api).toHaveBeenCalledWith(
      "/operations/documents/doc-1/actions",
      expect.objectContaining({
        method: "POST",
        body: {
          action: "review",
          revision: doc.revision,
          reason: "",
        },
      }),
    );

    complete({});

    expect(
      await screen.findByText("Operation completed."),
    ).toBeInTheDocument();
  });

  it("opens a notification and marks it read through the API", async () => {
    show();

    await screen.findByRole("button", {
      name: doc.name,
    });

    fireEvent.click(
      screen.getByRole("button", {
        name: "Notifications (1)",
      }),
    );

    expect(
      screen.getByText(note.title),
    ).toBeInTheDocument();

    fireEvent.click(
      screen.getByRole("button", { name: "Mark read" }),
    );

    await waitFor(() =>
      expect(api).toHaveBeenCalledWith(
        "/operations/notifications/note-1/read",
        expect.objectContaining({
          method: "POST",
          requiresAuth: true,
        }),
      ),
    );

    expect(
      await screen.findByText("Operation completed."),
    ).toBeInTheDocument();
  });

  it("loads the synthetic ledger only after an explicit request", async () => {
    const financial = {
      orders: [
        {
          id: "PO-001",
          number: "PO-001",
          quantity: "50",
          gross: "500000",
          supplier: "Demo",
          currency: "EGP",
          kind: "PO",
          uom: "EA",
          invoiced: "350000",
          remaining: "150000",
          invoiced_quantity: "35",
          remaining_quantity: "15",
          progress: "70",
          invoicing_status: "PARTIALLY_INVOICED",
          execution_status: "NOT_VERIFIED",
          payment_status: "NOT_VERIFIED",
          document_status: "FIXTURE",
          provenance: [],
        },
      ],

      invoices: [],
      events: [],

      analytics: {
        EGP: {
          total: "500000",
          invoiced: "350000",
          remaining: "150000",
        },
      },
    };

    show();

    await screen.findByRole("button", {
      name: doc.name,
    });

    expect(
      api.mock.calls.some(([path]) =>
        path.endsWith("/fixtures"),
      ),
    ).toBe(false);

    fireEvent.click(
      screen.getByRole("button", {
        name: "Orders",
      }),
    );

    api.mockResolvedValue({
      ...snapshot,
      financial,
    });

    fireEvent.click(
      screen.getByRole("button", {
        name: "Load financial test scenario",
      }),
    );

    expect(
      await screen.findByText("150,000"),
    ).toBeInTheDocument();

    expect(api).toHaveBeenCalledWith(
      "/operations/financial/fixtures",
      expect.objectContaining({
        method: "POST",
        requiresAuth: true,
      }),
    );
  });

  it("reports a load failure rather than displaying an empty success screen", async () => {
    api.mockRejectedValue(
      new Error("Backend unavailable."),
    );

    show();

    expect(
      await screen.findByRole("alert"),
    ).toHaveTextContent("Backend unavailable.");

    expect(
      screen.queryByRole("button", {
        name: doc.name,
      }),
    ).not.toBeInTheDocument();
  });

  it("hides review and approve actions once a document is approved while retaining comments", async () => {
    api.mockResolvedValue({
      ...snapshot,
      documents: [
        {
          ...doc,
          status: "APPROVED",
          can_review: false,
          can_approve: false,
          denial: "APPROVAL_COMPLETE",
          completed_steps: 1,
        },
      ],
    });

    show();

    fireEvent.click(
      await screen.findByRole("button", { name: doc.name }),
    );

    expect(
      screen.queryByRole("button", { name: "Approve" }),
    ).not.toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "Mark reviewed" }),
    ).not.toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "Reject" }),
    ).not.toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Add comment" }),
    ).toBeInTheDocument();
  });
});