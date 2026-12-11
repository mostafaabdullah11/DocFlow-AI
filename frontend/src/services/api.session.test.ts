
import {
  afterEach,
  beforeEach,
  describe,
  expect,
  it,
  vi,
} from "vitest";

import {
  apiRequest,
  apiRequestBlob,
  buildApiUrl,
  clearAccessToken,
  getAccessToken,
  getSessionVersion,
  logoutBrowserSession,
  refreshAccessToken,
  setAccessToken,
} from "./api";


function json(data: unknown, status = 200) {
  return new Response(
    JSON.stringify(data),
    { status },
  );
}


function enableRefresh() {
  document.cookie =
    "docflow_csrf=test-csrf; path=/";
}


function deferred<T>() {
  let resolve!: (value: T) => void;

  const promise = new Promise<T>(done => {
    resolve = done;
  });

  return { promise, resolve };
}


beforeEach(() => {
  clearAccessToken();

  document.cookie =
    "docflow_csrf=; Max-Age=0; path=/";
});


afterEach(() => {
  clearAccessToken();

  document.cookie =
    "docflow_csrf=; Max-Age=0; path=/";

  vi.unstubAllGlobals();
  vi.useRealTimers();
});


describe("API transport and session rotation", () => {

  it.each([
    "",
    "//external.test/path",
    "https://external.test",
    "\\external.test",
  ])(
    "rejects invalid endpoint %j",
    endpoint => {
      expect(
        () => buildApiUrl(endpoint),
      ).toThrow("Invalid API endpoint");
    },
  );


  it("encodes query values and omits null and undefined", () => {
    const url = new URL(
      buildApiUrl("/documents", {
        search: "A&B + C",
        page: 0,
        active: false,
        empty: "",
        missing: null,
        other: undefined,
      }),
    );

    expect(
      Object.fromEntries(url.searchParams),
    ).toEqual({
      search: "A&B + C",
      page: "0",
      active: "false",
      empty: "",
    });
  });


  it("rejects protected calls without a token", async () => {
    const fetchMock = vi.fn();

    vi.stubGlobal("fetch", fetchMock);

    await expect(
      apiRequest("/documents", {
        requiresAuth: true,
      }),
    ).rejects.toMatchObject({
      code: "AUTHENTICATION_REQUIRED",
    });

    expect(
      fetchMock,
    ).not.toHaveBeenCalled();
  });


  it("sends authenticated JSON without sending refresh cookies", async () => {
    setAccessToken("current-token");

    const fetchMock = vi.fn()
      .mockResolvedValue(json({ ok: true }));

    vi.stubGlobal("fetch", fetchMock);

    await apiRequest("/documents", {
      method: "POST",
      requiresAuth: true,
      body: { value: 42 },
    });

    const options =
      fetchMock.mock.calls[0][1] as RequestInit;

    const headers = new Headers(options.headers);

    expect(
      headers.get("Authorization"),
    ).toBe("Bearer current-token");

    expect(
      headers.get("Content-Type"),
    ).toBe("application/json");

    expect(options.body).toBe('{"value":42}');

    expect(options.credentials).toBe("omit");
  });


  it("preserves multipart bodies without forcing a content type", async () => {
    const form = new FormData();

    form.append(
      "file",
      new File(["sample"], "invoice.pdf"),
    );

    const fetchMock = vi.fn()
      .mockResolvedValue(json({ id: "1" }));

    vi.stubGlobal("fetch", fetchMock);

    await apiRequest("/documents", {
      method: "POST",
      body: form,
    });

    const options =
      fetchMock.mock.calls[0][1] as RequestInit;

    expect(options.body).toBe(form);

    expect(
      new Headers(options.headers)
        .has("Content-Type"),
    ).toBe(false);
  });


  it("preserves structured server errors", async () => {
    vi.stubGlobal(
      "fetch",

      vi.fn().mockResolvedValue(
        json({
          error: {
            code: "REVISION_CONFLICT",
            message: "Record changed",
          },
        }, 409),
      ),
    );

    await expect(
      apiRequest("/documents/1"),
    ).rejects.toMatchObject({
      status: 409,
      code: "REVISION_CONFLICT",
      message: "Record changed",
    });
  });


  it("rejects successful responses containing invalid JSON", async () => {
    vi.stubGlobal(
      "fetch",

      vi.fn().mockResolvedValue(
        new Response("<html>bad</html>"),
      ),
    );

    await expect(
      apiRequest("/documents"),
    ).rejects.toMatchObject({
      code: "INVALID_RESPONSE",
    });
  });


  it("supports empty responses and binary downloads", async () => {
    const fetchMock = vi.fn()

      .mockResolvedValueOnce(
        new Response(null, {
          status: 204,
        }),
      )

      .mockResolvedValueOnce(
        new Response("invoice", {
          headers: {
            "Content-Type": "application/pdf",
          },
        }),
      );

    vi.stubGlobal("fetch", fetchMock);

    await expect(
      apiRequest("/documents/1", {
        method: "DELETE",
      }),
    ).resolves.toBeNull();

    const blob = await apiRequestBlob(
      "/documents/1/preview",
    );

    expect(blob.type).toBe("application/pdf");

    expect(blob.size).toBe(7);
  });


  it("distinguishes a network failure from an HTTP error", async () => {
    vi.stubGlobal(
      "fetch",

      vi.fn().mockRejectedValue(
        new TypeError("offline"),
      ),
    );

    await expect(
      apiRequest("/documents"),
    ).rejects.toMatchObject({
      code: "NETWORK_ERROR",
      status: 0,
    });
  });


  it("propagates caller cancellation", async () => {
    vi.stubGlobal(
      "fetch",

      vi.fn(
        (_url: string, options: RequestInit) =>
          new Promise<Response>((_resolve, reject) => {
            const signal = options.signal!;

            if (signal.aborted) {
              reject(
                new DOMException(
                  "Aborted",
                  "AbortError",
                ),
              );
            } else {
              signal.addEventListener(
                "abort",

                () => reject(
                  new DOMException(
                    "Aborted",
                    "AbortError",
                  ),
                ),

                { once: true },
              );
            }
          }),
      ),
    );

    const controller = new AbortController();

    const pending = apiRequest(
      "/documents",
      {
        signal: controller.signal,
      },
    );

    controller.abort();

    await expect(
      pending,
    ).rejects.toMatchObject({
      code: "REQUEST_ABORTED",
    });
  });


  it("shares one concurrent refresh and preserves the logical session", async () => {
    enableRefresh();

    setAccessToken("old-token");

    const version = getSessionVersion();

    const reply = deferred<Response>();

    const fetchMock = vi.fn()
      .mockReturnValue(reply.promise);

    vi.stubGlobal("fetch", fetchMock);

    const first = refreshAccessToken();

    const second = refreshAccessToken();

    expect(first).toBe(second);

    reply.resolve(
      json({
        access_token: "new-token",
      }),
    );

    await expect(
      Promise.all([first, second]),
    ).resolves.toEqual([
      "new-token",
      "new-token",
    ]);

    expect(fetchMock).toHaveBeenCalledTimes(1);

    const options =
      fetchMock.mock.calls[0][1] as RequestInit;

    expect(options.credentials).toBe("include");

    expect(
      new Headers(options.headers)
        .get("X-CSRF-Token"),
    ).toBe("test-csrf");

    expect(
      getSessionVersion(),
    ).toBe(version);

    expect(
      getAccessToken(),
    ).toBe("new-token");
  });


  it("retries a protected GET once after refresh", async () => {
    enableRefresh();

    setAccessToken("old-token");

    const fetchMock = vi.fn()

      .mockResolvedValueOnce(
        json({}, 401),
      )

      .mockResolvedValueOnce(
        json({
          access_token: "new-token",
        }),
      )

      .mockResolvedValueOnce(
        json({ items: [] }),
      );

    vi.stubGlobal("fetch", fetchMock);

    await expect(
      apiRequest("/documents", {
        requiresAuth: true,
      }),
    ).resolves.toEqual({
      items: [],
    });

    expect(fetchMock).toHaveBeenCalledTimes(3);

    expect(
      new URL(
        fetchMock.mock.calls[1][0],
      ).pathname,
    ).toBe("/auth/refresh");

    expect(
      new Headers(
        fetchMock.mock.calls[2][1].headers,
      ).get("Authorization"),
    ).toBe("Bearer new-token");
  });


  it.each([
    "POST",
    "PUT",
    "PATCH",
    "DELETE",
  ] as const)(
    "never silently replays %s after refresh",

    async method => {
      enableRefresh();

      setAccessToken("old-token");

      const fetchMock = vi.fn()

        .mockResolvedValueOnce(
          json({}, 401),
        )

        .mockResolvedValueOnce(
          json({
            access_token: "new-token",
          }),
        );

      vi.stubGlobal("fetch", fetchMock);

      await expect(
        apiRequest("/documents/1", {
          method,
          requiresAuth: true,
        }),
      ).rejects.toMatchObject({
        code: "SESSION_REFRESHED_RETRY",
      });

      expect(
        fetchMock,
      ).toHaveBeenCalledTimes(2);

      expect(
        getAccessToken(),
      ).toBe("new-token");
    },
  );


  it("does not restore an old token after a session change", async () => {
    enableRefresh();

    setAccessToken("old-token");

    const reply = deferred<Response>();

    vi.stubGlobal(
      "fetch",

      vi.fn().mockReturnValue(
        reply.promise,
      ),
    );

    const pending = refreshAccessToken();

    setAccessToken("different-session");

    reply.resolve(
      json({
        access_token: "stale-token",
      }),
    );

    await expect(
      pending,
    ).resolves.toBeNull();

    expect(
      getAccessToken(),
    ).toBe("different-session");
  });


  it("clears the local token even if server logout fails", async () => {
    enableRefresh();

    setAccessToken("old-token");

    const fetchMock = vi.fn()
      .mockResolvedValue(json({}, 503));

    vi.stubGlobal("fetch", fetchMock);

    await expect(
      logoutBrowserSession(),
    ).rejects.toThrow(
      "server session revocation could not be confirmed",
    );

    expect(getAccessToken()).toBeNull();

    expect(
      new URL(
        fetchMock.mock.calls[0][0],
      ).pathname,
    ).toBe("/auth/logout");

    expect(
      fetchMock.mock.calls[0][1].credentials,
    ).toBe("include");
  });

});
