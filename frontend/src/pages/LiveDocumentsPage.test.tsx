import {
  act,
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

import type { ReactNode } from "react";

import type {
  DocumentRecord,
  DocumentListResponse,
} from "../types/documents";

import {
  fetchStoredDocuments,
} from "../services/liveDocumentService";

import LiveDocumentsPage from "./LiveDocumentsPage";

vi.mock("../services/liveDocumentService", () => ({
  fetchStoredDocuments: vi.fn(),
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

const fetchDocuments = vi.mocked(
  fetchStoredDocuments,
);

const invoice: DocumentRecord = {
  document_id: "document-1",
  company_id: "company-1",
  uploaded_by: "user-1",
  document_type: "INVOICE",
  status: "PENDING_REVIEW",
  file_name: "invoice-100.pdf",
  content_type: "application/pdf",
  file_size: 2048,
  created_at: "2026-12-01T12:00:00Z",
  updated_at: "2026-12-01T12:00:00Z",
  extraction: null,
};

const purchaseOrder: DocumentRecord = {
  ...invoice,
  document_id: "document-2",
  document_type: "PO",
  status: "APPROVED",
  file_name: "purchase-order-100.pdf",
  file_size: 2097152,
  created_at: "invalid-date",
};

function response(
  items: DocumentRecord[],
  total = items.length,
  page = 1,
): DocumentListResponse {
  return {
    items,
    total,
    page,
    page_size: 5,
  };
}

function deferred<T>() {
  let resolve!: (value: T) => void;

  const promise = new Promise<T>(done => {
    resolve = done;
  });

  return { promise, resolve };
}

beforeEach(() => {
  fetchDocuments.mockReset();

  fetchDocuments.mockResolvedValue(
    response([
      invoice,
      purchaseOrder,
    ]),
  );
});

function setup() {
  return render(
    <MemoryRouter>
      <LiveDocumentsPage />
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

describe("PostgreSQL-backed documents page", () => {
  it("renders stored records with correct types and sizes", async () => {
    setup();

    expect(
      await screen.findByText(
        "invoice-100.pdf",
      ),
    ).toBeInTheDocument();

    const table = within(
      screen.getByRole("table", {
        name: "Documents table",
      }),
    );

    expect(
      table.getByText(
        "purchase-order-100.pdf",
      ),
    ).toBeInTheDocument();

    expect(
      table.getByText("Invoice"),
    ).toBeInTheDocument();

    expect(
      table.getByText("Purchase Order"),
    ).toBeInTheDocument();

    expect(
      table.getByText("Pending review"),
    ).toBeInTheDocument();

    expect(
      table.getByText("Approved"),
    ).toBeInTheDocument();

    expect(
      table.getByText("2.0 KB"),
    ).toBeInTheDocument();

    expect(
      table.getByText("2.00 MB"),
    ).toBeInTheDocument();

    expect(
      table.getByText("Unknown"),
    ).toBeInTheDocument();

    expect(
      fetchDocuments,
    ).toHaveBeenCalledWith({
      search: "",
      documentType: "ALL",
      status: "ALL",
      page: 1,
      pageSize: 5,
    });
  });

  it("provides the correct upload route", async () => {
    setup();

    await screen.findByText(
      "invoice-100.pdf",
    );

    expect(
      screen.getByRole("link", {
        name: "Upload Document",
      }),
    ).toHaveAttribute(
      "href",
      "/upload",
    );
  });

  it("displays a loading state while requesting documents", async () => {
    const pending =
      deferred<DocumentListResponse>();

    fetchDocuments.mockReturnValueOnce(
      pending.promise,
    );

    setup();

    expect(
      screen.getByRole("status"),
    ).toHaveTextContent(
      "Loading documents...",
    );

    expect(
      screen.queryByRole("table"),
    ).not.toBeInTheDocument();

    await act(async () => {
      pending.resolve(
        response([invoice]),
      );
    });

    expect(
      await screen.findByText(
        invoice.file_name,
      ),
    ).toBeInTheDocument();
  });

  it("combines filename, type and status filters", async () => {
    setup();

    await screen.findByText(
      invoice.file_name,
    );

    change(
      "Search documents",
      "purchase-order",
    );

    change(
      "Filter by document type",
      "PO",
    );

    fetchDocuments.mockResolvedValue(
      response([purchaseOrder]),
    );

    change(
      "Filter by document status",
      "APPROVED",
    );

    await waitFor(() => {
      expect(
        fetchDocuments,
      ).toHaveBeenLastCalledWith({
        search: "purchase-order",
        documentType: "PO",
        status: "APPROVED",
        page: 1,
        pageSize: 5,
      });
    });

    await waitFor(() => {
      expect(
        screen.getByText(
          purchaseOrder.file_name,
        ),
      ).toBeInTheDocument();

      expect(
        screen.queryByText(
          invoice.file_name,
        ),
      ).not.toBeInTheDocument();
    });
  });

  it("navigates between pages and resets pagination after filtering", async () => {
    fetchDocuments.mockImplementation(
      async filters =>
        response(
          [invoice],
          12,
          filters?.page ?? 1,
        ),
    );

    setup();

    await screen.findByText(
      invoice.file_name,
    );

    expect(
      screen.getByRole("button", {
        name: "Previous",
      }),
    ).toBeDisabled();

    fireEvent.click(
      screen.getByRole("button", {
        name: "Next",
      }),
    );

    expect(
      await screen.findByText(
        "Page 2 of 3",
      ),
    ).toBeInTheDocument();

    expect(
      fetchDocuments,
    ).toHaveBeenLastCalledWith(
      expect.objectContaining({
        page: 2,
        pageSize: 5,
      }),
    );

    fireEvent.click(
      screen.getByRole("button", {
        name: "Previous",
      }),
    );

    await screen.findByText(
      "Page 1 of 3",
    );

    fireEvent.click(
      screen.getByRole("button", {
        name: "Next",
      }),
    );

    await screen.findByText(
      "Page 2 of 3",
    );

    change(
      "Search documents",
      "invoice",
    );

    await waitFor(() => {
      expect(
        fetchDocuments,
      ).toHaveBeenLastCalledWith(
        expect.objectContaining({
          page: 1,
          search: "invoice",
        }),
      );
    });

    expect(
      await screen.findByText(
        "Page 1 of 3",
      ),
    ).toBeInTheDocument();
  });

  it("resets every filter to its original value", async () => {
    setup();

    await screen.findByText(
      invoice.file_name,
    );

    change(
      "Search documents",
      "invoice",
    );

    change(
      "Filter by document type",
      "INVOICE",
    );

    change(
      "Filter by document status",
      "PENDING_REVIEW",
    );

    fireEvent.click(
      screen.getByRole("button", {
        name: "Reset",
      }),
    );

    expect(
      screen.getByLabelText(
        "Search documents",
      ),
    ).toHaveValue("");

    expect(
      screen.getByLabelText(
        "Filter by document type",
      ),
    ).toHaveValue("ALL");

    expect(
      screen.getByLabelText(
        "Filter by document status",
      ),
    ).toHaveValue("ALL");

    await waitFor(() => {
      expect(
        fetchDocuments,
      ).toHaveBeenLastCalledWith({
        search: "",
        documentType: "ALL",
        status: "ALL",
        page: 1,
        pageSize: 5,
      });
    });
  });

  it("shows an empty state without inventing documents", async () => {
    fetchDocuments.mockResolvedValue(
      response([]),
    );

    setup();

    expect(
      await screen.findByText(
        "No documents match your filters.",
      ),
    ).toBeInTheDocument();

    expect(
      screen.getByText(
        "Page 1 of 1",
      ),
    ).toBeInTheDocument();

    expect(
      screen.getByRole("button", {
        name: "Next",
      }),
    ).toBeDisabled();

    expect(
      screen.getByRole("button", {
        name: "Previous",
      }),
    ).toBeDisabled();

    expect(
      screen.queryByText(
        invoice.file_name,
      ),
    ).not.toBeInTheDocument();
  });

  it("reports server failure without showing stale documents", async () => {
    setup();

    await screen.findByText(
      invoice.file_name,
    );

    fetchDocuments.mockRejectedValueOnce(
      new Error("Database unavailable"),
    );

    change(
      "Search documents",
      "new search",
    );

    expect(
      await screen.findByRole("alert"),
    ).toHaveTextContent(
      "Database unavailable",
    );

    expect(
      screen.queryByRole("table"),
    ).not.toBeInTheDocument();

    fetchDocuments.mockResolvedValue(
      response([purchaseOrder]),
    );

    fireEvent.click(
      screen.getByRole("button", {
        name: "Reset",
      }),
    );

    expect(
      await screen.findByText(
        purchaseOrder.file_name,
      ),
    ).toBeInTheDocument();

    expect(
      screen.queryByRole("alert"),
    ).not.toBeInTheDocument();
  });

  it("handles non-Error rejection safely", async () => {
    fetchDocuments.mockRejectedValueOnce(
      "Unexpected response",
    );

    setup();

    expect(
      await screen.findByRole("alert"),
    ).toHaveTextContent(
      "Loading failed.",
    );
  });

  it("ignores older search results that arrive after newer ones", async () => {
    const oldRequest =
      deferred<DocumentListResponse>();

    const newRequest =
      deferred<DocumentListResponse>();

    fetchDocuments
      .mockReturnValueOnce(
        oldRequest.promise,
      )
      .mockReturnValueOnce(
        newRequest.promise,
      );

    setup();

    change(
      "Search documents",
      "purchase-order",
    );

    await act(async () => {
      newRequest.resolve(
        response([purchaseOrder]),
      );
    });

    expect(
      await screen.findByText(
        purchaseOrder.file_name,
      ),
    ).toBeInTheDocument();

    await act(async () => {
      oldRequest.resolve(
        response([invoice]),
      );
    });

    expect(
      screen.getByText(
        purchaseOrder.file_name,
      ),
    ).toBeInTheDocument();

    expect(
      screen.queryByText(
        invoice.file_name,
      ),
    ).not.toBeInTheDocument();
  });
});