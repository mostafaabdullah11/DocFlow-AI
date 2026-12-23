import {
  fireEvent,
  render,
  screen,
  within,
} from "@testing-library/react";

import {
  MemoryRouter,
  Route,
  Routes,
  useLocation,
} from "react-router-dom";

import {
  beforeEach,
  describe,
  expect,
  it,
  vi,
} from "vitest";

import type {
  User,
  UserRole,
} from "../../types/auth";

import ProtectedRoute from "../auth/ProtectedRoute";
import AriesWorkspace from "./AriesWorkspace";


const state = vi.hoisted(() => ({
  user: null as User | null,
  authenticated: true,
  initializing: false,
  logout: vi.fn(),
  confirmSignOut: vi.fn(() => true),
}));


vi.mock("../../context/AuthContext", () => ({
  useAuth: () => ({
    user: state.user,
    isAuthenticated: state.authenticated,
    isInitializing: state.initializing,
    isAdmin: ["OWNER", "ADMIN"].includes(
      state.user?.role ?? "",
    ),
    logout: state.logout,
  }),
}));


vi.mock("../../services/workspaceService", () => ({
  workspaceMode: "live",
  isLiveWorkspace: true,
}));


vi.mock("../workspace/NotificationBell", () => ({
  default: () => <span>Local alerts</span>,
}));


vi.mock("../workspace/LiveNotificationBell", () => ({
  default: () => <span>Live alerts</span>,
}));


vi.mock("../../hooks/useUnsavedChanges", () => ({
  confirmSignOut: state.confirmSignOut,
}));


function user(role: UserRole): User {
  return {
    id: "user-1",
    company_id: "company-1",
    full_name: "Alice Example",
    email: "alice@example.test",
    role,
    is_active: true,
    created_at: null,
    permissions: role === "EMPLOYEE" ? [] : ["exports:create"],
  };
}


beforeEach(() => {
  state.user = user("EMPLOYEE");

  state.authenticated = true;

  state.initializing = false;

  state.logout.mockReset();

  state.confirmSignOut
    .mockReset()
    .mockReturnValue(true);
});


function LocationProbe() {
  const location = useLocation();

  return (
    <>
      <output data-testid="location">
        {location.pathname}
        {location.search}
        {location.hash}
      </output>

      <output data-testid="return-path">
        {location.state?.from ?? ""}
      </output>
    </>
  );
}


function workspace(path = "/dashboard") {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <AriesWorkspace
        active="dashboard"
        title="Dashboard"
      >
        <p>Workspace content</p>

        <LocationProbe />
      </AriesWorkspace>
    </MemoryRouter>,
  );
}


function guard(
  path = "/private?tab=security#details",
) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <Routes>
        <Route
          element={
            <ProtectedRoute
              allowedRoles={[
                "OWNER",
                "ADMIN",
              ]}
            />
          }
        >
          <Route
            path="/private"
            element={<p>Private content</p>}
          />
        </Route>

        <Route
          path="/login"
          element={<LocationProbe />}
        />

        <Route
          path="/home"
          element={<LocationProbe />}
        />

        <Route
          path="/redirect"
          element={
            <ProtectedRoute
              allowedRoles={["OWNER"]}
              forbiddenRedirectTo="/home"
            >
              <p>Owner content</p>
            </ProtectedRoute>
          }
        />
      </Routes>
    </MemoryRouter>,
  );
}


