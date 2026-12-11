import {
  act,
  renderHook,
  waitFor,
} from "@testing-library/react";

import {
  beforeEach,
  describe,
  expect,
  it,
  vi,
} from "vitest";

import type {
  CurrentUserResponse,
} from "../types/auth";

import {
  AuthProvider,
  useAuth,
} from "./AuthContext";

const mocks = vi.hoisted(() => ({
  token: null as string | null,
  version: 1,
  expired: null as (() => void) | null,

  refreshToken: vi.fn(),
  clearToken: vi.fn(),
  login: vi.fn(),
  logout: vi.fn(),
  getCurrentUser: vi.fn(),
  verifyMFA: vi.fn(),
  registerCompany: vi.fn(),
  completeTemporaryPassword: vi.fn(),
  unsubscribe: vi.fn(),
}));

vi.mock("../services/api", () => ({
  getAccessToken: () => mocks.token,

  getSessionVersion: () => mocks.version,

  refreshAccessToken: mocks.refreshToken,

  clearAccessToken: mocks.clearToken,

  SESSION_EXPIRED_MESSAGE: "Session expired.",

  subscribeSessionExpired: (
    callback: () => void,
  ) => {
    mocks.expired = callback;

    return mocks.unsubscribe;
  },
}));

vi.mock("../services/authService", () => ({
  default: {
    login: mocks.login,
    logout: mocks.logout,
    getCurrentUser: mocks.getCurrentUser,
    verifyMFALogin: mocks.verifyMFA,
    registerCompany: mocks.registerCompany,
    completeTemporaryPassword:
      mocks.completeTemporaryPassword,
  },
}));

const employee: CurrentUserResponse = {
  id: "employee-1",
  company_id: "company-1",
  full_name: "Test Employee",
  email: "employee@example.test",
  role: "EMPLOYEE",
  is_active: true,
  created_at: null,
  permissions: [
    "documents:view",
    "documents:upload",
    "profile:self",
  ],
};

const admin: CurrentUserResponse = {
  ...employee,
  id: "admin-1",
  role: "ADMIN",
  permissions: [
    ...employee.permissions,
    "users:manage",
    "analytics:view",
  ],
};

const credentials = {
  email: employee.email,
  password: "Test-password-123",
};

const session = {
  access_token: "access-token",
  token_type: "bearer",
  user: employee,
};

function deferred<T>() {
  let resolve!: (value: T) => void;

  const promise = new Promise<T>(done => {
    resolve = done;
  });

  return { promise, resolve };
}

beforeEach(() => {
  vi.resetAllMocks();

  mocks.token = null;
  mocks.version = 1;
  mocks.expired = null;

  mocks.refreshToken.mockResolvedValue(null);

  mocks.getCurrentUser.mockResolvedValue(employee);

  mocks.clearToken.mockImplementation(() => {
    mocks.token = null;
    mocks.version += 1;
  });

  mocks.login.mockImplementation(async () => {
    mocks.token = session.access_token;
    mocks.version += 1;

    return session;
  });

  mocks.verifyMFA.mockImplementation(async () => {
    mocks.token = session.access_token;
    mocks.version += 1;

    return session;
  });

  mocks.logout.mockImplementation(async () => {
    mocks.token = null;
    mocks.version += 1;
  });

  mocks.completeTemporaryPassword.mockResolvedValue(
    undefined,
  );
});

async function setup() {
  const hook = renderHook(
    () => useAuth(),
    {
      wrapper: AuthProvider,
    },
  );

  await waitFor(() => {
    expect(
      hook.result.current.isInitializing,
    ).toBe(false);
  });

  return hook;
}

