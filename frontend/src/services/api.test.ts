import {
  afterEach,
  describe,
  expect,
  it,
  vi,
} from "vitest";

import {
  apiRequest,
  apiRequestBlob,
  clearAccessToken,
  getAccessToken,
  setAccessToken,
  subscribeSessionExpired,
} from "./api";

import {
  resolveWorkspaceMode,
} from "./workspaceService";


afterEach(() => {

  clearAccessToken();

  vi.unstubAllGlobals();

  vi.useRealTimers();

});


describe("API session and deployment mode", () => {

  it(
    "never selects demo or local for production",
    () => {

      expect(
        resolveWorkspaceMode(undefined, true),
      ).toBe("live");

      expect(
        resolveWorkspaceMode("demo", true),
      ).toBe("live");

      expect(
        resolveWorkspaceMode("local", true),
      ).toBe("live");

      expect(
        resolveWorkspaceMode("local", false),
      ).toBe("local");

    },
  );


  it.each([
    apiRequest,
    apiRequestBlob,
  ])(
    "invalidates the current session on a protected 401",
    async request => {

      setAccessToken("test-token");

      const listener = vi.fn();

      const unsubscribe =
        subscribeSessionExpired(listener);

      try {

        vi.stubGlobal(

          "fetch",

          vi.fn().mockResolvedValue(

            new Response(
              "{}",
              { status: 401 },
            ),

          ),

        );

        await expect(

          request(
            "/documents",
            { requiresAuth: true },
          ),

        ).rejects.toMatchObject({

          code: "SESSION_EXPIRED",

        });

        expect(
          getAccessToken(),
        ).toBeNull();

        expect(
          listener,
        ).toHaveBeenCalledOnce();

      } finally {

        unsubscribe();

      }

    },
  );


  it(
    "does not clear a new session when an old request returns 401",
    async () => {

      setAccessToken("old-token");

      let reply!: (
        response: Response,
      ) => void;

      vi.stubGlobal(

        "fetch",

        vi.fn().mockImplementation(() =>

          new Promise<Response>(resolve => {

            reply = resolve;

          }),

        ),

      );

      const pending = apiRequest(

        "/documents",

        {
          requiresAuth: true,
        },

      );

      setAccessToken("new-token");

      reply(
        new Response(
          "{}",
          { status: 401 },
        ),
      );

      await expect(
        pending,
      ).rejects.toMatchObject({

        code: "SESSION_CHANGED",

      });

      expect(
        getAccessToken(),
      ).toBe("new-token");

    },
  );


  it(
    "does not invalidate the session on a forbidden request or failed public login",
    async () => {

      setAccessToken("current-token");

      const fetch = vi.fn()

        .mockResolvedValueOnce(
          new Response("{}", { status: 403 }),
        )

        .mockResolvedValueOnce(
          new Response("{}", { status: 401 }),
        );

      vi.stubGlobal("fetch", fetch);

      await expect(

        apiRequest(
          "/users",
          { requiresAuth: true },
        ),

      ).rejects.toMatchObject({

        status: 403,

      });

      await expect(

        apiRequest(
          "/auth/login",
          { method: "POST" },
        ),

      ).rejects.toMatchObject({

        status: 401,

      });

      expect(
        getAccessToken(),
      ).toBe("current-token");

    },
  );


  it(
    "notifies the app when the token's expiry time is reached",
    () => {

      vi.useFakeTimers();

      vi.setSystemTime(
        new Date("2026-11-30T12:00:00Z"),
      );

      const listener = vi.fn();

      const unsubscribe =
        subscribeSessionExpired(listener);

      try {

        const payload = btoa(
          JSON.stringify({
            exp: Date.now() / 1000 + 1,
          }),
        );

        setAccessToken(
          `header.${payload}.signature`,
        );

        vi.advanceTimersByTime(1000);

        expect(
          getAccessToken(),
        ).toBeNull();

        expect(
          listener,
        ).toHaveBeenCalledOnce();

      } finally {

        unsubscribe();

      }

    },
  );

});