
import {
  beforeEach,
  describe,
  expect,
  it,
  vi,
} from "vitest";

import api, {
  clearAccessToken,
  setAccessToken,
  logoutBrowserSession,
} from "./api";

import auth from "./authService";


vi.mock("./api", () => ({
  default: {
    get: vi.fn(),
    post: vi.fn(),
    patch: vi.fn(),
  },

  clearAccessToken: vi.fn(),
  setAccessToken: vi.fn(),
  logoutBrowserSession: vi.fn(),
}));


const credentials = {
  email: "user@example.test",
  password: "Test-password-123",
};

const user = {
  id: "u1",
  company_id: "c1",
  full_name: "Test User",
  email: credentials.email,
  role: "EMPLOYEE",
  is_active: true,
  created_at: null,
};

const session = {
  access_token: "test-token",
  token_type: "bearer",
  user,
};

const protectedOptions = {
  requiresAuth: true,
};

const loginOptions = {
  credentials: "include",
  cache: "no-store",
};

const id = "a/b";
const path = "/users/a%2Fb";


beforeEach(() => vi.resetAllMocks());


describe("Authentication service contracts", () => {

  it("stores the access token only after successful login", async () => {
    vi.mocked(api.post).mockResolvedValue(session);

    await expect(
      auth.login(credentials),
    ).resolves.toEqual(session);

    expect(api.post).toHaveBeenCalledWith(
      "/auth/login",
      credentials,
      loginOptions,
    );

    expect(
      setAccessToken,
    ).toHaveBeenCalledExactlyOnceWith(
      session.access_token,
    );
  });


  it("clears the previous access token on an MFA challenge", async () => {
    const challenge = {
      mfa_required: true,
      challenge_token: "challenge",
    };

    vi.mocked(api.post).mockResolvedValue(
      challenge,
    );

    await expect(
      auth.login(credentials),
    ).resolves.toEqual(challenge);

    expect(
      clearAccessToken,
    ).toHaveBeenCalledTimes(1);

    expect(
      setAccessToken,
    ).not.toHaveBeenCalled();
  });


  it.each([
    {
      ...session,
      access_token: "",
    },
    {
      ...session,
      token_type: "invalid",
    },
    {
      ...session,
      user: null,
    },
    {
      mfa_required: true,
      challenge_token: "",
    },
  ])(
    "rejects invalid authentication data %#",
    async response => {
      vi.mocked(api.post).mockResolvedValue(
        response,
      );

      await expect(
        auth.login(credentials),
      ).rejects.toThrow(/Invalid/);

      expect(
        setAccessToken,
      ).not.toHaveBeenCalled();
    },
  );


  it("finishes MFA through the login verification endpoint", async () => {
    const input = {
      challenge_token: "challenge",
      code: "123456",
    };

    vi.mocked(api.post).mockResolvedValue(
      session,
    );

    await expect(
      auth.verifyMFALogin(input),
    ).resolves.toEqual(session);

    expect(api.post).toHaveBeenCalledWith(
      "/auth/mfa/verify-login",
      input,
      loginOptions,
    );

    expect(
      setAccessToken,
    ).toHaveBeenCalledExactlyOnceWith(
      session.access_token,
    );
  });


  it("does not create an access token when verification fails", async () => {
    vi.mocked(api.post).mockRejectedValue(
      new Error("Invalid code"),
    );

    await expect(
      auth.verifyMFALogin({
        challenge_token: "challenge",
        code: "000000",
      }),
    ).rejects.toThrow("Invalid code");

    expect(
      setAccessToken,
    ).not.toHaveBeenCalled();
  });


  it.each([
    { page: 0 },
    { page: 1.5 },
    { page_size: 0 },
    { page_size: 101 },
    { page_size: 2.5 },
    { search: "x".repeat(151) },
  ])(
    "rejects invalid user filters %# before sending a request",
    async filters => {
      await expect(
        auth.getCompanyUsers(filters),
      ).rejects.toThrow();

      expect(
        api.get,
      ).not.toHaveBeenCalled();
    },
  );


  it("normalizes user filters and requires authentication", async () => {
    await auth.getCompanyUsers({
      page: 2,
      page_size: 10,
      search: "  Alice  ",
      role: "EMPLOYEE",
      status: "ACTIVE",
    });

    expect(api.get).toHaveBeenCalledWith(
      "/users",
      {
        ...protectedOptions,

        query: {
          page: 2,
          page_size: 10,
          search: "Alice",
          role: "EMPLOYEE",
          status: "ACTIVE",
        },
      },
    );
  });


  it("uses default pagination", async () => {
    await auth.getCompanyUsers();

    expect(api.get).toHaveBeenCalledWith(
      "/users",

      expect.objectContaining({
        requiresAuth: true,

        query: expect.objectContaining({
          page: 1,
          page_size: 20,
        }),
      }),
    );
  });


  it("uses authenticated employee management endpoints", async () => {
    const employee = {
      full_name: "Alice",
      email: "alice@example.test",
    };

    await auth.createEmployee(employee);
    await auth.inviteEmployee(employee);
    await auth.getEmployee(id);

    await auth.updateEmployee(id, {
      full_name: "Alice B",
    });

    await auth.updateEmployeeRole(id, {
      role: "MANAGER",
      approval_limit: "500",
    });

    await auth.updateEmployeeStatus(id, {
      is_active: false,
    });

    await auth.resetEmployeePassword(id);
    await auth.revokeEmployeeSessions(id);

    expect(api.post).toHaveBeenCalledWith(
      "/users",
      employee,
      protectedOptions,
    );

    expect(api.post).toHaveBeenCalledWith(
      "/users/invite",
      employee,
      protectedOptions,
    );

    expect(api.get).toHaveBeenCalledWith(
      path,
      protectedOptions,
    );

    expect(api.patch).toHaveBeenCalledWith(
      path,
      { full_name: "Alice B" },
      protectedOptions,
    );

    expect(api.patch).toHaveBeenCalledWith(
      `${path}/role`,
      {
        role: "MANAGER",
        approval_limit: "500",
      },
      protectedOptions,
    );

    expect(api.patch).toHaveBeenCalledWith(
      `${path}/status`,
      { is_active: false },
      protectedOptions,
    );

    expect(api.post).toHaveBeenCalledWith(
      `${path}/reset-password`,
      undefined,
      protectedOptions,
    );

    expect(api.post).toHaveBeenCalledWith(
      `${path}/revoke-sessions`,
      undefined,
      protectedOptions,
    );
  });


  it("uses the account profile and MFA security endpoints", async () => {
    await auth.getCurrentUser();
    await auth.getAccountProfile();

    await auth.updateAccountProfile({
      theme_preference: "DARK",
    });

    await auth.getMFAStatus();
    await auth.setupMFA();

    await auth.enableMFA({
      code: "123456",
    });

    await auth.disableMFA({
      code: "123456",
      password: credentials.password,
    });

    const noCache = {
      ...protectedOptions,
      cache: "no-store",
    };

    expect(api.get).toHaveBeenCalledWith(
      "/auth/me",
      protectedOptions,
    );

    expect(api.get).toHaveBeenCalledWith(
      "/account/profile",
      protectedOptions,
    );

    expect(api.patch).toHaveBeenCalledWith(
      "/account/profile",
      { theme_preference: "DARK" },
      protectedOptions,
    );

    expect(api.get).toHaveBeenCalledWith(
      "/auth/mfa/status",
      noCache,
    );

    expect(api.post).toHaveBeenCalledWith(
      "/auth/mfa/setup",
      undefined,
      noCache,
    );

    expect(api.post).toHaveBeenCalledWith(
      "/auth/mfa/enable",
      { code: "123456" },
      {
        ...noCache,
        credentials: "include",
      },
    );

    expect(api.post).toHaveBeenCalledWith(
      "/auth/mfa/disable",
      {
        code: "123456",
        password: credentials.password,
      },
      {
        ...noCache,
        credentials: "include",
      },
    );
  });


  it("clears the token after successful sensitive account changes", async () => {
    const password = {
      current_password: credentials.password,
      new_password: "New-password-123",
    };

    const temporary = {
      email: credentials.email,
      temporary_password: credentials.password,
      new_password: password.new_password,
    };

    const ownership = {
      new_owner_id: "u2",
      current_password: credentials.password,
      mfa_code: "123456",
    };

    await auth.changePassword(password);

    await auth.completeTemporaryPassword(
      temporary,
    );

    await auth.transferOwnership(ownership);

    expect(api.post).toHaveBeenCalledWith(
      "/account/change-password",
      password,
      protectedOptions,
    );

    expect(api.post).toHaveBeenCalledWith(
      "/auth/complete-temporary-password",
      temporary,
    );

    expect(api.post).toHaveBeenCalledWith(
      "/company/transfer-ownership",
      ownership,
      protectedOptions,
    );

    expect(
      clearAccessToken,
    ).toHaveBeenCalledTimes(3);
  });


  it("propagates failed password changes without clearing the token", async () => {
    vi.mocked(api.post).mockRejectedValue(
      new Error("Invalid password"),
    );

    await expect(
      auth.changePassword({
        current_password: "wrong",
        new_password: "new",
      }),
    ).rejects.toThrow("Invalid password");

    expect(
      clearAccessToken,
    ).not.toHaveBeenCalled();
  });


  it("uses server-backed browser logout", async () => {
    await auth.logout();

    expect(
      logoutBrowserSession,
    ).toHaveBeenCalledTimes(1);
  });


  it("registers without requiring an existing session", async () => {
    const data = {
      company_name: "Test Company",
      admin_full_name: "Alice",
      ...credentials,
    };

    await auth.registerCompany(data);

    expect(api.post).toHaveBeenCalledWith(
      "/auth/register-company",
      data,
    );
  });

});
