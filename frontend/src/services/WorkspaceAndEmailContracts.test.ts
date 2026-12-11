import {
  beforeEach,
  describe,
  expect,
  it,
  vi,
} from "vitest";

import {
  api,
  apiRequest,
  apiRequestBlob,
} from "./api";

import {
  workspaceApi,
  resolveWorkspaceMode,
  errorMessage,
  sizeLabel,
  dateLabel,
} from "./workspaceService";

import {
  canManageEmail,
  EMAIL_PAGE_SIZE,
  emailService,
  groupEmailThreads,
} from "./emailService";

import type { EmailMessage } from "../types/email";

vi.mock("./api", () => ({
  apiRequest: vi.fn(),
  apiRequestBlob: vi.fn(),

  api: {
    get: vi.fn(),
    post: vi.fn(),
  },
}));

const request = vi.mocked(apiRequest);
const blobRequest = vi.mocked(apiRequestBlob);

const get = vi.mocked(api.get);
const post = vi.mocked(api.post);

const signal = new AbortController().signal;

const documentId = "doc/100";
const documentPath = "/documents/doc%2F100";

beforeEach(() => {
  vi.resetAllMocks();

  request.mockResolvedValue({});

  blobRequest.mockResolvedValue(
    new Blob(["sample"], {
      type: "application/pdf",
    }),
  );

  get.mockResolvedValue([]);
  post.mockResolvedValue({});
});

describe("Workspace configuration", () => {
  it.each([
    ["demo", true, "live"],
    ["local", true, "live"],
    ["invalid", true, "live"],
    [undefined, true, "live"],
    ["demo", false, "demo"],
    ["local", false, "local"],
    ["live", false, "live"],
    ["invalid", false, "demo"],
    [undefined, false, "demo"],
  ] as const)(
    "resolves configured mode %s, production %s",
    (configured, production, expected) => {
      expect(
        resolveWorkspaceMode(
          configured,
          production,
        ),
      ).toBe(expected);
    },
  );

  it.each([
    [0, "0 B"],
    [1023, "1023 B"],
    [1024, "1.0 KB"],
    [2048, "2.0 KB"],
    [1048576, "1.00 MB"],
    [2097152, "2.00 MB"],
  ])(
    "formats stored file size %s",
    (size, expected) => {
      expect(sizeLabel(size)).toBe(expected);
    },
  );

  it("handles unavailable dates safely", () => {
    expect(
      dateLabel("invalid-date"),
    ).toBe("—");
  });

  it("formats valid stored dates", () => {
    const date = new Date(
      2026, 11, 1, 12,
    );

    expect(
      dateLabel(date.toISOString()),
    ).toBe(
      date.toLocaleDateString("en-US"),
    );
  });

  it("preserves useful API error messages", () => {
    expect(
      errorMessage(
        new Error("Document unavailable"),
      ),
    ).toBe("Document unavailable");
  });

  it("provides a safe fallback for unexpected errors", () => {
    expect(
      errorMessage(null),
    ).toBe(
      "The request could not be completed.",
    );
  });

  it("reports cancelled or timed-out requests", () => {
    const error = new Error("Aborted");

    error.name = "AbortError";

    expect(errorMessage(error)).toBe(
      "The request timed out or was cancelled.",
    );
  });
});