describe("Live workspace navigation", () => {

  it.each([
    "OWNER",
    "ADMIN",
    "MANAGER",
    "EMPLOYEE",
  ] as const)(
    "displays only permitted navigation for %s",
    role => {
      state.user = user(role);

      workspace();

      const nav = within(
        screen.getByRole("navigation", {
          name: "Main navigation",
        }),
      );

      const privileged =
        role === "OWNER" || role === "ADMIN";

      for (const label of [
        "Team Management",
        "Email Inbox",
      ]) {
        const item = nav.queryByRole(
          "button",
          { name: label },
        );

        if (privileged) {
          expect(item).toBeInTheDocument();
        } else {
          expect(item).not.toBeInTheDocument();
        }
      }

      const exportItem = nav.queryByRole("button", { name: "Export Center" });
      if (role === "EMPLOYEE") {
        expect(exportItem).not.toBeInTheDocument();
      } else {
        expect(exportItem).toBeInTheDocument();
      }

      expect(
        nav.getByRole("button", {
          name: "Business Workspace",
        }),
      ).toBeInTheDocument();

      expect(
        nav.queryByRole("button", {
          name: "Financial Operations",
        }),
      ).not.toBeInTheDocument();

      expect(
        screen.getByText("Live alerts"),
      ).toBeInTheDocument();

      expect(
        screen.queryByText("Local alerts"),
      ).not.toBeInTheDocument();
    },
  );


  it(
    "navigates to the review bucket and updates the selected item",
    async () => {
      workspace();

      const review = screen.getByRole(
        "button",
        { name: "AI Review Workspace" },
      );

      fireEvent.click(review);

      expect(
        await screen.findByText(
          "/documents?bucket=review",
        ),
      ).toBeInTheDocument();

      expect(review).toHaveAttribute(
        "aria-current",
        "page",
      );

      expect(
        screen.getByRole("button", {
          name: "My Documents",
        }),
      ).not.toHaveAttribute("aria-current");
    },
  );


  it(
    "retains bucket filters, encodes search and resets pagination",
    async () => {
      workspace(
        "/documents?bucket=review&page=3",
      );

      fireEvent.change(
        screen.getByRole("searchbox", {
          name: "Search documents",
        }),
        {
          target: {
            value: "  A&B  ",
          },
        },
      );

      fireEvent.submit(
        screen.getByRole("search"),
      );

      expect(
        await screen.findByText(
          "/documents?bucket=review&search=A%26B",
        ),
      ).toBeInTheDocument();
    },
  );


  it("closes mobile navigation on Escape", () => {
    workspace();

    const toggle = screen.getByRole(
      "button",
      {
        name: "Open navigation",
      },
    );

    fireEvent.click(toggle);

    expect(toggle).toHaveAttribute(
      "aria-expanded",
      "true",
    );

    fireEvent.keyDown(document, {
      key: "Escape",
    });

    expect(toggle).toHaveAttribute(
      "aria-expanded",
      "false",
    );
  });


  it(
    "does not sign out when the unsaved changes confirmation is cancelled",
    () => {
      state.confirmSignOut.mockReturnValue(false);

      workspace();

      fireEvent.click(
        screen.getByRole("button", {
          name: "Sign out",
        }),
      );

      expect(
        state.logout,
      ).not.toHaveBeenCalled();

      expect(
        screen.getByTestId("location"),
      ).toHaveTextContent("/dashboard");
    },
  );


  it(
    "signs out and navigates to login when confirmed",
    async () => {
      workspace();

      fireEvent.click(
        screen.getByRole("button", {
          name: "Sign out",
        }),
      );

      expect(
        state.logout,
      ).toHaveBeenCalledTimes(1);

      expect(
        await screen.findByText("/login"),
      ).toBeInTheDocument();
    },
  );

});


describe("Protected route access", () => {

  it(
    "waits for session initialization without exposing content",
    () => {
      state.initializing = true;

      guard();

      expect(
        screen.getByRole("status"),
      ).toHaveTextContent(
        "Checking your session",
      );

      expect(
        screen.queryByText("Private content"),
      ).not.toBeInTheDocument();
    },
  );


  it(
    "redirects guests to login with the original URL",
    async () => {
      state.authenticated = false;

      state.user = null;

      guard();

      expect(
        await screen.findByText("/login"),
      ).toBeInTheDocument();

      expect(
        screen.getByTestId("return-path"),
      ).toHaveTextContent(
        "/private?tab=security#details",
      );
    },
  );


  it.each([
    "OWNER",
    "ADMIN",
  ] as const)(
    "allows active %s through nested routes",
    role => {
      state.user = user(role);

      guard();

      expect(
        screen.getByText("Private content"),
      ).toBeInTheDocument();
    },
  );


  it.each([
    "MANAGER",
    "EMPLOYEE",
  ] as const)(
    "denies direct access for %s",
    role => {
      state.user = user(role);

      guard();

      expect(
        screen.getByRole("alert"),
      ).toHaveTextContent("Error 403");

      expect(
        screen.queryByText("Private content"),
      ).not.toBeInTheDocument();
    },
  );


  it(
    "denies inactive owners even with the required role",
    () => {
      state.user = {
        ...user("OWNER"),
        is_active: false,
      };

      guard();

      expect(
        screen.getByRole("alert"),
      ).toHaveTextContent(
        "Your account is inactive",
      );

      expect(
        screen.queryByText("Private content"),
      ).not.toBeInTheDocument();
    },
  );


  it(
    "supports explicit forbidden redirects",
    async () => {
      guard("/redirect");

      expect(
        await screen.findByText("/home"),
      ).toBeInTheDocument();

      expect(
        screen.queryByText("Owner content"),
      ).not.toBeInTheDocument();
    },
  );


  it(
    "renders explicit children for the allowed owner",
    () => {
      state.user = user("OWNER");

      guard("/redirect");

      expect(
        screen.getByText("Owner content"),
      ).toBeInTheDocument();
    },
  );

});