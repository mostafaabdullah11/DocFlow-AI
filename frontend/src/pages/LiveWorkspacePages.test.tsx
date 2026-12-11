
import type { ReactNode } from "react";

import {
  afterEach,
  describe,
  expect,
  it,
  vi,
} from "vitest";

import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";

import {
  MemoryRouter,
  Route,
  Routes,
} from "react-router-dom";

import LocalDocumentsPage from "./LocalDocumentsPage";
import LocalExportPage from "./LocalExportPage";

import {
  workspaceApi,
} from "../services/workspaceService";

import * as workspaceService
  from "../services/workspaceService";

import {
  AuthProvider,
  useAuth,
} from "../context/AuthContext";

import ProtectedRoute
  from "../components/auth/ProtectedRoute";

import authService
  from "../services/authService";

import {
  apiRequest,
  clearAccessToken,
  setAccessToken,
} from "../services/api";

import type {
  LocalDocument,
} from "../services/workspaceService";


vi.mock(
  "../components/layout/AriesWorkspace",
  () => ({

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

  }),
);


vi.mock(
  "../services/workspaceService",
  async importOriginal => {

    const actual = await importOriginal<
      typeof import("../services/workspaceService")
    >();

    return {

      ...actual,

      isLiveWorkspace: false,

      downloadBlob: vi.fn(),

    };

  },
);


afterEach(() => {

  cleanup();

  clearAccessToken();

  vi.restoreAllMocks();

  vi.unstubAllGlobals();

});


const user = {

  id: "user-100",

  company_id: "company-100",

  full_name: "Test Admin",

  email: "admin@example.org",

  role: "ADMIN" as const,

  is_active: true,

  created_at: null,

  permissions: [

    "documents:view",

    "documents:upload",

    "documents:review",

    "documents:approve",

    "exports:create",

    "users:manage",

    "company:settings",

    "profile:self",

  ],

};


function initializeSession() {

  setAccessToken("test-token");

  vi.spyOn(

    authService,

    "getCurrentUser",

  ).mockResolvedValue(user);

}


const document: LocalDocument = {

  document_id: "live-100",

  company_id: "company-100",

  uploaded_by: "user-100",

  document_type: "INVOICE",

  status: "PENDING_REVIEW",

  file_name: "server-invoice.pdf",

  content_type: "application/pdf",

  file_size: 100,

  page_count: 1,

  created_at: "2026-11-30T12:00:00Z",

  updated_at: "2026-11-30T12:00:00Z",

  extraction: null,

  is_fixture: false,

};


describe("Integrated workspace pages", () => {

  it(
    "renders server documents and passes filters to the backend service",
    async () => {

      initializeSession();

      const list = vi.spyOn(

        workspaceApi,

        "list",

      ).mockResolvedValue({

        items: [document],

        total: 1,

        page: 1,

        page_size: 5,

      });


      render(

        <MemoryRouter>

          <AuthProvider>

            <ProtectedRoute>

              <LocalDocumentsPage />

            </ProtectedRoute>

          </AuthProvider>

        </MemoryRouter>,

      );


      expect(

        await screen.findByText(
          "server-invoice.pdf",
        ),

      ).toBeTruthy();


      fireEvent.change(

        screen.getByLabelText("Search"),

        {
          target: {
            value: "Supplier A",
          },
        },

      );


      await waitFor(() =>

        expect(list).toHaveBeenLastCalledWith(

          expect.objectContaining({

            search: "Supplier A",

            page: 1,

          }),

          expect.any(AbortSignal),

        ),

      );

    },
  );


  it(
    "requests the selected export format and filters",
    async () => {

      initializeSession();

      const blob = new Blob(

        ["invoice,total"],

        { type: "text/csv" },

      );


      const exported = vi.spyOn(

        workspaceApi,

        "export",

      ).mockResolvedValue(blob);


      render(

        <MemoryRouter>

          <AuthProvider>

            <ProtectedRoute>

              <LocalExportPage />

            </ProtectedRoute>

          </AuthProvider>

        </MemoryRouter>,

      );


      fireEvent.click(

        await screen.findByRole(
          "button",
          {
            name: /CSV/,
          },
        ),

      );


      fireEvent.change(

        screen.getByLabelText("Supplier"),

        {

          target: {

            value: " Supplier A ",

          },

        },

      );


      fireEvent.click(

        screen.getByRole(
          "button",
          {
            name: "Download CSV",
          },
        ),

      );


      expect(

        await screen.findByText(
          "Export generated successfully.",
        ),

      ).toBeTruthy();


      expect(exported).toHaveBeenCalledWith(

        expect.objectContaining({

          format: "csv",

          supplier: "Supplier A",

        }),

      );


      expect(

        workspaceService.downloadBlob,

      ).toHaveBeenCalledWith(

        blob,

        expect.stringMatching(/\.csv$/),

      );

    },
  );


  it(
    "returns to login with an expiration message when a protected API responds 401",
    async () => {

      initializeSession();


      vi.stubGlobal(

        "fetch",

        vi.fn().mockResolvedValue(

          new Response(
            "{}",
            {
              status: 401,
            },
          ),

        ),

      );


      function LoginDestination() {

        const { error } = useAuth();

        return <p>{error}</p>;

      }


      render(

        <MemoryRouter
          initialEntries={["/dashboard"]}
        >

          <AuthProvider>

            <Routes>

              <Route
                path="/login"
                element={<LoginDestination />}
              />

              <Route
                element={<ProtectedRoute />}
              >

                <Route
                  path="/dashboard"
                  element={

                    <button
                      onClick={() => {

                        void apiRequest(

                          "/dashboard",

                          {
                            requiresAuth: true,
                          },

                        ).catch(() => {});

                      }}
                    >

                      Call protected API

                    </button>

                  }
                />

              </Route>

            </Routes>

          </AuthProvider>

        </MemoryRouter>,

      );


      fireEvent.click(

        await screen.findByRole(

          "button",

          {
            name: "Call protected API",
          },

        ),

      );


      expect(

        await screen.findByText(
          /Your session expired/,
        ),

      ).toBeTruthy();

    },
  );

});