describe("Authenticated workspace service", () => {
  it("uploads multipart documents with the correct document type", async () => {
    const file = new File(
      ["sample"],
      "invoice.pdf",
      {
        type: "application/pdf",
      },
    );

    await workspaceApi.upload(
      file,
      "INVOICE",
    );

    expect(request).toHaveBeenCalledWith(
      "/documents",
      {
        method: "POST",
        requiresAuth: true,
        timeoutMs: 60000,
        body: expect.any(FormData),
      },
    );

    const body =
      request.mock.calls[0][1]?.body as FormData;

    expect(body.get("file")).toBe(file);

    expect(
      body.get("document_type"),
    ).toBe("INVOICE");
  });

  it("preserves list filters and cancellation", async () => {
    await workspaceApi.list(
      {
        page: 2,
        page_size: 10,
        search: "INV-100",
        document_type: "INVOICE",
        status: "APPROVED",
        date_from: "2026-01-01",
        date_to: "2026-12-01",
      },
      signal,
    );

    expect(request).toHaveBeenCalledWith(
      "/documents",
      {
        requiresAuth: true,
        signal,
        query: {
          page: 2,
          page_size: 10,
          search: "INV-100",
          document_type: "INVOICE",
          status: "APPROVED",
          date_from: "2026-01-01",
          date_to: "2026-12-01",
          bucket: undefined,
        },
      },
    );
  });

  it("provides default list pagination", async () => {
    await workspaceApi.list();

    expect(request).toHaveBeenCalledWith(
      "/documents",
      expect.objectContaining({
        requiresAuth: true,

        query: expect.objectContaining({
          page: 1,
          page_size: 5,
        }),
      }),
    );
  });

  it("loads document and OCR evidence using encoded IDs", async () => {
    await workspaceApi.get(
      documentId,
      signal,
    );

    await workspaceApi.ocrText(
      documentId,
      signal,
    );

    expect(request).toHaveBeenCalledWith(
      documentPath,
      {
        requiresAuth: true,
        signal,
      },
    );

    expect(request).toHaveBeenCalledWith(
      `${documentPath}/ocr-text`,
      {
        requiresAuth: true,
        signal,
        cache: "no-store",
      },
    );
  });

  it("downloads previews and originals without caching sensitive files", async () => {
    await workspaceApi.preview(
      documentId,
      3,
      signal,
    );

    await workspaceApi.original(
      documentId,
    );

    expect(blobRequest).toHaveBeenCalledWith(
      `${documentPath}/preview/3`,
      {
        requiresAuth: true,
        signal,
        timeoutMs: 60000,
        cache: "no-store",
      },
    );

    expect(blobRequest).toHaveBeenCalledWith(
      `${documentPath}/file`,
      {
        requiresAuth: true,
        timeoutMs: 60000,
        cache: "no-store",
      },
    );
  });

  it("loads and refreshes validation checks", async () => {
    await workspaceApi.checks(
      documentId,
      signal,
    );

    await workspaceApi.refreshChecks(
      documentId,
    );

    expect(request).toHaveBeenCalledWith(
      `${documentPath}/checks`,
      {
        requiresAuth: true,
        signal,
      },
    );

    expect(request).toHaveBeenCalledWith(
      `${documentPath}/checks/refresh`,
      {
        method: "POST",
        requiresAuth: true,
        timeoutMs: 60000,
      },
    );
  });

  it("sends explicit reviewer notes when acknowledging issues", async () => {
    await workspaceApi.acknowledge(
      "issue/1",
      "Verified original evidence",
    );

    expect(request).toHaveBeenCalledWith(
      "/issues/issue%2F1/acknowledge",
      {
        method: "POST",
        requiresAuth: true,
        body: {
          note: "Verified original evidence",
        },
      },
    );
  });

  it.each([
    "CONFIRMED",
    "DISMISSED",
  ] as const)(
    "submits explicit duplicate resolution %s",
    async resolution => {
      await workspaceApi.resolve(
        "duplicate/1",
        resolution,
        "Compared source documents",
      );

      expect(request).toHaveBeenCalledWith(
        "/duplicate-flags/duplicate%2F1/resolve",
        {
          method: "POST",
          requiresAuth: true,
          body: {
            resolution,
            note: "Compared source documents",
          },
        },
      );
    },
  );

  it("loads real dashboard data through the API", async () => {
    await workspaceApi.dashboard(signal);

    expect(request).toHaveBeenCalledWith(
      "/dashboard",
      {
        requiresAuth: true,
        signal,
      },
    );
  });

  it("requests development fixtures only through the explicit endpoint", async () => {
    await workspaceApi.seed();

    expect(request).toHaveBeenCalledWith(
      "/dev/fixtures",
      {
        method: "POST",
        requiresAuth: true,
      },
    );
  });

  it("exports with the requested financial filters", async () => {
    const filters = {
      format: "xlsx" as const,
      date_from: "2026-01-01",
      date_to: "2026-12-01",
      supplier: "Example Supplier",
    };

    await workspaceApi.export(filters);

    expect(blobRequest).toHaveBeenCalledWith(
      "/exports",
      {
        method: "POST",
        requiresAuth: true,
        timeoutMs: 60000,
        cache: "no-store",
        body: filters,
      },
    );
  });

  it("propagates document loading failures", async () => {
    request.mockRejectedValueOnce(
      new Error("Access denied"),
    );

    await expect(
      workspaceApi.get(documentId),
    ).rejects.toThrow(
      "Access denied",
    );
  });
});

