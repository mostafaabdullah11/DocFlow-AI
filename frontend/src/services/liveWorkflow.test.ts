import {
  beforeEach,
  describe,
  expect,
  it,
  vi,
} from "vitest";

import { apiRequest } from "./api";

import {
  fetchStoredDocuments,
  uploadStoredDocument,
} from "./liveDocumentService";

import {
  workflowApi,
} from "./workflowService";

import type {
  EditableData,
} from "./workflowService";


vi.mock("./api", () => ({
  apiRequest: vi.fn(),
}));


const api = vi.mocked(apiRequest);

const id = "doc/123";
const revision = "revision-2";
const path = "/documents/doc%2F123";


const editable: EditableData = {
  number: "INV-100",
  supplier_name: "Example Supplier",
  business_date: "2026-12-01",
  currency: "EGP",
  subtotal: "100.00",
  tax_amount: "14.00",
  discount_amount: "0.00",
  total_amount: "114.00",
  items: [
    {
      description: "Sample item",
      quantity: "2",
      unit_price: "50.00",
      line_total: "100.00",
    },
  ],
};


beforeEach(() => {
  api.mockReset();

  api.mockResolvedValue({});
});


describe("Live document service", () => {

  it("uses authenticated default pagination", async () => {
    await fetchStoredDocuments();

    expect(api).toHaveBeenCalledWith(
      "/documents",
      {
        requiresAuth: true,

        query: {
          page: 1,
          page_size: 5,
          search: "",
          document_type: undefined,
          status: undefined,
        },
      },
    );
  });


  it("normalizes live document filters", async () => {
    await fetchStoredDocuments({
      page: 3,
      pageSize: 20,
      search: "  INV-100  ",
      documentType: "INVOICE",
      status: "APPROVED",
    });

    expect(api).toHaveBeenCalledWith(
      "/documents",
      {
        requiresAuth: true,

        query: {
          page: 3,
          page_size: 20,
          search: "INV-100",
          document_type: "INVOICE",
          status: "APPROVED",
        },
      },
    );
  });


  it("does not submit ALL as a server filter", async () => {
    await fetchStoredDocuments({
      documentType: "ALL",
      status: "ALL",
    });

    expect(api).toHaveBeenCalledWith(
      "/documents",

      expect.objectContaining({
        query: expect.objectContaining({
          document_type: undefined,
          status: undefined,
        }),
      }),
    );
  });


  it.each([
    "INVOICE",
    "PO",
  ] as const)(
    "uploads %s using authenticated multipart data",

    async documentType => {
      const file = new File(
        ["sample"],
        "document.pdf",
        {
          type: "application/pdf",
        },
      );

      await uploadStoredDocument(
        file,
        documentType,
      );

      expect(api).toHaveBeenCalledWith(
        "/documents",

        expect.objectContaining({
          method: "POST",
          requiresAuth: true,
          timeoutMs: 60000,
          body: expect.any(FormData),
        }),
      );

      const body =
        api.mock.calls[0][1]?.body as FormData;

      expect(body.get("file")).toBe(file);

      expect(
        body.get("document_type"),
      ).toBe(documentType);
    },
  );


  it("propagates upload failures", async () => {
    api.mockRejectedValue(
      new Error("Storage unavailable"),
    );

    await expect(
      uploadStoredDocument(
        new File(["sample"], "invoice.pdf"),
        "INVOICE",
      ),
    ).rejects.toThrow("Storage unavailable");
  });

});


describe("Document workflow contracts", () => {

  it("loads status with cancellation support", async () => {
    const controller = new AbortController();

    await workflowApi.status(
      id,
      controller.signal,
    );

    expect(api).toHaveBeenCalledWith(
      `${path}/status`,
      {
        requiresAuth: true,
        signal: controller.signal,
      },
    );
  });


  it.each([
    ["process", "process"],
    ["reprocess", "reprocess"],
  ] as const)(
    "submits authenticated %s",

    async (operation, endpoint) => {
      await workflowApi[operation](id);

      expect(api).toHaveBeenCalledWith(
        `${path}/${endpoint}`,
        {
          method: "POST",
          requiresAuth: true,
          timeoutMs: 60000,
          body: undefined,
        },
      );
    },
  );


  it("preserves manual edit data and revision", async () => {
    await workflowApi.save(
      id,
      revision,
      editable,
      "Verified against original invoice",
    );

    expect(api).toHaveBeenCalledWith(
      `${path}/data`,
      {
        method: "PUT",
        requiresAuth: true,
        timeoutMs: 60000,

        body: {
          revision,
          data: editable,
          note: "Verified against original invoice",
        },
      },
    );
  });


  it.each([
    "review",
    "approve",
  ] as const)(
    "binds %s to the document revision",

    async operation => {
      await workflowApi[operation](
        id,
        revision,
      );

      expect(api).toHaveBeenCalledWith(
        `${path}/${operation}`,
        {
          method: "POST",
          requiresAuth: true,
          timeoutMs: 60000,
          body: { revision },
        },
      );
    },
  );


  it("loads matching candidates with cancellation", async () => {
    const controller = new AbortController();

    await workflowApi.candidates(
      id,
      controller.signal,
    );

    expect(api).toHaveBeenCalledWith(
      `${path}/po-candidates`,
      {
        requiresAuth: true,
        signal: controller.signal,
      },
    );
  });


  it("creates a revision-bound invoice and PO match", async () => {
    await workflowApi.match(
      "invoice-1",
      "po-1",
      revision,
    );

    expect(api).toHaveBeenCalledWith(
      "/matches",
      {
        method: "POST",
        requiresAuth: true,
        timeoutMs: 60000,

        body: {
          invoice_document_id: "invoice-1",
          po_document_id: "po-1",
          revision,
        },
      },
    );
  });


  it("loads saved matching evidence", async () => {
    const controller = new AbortController();

    await workflowApi.matches(
      id,
      controller.signal,
    );

    expect(api).toHaveBeenCalledWith(
      `${path}/matches`,
      {
        requiresAuth: true,
        signal: controller.signal,
      },
    );
  });


  it("removes a match using encoded identifiers and revision", async () => {
    await workflowApi.removeMatch(
      id,
      "match/1",
      revision,
    );

    expect(api).toHaveBeenCalledWith(
      `${path}/matches/match%2F1`,
      {
        method: "DELETE",
        requiresAuth: true,
        body: { revision },
      },
    );
  });


  it("does not swallow revision conflicts", async () => {
    const conflict = Object.assign(
      new Error("Document changed"),
      {
        status: 409,
      },
    );

    api.mockRejectedValue(conflict);

    await expect(
      workflowApi.approve(id, revision),
    ).rejects.toBe(conflict);
  });

});