describe("Authentication context lifecycle", () => {

  it("starts unauthenticated without a stored session", async () => {
    const { result } = await setup();

    expect(result.current.user).toBeNull();

    expect(
      result.current.isAuthenticated,
    ).toBe(false);

    expect(
      mocks.refreshToken,
    ).toHaveBeenCalledTimes(1);

    expect(
      mocks.getCurrentUser,
    ).not.toHaveBeenCalled();
  });

  it("restores an authenticated user from an existing token", async () => {
    mocks.token = "existing-token";

    const { result } = await setup();

    expect(result.current.user).toEqual(employee);

    expect(
      result.current.isAuthenticated,
    ).toBe(true);

    expect(
      result.current.isEmployee,
    ).toBe(true);

    expect(
      mocks.refreshToken,
    ).not.toHaveBeenCalled();
  });

  it("restores a session through token refresh", async () => {
    mocks.refreshToken.mockImplementation(async () => {
      mocks.token = "refreshed-token";

      return mocks.token;
    });

    const { result } = await setup();

    expect(
      result.current.isAuthenticated,
    ).toBe(true);

    expect(result.current.user).toEqual(employee);

    expect(
      mocks.getCurrentUser,
    ).toHaveBeenCalledTimes(1);
  });

  it("loads administrative permissions from the current user", async () => {
    mocks.token = "admin-token";

    mocks.getCurrentUser.mockResolvedValue(admin);

    const { result } = await setup();

    expect(result.current.user).toEqual(admin);

    expect(result.current.isAdmin).toBe(true);

    expect(result.current.isEmployee).toBe(false);
  });

  it("handles initialization failure without exposing a user", async () => {
    mocks.refreshToken.mockRejectedValue(
      new Error("Session unavailable"),
    );

    const { result } = await setup();

    expect(result.current.user).toBeNull();

    expect(
      result.current.isAuthenticated,
    ).toBe(false);

    expect(result.current.error).toBe(
      "Session unavailable",
    );
  });

  it("loads the server user after a successful login", async () => {
    const { result } = await setup();

    await act(async () => {
      await result.current.login(credentials);
    });

    expect(mocks.login).toHaveBeenCalledWith(
      credentials,
    );

    expect(
      mocks.getCurrentUser,
    ).toHaveBeenCalledTimes(1);

    expect(result.current.user).toEqual(employee);

    expect(
      result.current.isAuthenticated,
    ).toBe(true);

    expect(result.current.isLoading).toBe(false);
  });

  it("handles invalid login and clears errors explicitly", async () => {
    mocks.login.mockRejectedValue(
      new Error("Invalid credentials"),
    );

    const { result } = await setup();

    await act(async () => {
      await expect(
        result.current.login(credentials),
      ).rejects.toThrow("Invalid credentials");
    });

    expect(result.current.error).toBe(
      "Invalid credentials",
    );

    expect(
      result.current.isAuthenticated,
    ).toBe(false);

    expect(result.current.isLoading).toBe(false);

    act(() => {
      result.current.clearError();
    });

    expect(result.current.error).toBeNull();
  });

  it("clears the token if login succeeds but user verification fails", async () => {
    const { result } = await setup();

    mocks.getCurrentUser.mockRejectedValue(
      new Error("User verification failed"),
    );

    await act(async () => {
      await expect(
        result.current.login(credentials),
      ).rejects.toThrow(
        "User verification failed",
      );
    });

    expect(mocks.clearToken).toHaveBeenCalled();

    expect(mocks.token).toBeNull();

    expect(
      result.current.isAuthenticated,
    ).toBe(false);
  });

  it("does not establish a session before MFA verification", async () => {
    const challenge = {
      mfa_required: true,
      challenge_token: "challenge-1",
    };

    mocks.login.mockResolvedValue(challenge);

    const { result } = await setup();

    await act(async () => {
      await expect(
        result.current.login(credentials),
      ).resolves.toEqual(challenge);
    });

    expect(result.current.user).toBeNull();

    expect(
      result.current.isAuthenticated,
    ).toBe(false);

    expect(
      mocks.getCurrentUser,
    ).not.toHaveBeenCalled();
  });

  it("establishes a session after successful MFA verification", async () => {
    const { result } = await setup();

    const input = {
      challenge_token: "challenge-1",
      code: "123456",
    };

    await act(async () => {
      await result.current.verifyMFALogin!(input);
    });

    expect(mocks.verifyMFA).toHaveBeenCalledWith(
      input,
    );

    expect(result.current.user).toEqual(employee);

    expect(
      result.current.isAuthenticated,
    ).toBe(true);
  });

  it("handles MFA verification failure", async () => {
    mocks.verifyMFA.mockRejectedValue(
      new Error("Invalid MFA code"),
    );

    const { result } = await setup();

    await act(async () => {
      await expect(
        result.current.verifyMFALogin!({
          challenge_token: "challenge-1",
          code: "000000",
        }),
      ).rejects.toThrow("Invalid MFA code");
    });

    expect(result.current.error).toBe(
      "Invalid MFA code",
    );

    expect(
      result.current.isAuthenticated,
    ).toBe(false);

    expect(result.current.isLoading).toBe(false);
  });

  it("refreshes the current user and permissions", async () => {
    mocks.token = "existing-token";

    const { result } = await setup();

    mocks.getCurrentUser.mockResolvedValue(admin);

    await act(async () => {
      await expect(
        result.current.refreshCurrentUser(),
      ).resolves.toEqual(admin);
    });

    expect(result.current.user).toEqual(admin);

    expect(result.current.isAdmin).toBe(true);
  });

  it("ignores user refresh results from an expired session", async () => {
    mocks.token = "existing-token";

    const { result } = await setup();

    const reply = deferred<CurrentUserResponse>();

    mocks.getCurrentUser.mockReturnValue(
      reply.promise,
    );

    let pending!: Promise<unknown>;

    act(() => {
      pending = result.current.refreshCurrentUser();
    });

    act(() => {
      mocks.token = null;
      mocks.version += 1;
      mocks.expired?.();
    });

    await act(async () => {
      reply.resolve(admin);

      await expect(pending).resolves.toBeNull();
    });

    expect(result.current.user).toBeNull();

    expect(
      result.current.isAuthenticated,
    ).toBe(false);
  });

  it("clears authentication when the session expires", async () => {
    mocks.token = "existing-token";

    const { result } = await setup();

    act(() => {
      mocks.token = null;
      mocks.version += 1;
      mocks.expired?.();
    });

    expect(result.current.user).toBeNull();

    expect(
      result.current.isAuthenticated,
    ).toBe(false);

    expect(result.current.error).toBe(
      "Session expired.",
    );
  });

  it("signs out and clears the local user", async () => {
    mocks.token = "existing-token";

    const { result } = await setup();

    await act(async () => {
      result.current.logout();
    });

    expect(mocks.logout).toHaveBeenCalledTimes(1);

    expect(result.current.user).toBeNull();

    expect(
      result.current.isAuthenticated,
    ).toBe(false);
  });

  it("reports unconfirmed server logout honestly", async () => {
    mocks.token = "existing-token";

    mocks.logout.mockImplementation(async () => {
      mocks.token = null;
      mocks.version += 1;

      throw new Error("Server unavailable");
    });

    const { result } = await setup();

    await act(async () => {
      result.current.logout();
    });

    expect(result.current.user).toBeNull();

    expect(
      result.current.isAuthenticated,
    ).toBe(false);

    expect(result.current.error).toContain(
      "Server session revocation could not be confirmed",
    );
  });

  it("removes the session listener when unmounted", async () => {
    const { unmount } = await setup();

    unmount();

    expect(
      mocks.unsubscribe,
    ).toHaveBeenCalledTimes(1);
  });

});