describe("Email service permissions and contracts", () => {
  it.each([
    ["OWNER", true],
    ["ADMIN", true],
    ["MANAGER", false],
    ["EMPLOYEE", false],
    [null, false],
    ["UNKNOWN", false],
  ] as const)(
    "checks email-management role %s",
    (role, allowed) => {
      expect(
        canManageEmail(role),
      ).toBe(allowed);
    },
  );

  it.each([
    "GMAIL",
    "MICROSOFT365",
    "IMAP",
  ] as const)(
    "connects %s with explicit consent",
    async provider => {
      await emailService.connect(
        provider,
        "Business email",
      );

      expect(post).toHaveBeenCalledWith(
        "/email/connections",
        {
          provider,
          account_label: "Business email",
          consent: true,
        },
        {
          requiresAuth: true,
        },
      );
    },
  );

  it("lists authenticated connections", async () => {
    await emailService.connections(signal);

    expect(get).toHaveBeenCalledWith(
      "/email/connections",
      {
        requiresAuth: true,
        signal,
      },
    );
  });

  it("disconnects only the specified encoded account", async () => {
    await emailService.disconnect(
      "account/1",
    );

    expect(post).toHaveBeenCalledWith(
      "/email/connections/account%2F1/disconnect",
      undefined,
      {
        requiresAuth: true,
      },
    );
  });

  it("loads paginated email messages", async () => {
    expect(EMAIL_PAGE_SIZE).toBe(20);

    await emailService.messages(
      "account/1",
      40,
      signal,
    );

    expect(get).toHaveBeenCalledWith(
      "/email/connections/account%2F1/messages?limit=20&offset=40",
      {
        requiresAuth: true,
        signal,
      },
    );
  });

  it("loads attachments belonging to the selected message", async () => {
    await emailService.attachments(
      "account/1",
      "message/2",
      signal,
    );

    expect(get).toHaveBeenCalledWith(
      "/email/connections/account%2F1/messages/message%2F2/attachments",
      {
        requiresAuth: true,
        signal,
      },
    );
  });

  it("uses bounded historical synchronization", async () => {
    await emailService.sync(
      "account/1",
      signal,
    );

    expect(post).toHaveBeenCalledWith(
      "/email/connections/account%2F1/sync",
      {
        days: 30,
        page_size: 20,
        max_pages: 5,
      },
      {
        requiresAuth: true,
        signal,
        timeoutMs: 120000,
      },
    );
  });

  it.each([
    "INVOICE",
    "PO",
  ] as const)(
    "imports attachments with explicit type %s",
    async type => {
      await emailService.importAttachment(
        "account/1",
        "message/2",
        "attachment/3",
        type,
        signal,
      );

      expect(post).toHaveBeenCalledWith(
        "/email/connections/account%2F1/messages/message%2F2/attachments/attachment%2F3/import",
        {
          document_type: type,
        },
        {
          requiresAuth: true,
          signal,
          timeoutMs: 120000,
        },
      );
    },
  );

  it("does not swallow attachment import errors", async () => {
    post.mockRejectedValueOnce(
      new Error("Attachment rejected"),
    );

    await expect(
      emailService.importAttachment(
        "account-1",
        "message-2",
        "attachment-3",
        "INVOICE",
      ),
    ).rejects.toThrow(
      "Attachment rejected",
    );
  });
});

describe("Email thread grouping", () => {
  function message(
    id: string,
    thread_id: string | null,
  ): EmailMessage {
    return {
      id,
      thread_id,
      subject: "Invoice",
      sender_address: "supplier@example.test",
      received_at: "2026-12-01",
      classification: null,
    };
  }

  it("preserves message order within threads", () => {
    const first = message(
      "message-1",
      "thread-1",
    );

    const second = message(
      "message-2",
      null,
    );

    const third = message(
      "message-3",
      "thread-1",
    );

    const fourth = message(
      "message-4",
      "thread-2",
    );

    expect(
      groupEmailThreads([
        first,
        second,
        third,
        fourth,
      ]),
    ).toEqual([
      [first, third],
      [second],
      [fourth],
    ]);
  });

  it("does not merge unrelated messages without thread IDs", () => {
    const first = message("m1", null);
    const second = message("m2", null);

    expect(
      groupEmailThreads([
        first,
        second,
      ]),
    ).toEqual([
      [first],
      [second],
    ]);
  });

  it("avoids collisions between thread IDs and message IDs", () => {
    const threaded = message("m1", "same-id");

    const independent = message("same-id", null);

    expect(
      groupEmailThreads([
        threaded,
        independent,
      ]),
    ).toEqual([
      [threaded],
      [independent],
    ]);
  });

  it("handles an empty mailbox", () => {
    expect(
      groupEmailThreads([]),
    ).toEqual([]);
  });
});