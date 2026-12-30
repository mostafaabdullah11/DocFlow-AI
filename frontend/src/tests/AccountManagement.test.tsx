import {
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";

import {
  MemoryRouter,
  Route,
  Routes,
} from "react-router-dom";

import {
  afterAll,
  afterEach,
  beforeEach,
  describe,
  expect,
  it,
  vi,
} from "vitest";

import type { ReactNode } from "react";

import type {
  EmployeeDetails,
  UserRole,
} from "../types/auth";

import { apiRequest } from "../services/api";

import UsersPage from "../pages/UsersPage";

import {
  AccountPanel,
} from "../pages/LiveAccountPanel";


const state = vi.hoisted(() => ({
  role: "OWNER" as UserRole,

  getUsers: vi.fn(),

  updateStatus: vi.fn(),

  createEmployee: vi.fn(),

  updateEmployee: vi.fn(),

  resetEmployeePassword: vi.fn(),

  revokeEmployeeSessions: vi.fn(),

  refreshUser: vi.fn(),

  logout: vi.fn(),
}));


vi.mock("../context/AuthContext", () => ({
  useAuth: () => ({
    user: {
      id: "current-user",
      company_id: "company-1",
      full_name: "Current User",
      email: "owner@example.test",
      role: state.role,
      is_active: true,
      created_at: null,
    },

    isAuthenticated: true,

    isInitializing: false,

    refreshCurrentUser: state.refreshUser,

    logout: state.logout,
  }),
}));


vi.mock("../services/authService", () => ({
  default: {
    getCompanyUsers: state.getUsers,

    updateEmployeeStatus: state.updateStatus,

    createEmployee: state.createEmployee,

    updateEmployee: state.updateEmployee,

    resetEmployeePassword: state.resetEmployeePassword,

    revokeEmployeeSessions: state.revokeEmployeeSessions,
  },
}));


vi.mock(
  "../services/api",
  async importOriginal => ({
    ...await importOriginal<
      typeof import("../services/api")
    >(),

    apiRequest: vi.fn(),
  }),
);


vi.mock(
  "../components/layout/AriesWorkspace",
  () => ({
    default: ({
      children,
    }: {
      children: ReactNode;
    }) => <main>{children}</main>,
  }),
);


const api = vi.mocked(apiRequest);


const employee: EmployeeDetails = {
  id: "employee-1",

  company_id: "company-1",

  full_name: "Alice Employee",

  email: "alice@example.test",

  role: "EMPLOYEE",

  is_active: true,

  created_at: null,

  approval_limit: null,

  phone: null,

  must_change_password: false,
};


const administrator: EmployeeDetails = {
  ...employee,

  id: "admin-1",

  full_name: "Bob Administrator",

  email: "bob@example.test",

  role: "ADMIN",
};


const profile = {
  id: "current-user",

  full_name: "Current User",

  email: "owner@example.test",

  role: "EMPLOYEE",

  phone: null,

  theme_preference: "SYSTEM",

  must_change_password: false,
};


const showModalDescriptor =
  Object.getOwnPropertyDescriptor(
    HTMLDialogElement.prototype,
    "showModal",
  );


const closeDescriptor =
  Object.getOwnPropertyDescriptor(
    HTMLDialogElement.prototype,
    "close",
  );


beforeEach(() => {
  state.role = "OWNER";

  state.getUsers.mockReset();

  state.updateStatus.mockReset();

  state.createEmployee.mockReset();

  state.refreshUser.mockReset();

  state.logout.mockReset();

  api.mockReset();

  Object.defineProperty(
    HTMLDialogElement.prototype,
    "showModal",
    {
      configurable: true,

      value: function (
        this: HTMLDialogElement,
      ) {
        this.setAttribute("open", "");
      },
    },
  );

  Object.defineProperty(
    HTMLDialogElement.prototype,
    "close",
    {
      configurable: true,

      value: function (
        this: HTMLDialogElement,
      ) {
        this.removeAttribute("open");
      },
    },
  );

  vi.spyOn(
    window,
    "confirm",
  ).mockReturnValue(true);

  state.getUsers.mockResolvedValue({
    items: [employee, administrator],
    total: 2,
    page: 1,
    page_size: 10,
  });

  state.updateStatus.mockResolvedValue({
    ...employee,
    is_active: false,
  });

  state.refreshUser.mockResolvedValue(undefined);

  api.mockImplementation(
    async (path, options) => {

      if (
        path === "/account/profile"
        && options?.method === "PATCH"
      ) {
        return profile;
      }

      if (path === "/account/profile") {
        return profile;
      }

      if (
        path === "/account/notification-preferences"
        && options?.method === "PUT"
      ) {
        return options.body;
      }

      if (
        path === "/account/notification-preferences"
      ) {
        return [];
      }

      if (
        path === "/account/change-password"
      ) {
        return { ok: true };
      }

      throw new Error(
        `Unexpected request: ${path}`,
      );
    },
  );
});


afterEach(() => {
  vi.restoreAllMocks();
});


afterAll(() => {
  if (showModalDescriptor) {
    Object.defineProperty(
      HTMLDialogElement.prototype,
      "showModal",
      showModalDescriptor,
    );
  } else {
    Reflect.deleteProperty(
      HTMLDialogElement.prototype,
      "showModal",
    );
  }

  if (closeDescriptor) {
    Object.defineProperty(
      HTMLDialogElement.prototype,
      "close",
      closeDescriptor,
    );
  } else {
    Reflect.deleteProperty(
      HTMLDialogElement.prototype,
      "close",
    );
  }
});


function directory() {
  return render(
    <MemoryRouter initialEntries={["/admin/users"]}>
      <Routes>
        <Route
          path="/admin/users"
          element={<UsersPage />}
        />

        <Route
          path="/dashboard"
          element={<p>Dashboard destination</p>}
        />
      </Routes>
    </MemoryRouter>,
  );
}


async function selectMember(name: string) {
  const row = await screen.findByRole(
    "row",
    {
      name: new RegExp(name),
    },
  );

  fireEvent.click(
    within(row).getByRole("button", {
      name: "View",
    }),
  );

  return screen.getByRole(
    "dialog",
    {
      name: "Account Information",
    },
  );
}


describe("Company employee management", () => {

  it.each([
    "OWNER",
    "ADMIN",
  ] as const)(
    "loads the company directory for %s",

    async role => {
      state.role = role;

      directory();

      expect(
        await screen.findByText(
          "Alice Employee",
        ),
      ).toBeInTheDocument();

      expect(
        state.getUsers,
      ).toHaveBeenCalledWith({
        page: 1,
        page_size: 10,
        search: undefined,
        role: undefined,
        status: undefined,
      });
    },
  );


  it.each([
    "EMPLOYEE",
    "MANAGER",
  ] as const)(
    "redirects unauthorized %s without requesting users",

    async role => {
      state.role = role;

      directory();

      expect(
        await screen.findByText(
          "Dashboard destination",
        ),
      ).toBeInTheDocument();

      expect(
        state.getUsers,
      ).not.toHaveBeenCalled();
    },
  );


  it.each(["OWNER", "ADMIN"] as const)(
    "shows administrator creation only for the owner (%s)",
    async role => {
      state.role = role;
      directory();
      await screen.findByText("Alice Employee");
      fireEvent.click(screen.getByRole("button", { name: "Add Employee" }));
      const roleSelect = screen.getByLabelText("Role");
      const option = within(roleSelect).queryByRole("option", {
        name: "Company Administrator",
      });
      if (role === "OWNER") {
        expect(option).toBeInTheDocument();
      } else {
        expect(option).not.toBeInTheDocument();
      }
    },
  );

  it("applies role and account status filters", async () => {
    directory();

    await screen.findByText(
      "Alice Employee",
    );

    fireEvent.change(
      screen.getByRole("combobox", {
        name: "Account role",
      }),
      {
        target: { value: "EMPLOYEE" },
      },
    );

    fireEvent.change(
      screen.getByRole("combobox", {
        name: "Account status",
      }),
      {
        target: { value: "ACTIVE" },
      },
    );

    await waitFor(() => {
      expect(
        state.getUsers,
      ).toHaveBeenLastCalledWith(
        expect.objectContaining({
          page: 1,
          role: "EMPLOYEE",
          status: "ACTIVE",
        }),
      );
    });
  });


  it("allows an owner to manage another administrator", async () => {
    directory();

    const modal = await selectMember(
      "Bob Administrator",
    );

    expect(
      within(modal).getByRole("button", {
        name: "Deactivate account",
      }),
    ).toBeEnabled();
  });


  it("prevents an admin from managing another administrator", async () => {
    state.role = "ADMIN";

    directory();

    const modal = await selectMember(
      "Bob Administrator",
    );

    expect(
      within(modal).queryByRole("button", {
        name: "Deactivate account",
      }),
    ).not.toBeInTheDocument();

    expect(
      state.updateStatus,
    ).not.toHaveBeenCalled();
  });


  it("requires confirmation before deactivation", async () => {
    directory();

    const modal = await selectMember(
      "Alice Employee",
    );

    vi.mocked(window.confirm)
      .mockReturnValue(false);

    fireEvent.click(
      within(modal).getByRole("button", {
        name: "Deactivate account",
      }),
    );

    expect(
      state.updateStatus,
    ).not.toHaveBeenCalled();
  });


  it("deactivates an employee and reloads the directory", async () => {
    directory();

    const modal = await selectMember(
      "Alice Employee",
    );

    state.getUsers.mockResolvedValue({
      items: [
        {
          ...employee,
          is_active: false,
        },
        administrator,
      ],

      total: 2,

      page: 1,

      page_size: 10,
    });

    fireEvent.click(
      within(modal).getByRole("button", {
        name: "Deactivate account",
      }),
    );

    expect(
      state.updateStatus,
    ).toHaveBeenCalledWith(
      "employee-1",
      { is_active: false },
    );

    await waitFor(() => {
      expect(
        state.getUsers.mock.calls.length,
      ).toBeGreaterThan(1);
    });

    expect(
      await screen.findByRole("button", {
        name: "Activate account",
      }),
    ).toBeInTheDocument();
  });


  it("shows a directory loading failure and supports retry", async () => {
    state.getUsers.mockRejectedValueOnce(
      new Error("Directory unavailable"),
    );

    directory();

    expect(
      await screen.findByRole("alert"),
    ).toHaveTextContent(
      "Directory unavailable",
    );

    fireEvent.click(
      screen.getByRole("button", {
        name: "Retry",
      }),
    );

    expect(
      await screen.findByText(
        "Alice Employee",
      ),
    ).toBeInTheDocument();
  });

  it("validates and creates a Manager account, then shows temporary credentials", async () => {
    state.createEmployee.mockResolvedValue({
      id: "mgr-1",
      company_id: "company-1",
      full_name: "Mona Manager",
      email: "mona@example.test",
      role: "MANAGER",
      approval_limit: "25000.00",
      is_active: true,
      created_at: "2026-12-20T10:00:00Z",
      temporary_password: "OneTimeTempPassword!2026",
    });

    directory();
    await screen.findByText("Alice Employee");

    fireEvent.click(screen.getByRole("button", { name: "Add Employee" }));
    fireEvent.click(screen.getByRole("button", { name: "Create Account" }));
    expect(
      screen.getByText("Name must contain 2–150 characters."),
    ).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Full Name"), {
      target: { value: "  Mona Manager  " },
    });
    fireEvent.change(screen.getByLabelText("Email Address"), {
      target: { value: "MONA@EXAMPLE.TEST" },
    });
    fireEvent.change(screen.getByLabelText("Role"), {
      target: { value: "MANAGER" },
    });
    fireEvent.change(screen.getByLabelText("Approval limit"), {
      target: { value: "25000.00" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Create Account" }));

    expect(state.createEmployee).toHaveBeenCalledWith({
      full_name: "Mona Manager",
      email: "mona@example.test",
      role: "MANAGER",
      approval_limit: "25000.00",
    });

    expect(
      await screen.findByDisplayValue("OneTimeTempPassword!2026"),
    ).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Done" }));
  });

  it("edits an employee account, resets password, and revokes sessions", async () => {
    state.updateEmployee.mockResolvedValue({
      ...employee,
      full_name: "Alice Senior Manager",
      role: "MANAGER",
      approval_limit: "15000",
    });
    state.resetEmployeePassword.mockResolvedValue({
      temporary_password: "ResetTempPassword!99",
    });
    state.revokeEmployeeSessions.mockResolvedValue(undefined);

    directory();
    const modal = await selectMember("Alice Employee");

    fireEvent.click(
      within(modal).getByRole("button", { name: "Edit account" }),
    );
    fireEvent.change(within(modal).getByLabelText("Full name"), {
      target: { value: "Alice Senior Manager" },
    });
    fireEvent.change(within(modal).getByLabelText("Role"), {
      target: { value: "MANAGER" },
    });
    fireEvent.change(within(modal).getByLabelText("Approval limit"), {
      target: { value: "15000" },
    });
    fireEvent.click(
      within(modal).getByRole("button", { name: "Save changes" }),
    );

    await waitFor(() => {
      expect(state.updateEmployee).toHaveBeenCalledWith("employee-1", {
        full_name: "Alice Senior Manager",
        role: "MANAGER",
        approval_limit: "15000",
      });
    });

    const revokeBtn = await within(modal).findByRole("button", {
      name: "Revoke all sessions",
    });
    await waitFor(() => expect(revokeBtn).toBeEnabled());
    fireEvent.click(revokeBtn);
    await waitFor(() => {
      expect(state.revokeEmployeeSessions).toHaveBeenCalledWith("employee-1");
    });

    const resetBtn = within(modal).getByRole("button", {
      name: "Reset password",
    });
    await waitFor(() => expect(resetBtn).toBeEnabled());
    fireEvent.click(resetBtn);
    expect(
      await screen.findByDisplayValue("ResetTempPassword!99"),
    ).toBeInTheDocument();
  });

});


describe("Account profile and security preferences", () => {

  beforeEach(() => {
    state.role = "EMPLOYEE";
  });


  it("loads profile and notification preferences", async () => {
    render(<AccountPanel />);

    expect(
      await screen.findByRole("heading", {
        name: "My profile",
      }),
    ).toBeInTheDocument();

    expect(api).toHaveBeenCalledWith(
      "/account/profile",

      expect.objectContaining({
        requiresAuth: true,
      }),
    );

    expect(api).toHaveBeenCalledWith(
      "/account/notification-preferences",

      expect.objectContaining({
        requiresAuth: true,
      }),
    );
  });


  it("keeps mandatory security notifications enabled", async () => {
    render(<AccountPanel />);

    const security =
      await screen.findByRole(
        "checkbox",
        {
          name: "Security events (required)",
        },
      );

    expect(security).toBeChecked();

    expect(security).toBeDisabled();

    expect(
      api.mock.calls.some(
        ([, options]) =>
          options?.method === "PUT",
      ),
    ).toBe(false);
  });


  it("allows changes to nonmandatory notifications", async () => {
    render(<AccountPanel />);

    const checkbox =
      await screen.findByRole(
        "checkbox",
        {
          name: "Processing completed",
        },
      );

    fireEvent.click(checkbox);

    expect(api).toHaveBeenCalledWith(
      "/account/notification-preferences",
      {
        method: "PUT",
        requiresAuth: true,

        body: {
          event_code: "N1",
          in_app_enabled: false,
        },
      },
    );

    await waitFor(() => {
      expect(checkbox).not.toBeChecked();
    });
  });


  it("saves profile changes and refreshes the current user", async () => {
    render(<AccountPanel />);

    const input =
      await screen.findByLabelText(
        "Full name",
      );

    fireEvent.change(input, {
      target: {
        value: "  Updated Name  ",
      },
    });

    fireEvent.click(
      screen.getByRole("button", {
        name: "Save profile",
      }),
    );

    expect(api).toHaveBeenCalledWith(
      "/account/profile",

      expect.objectContaining({
        method: "PATCH",
        requiresAuth: true,

        body: expect.objectContaining({
          full_name: "Updated Name",
        }),
      }),
    );

    await waitFor(() => {
      expect(
        state.refreshUser,
      ).toHaveBeenCalledTimes(1);
    });
  });

});