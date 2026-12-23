import { useUiText } from "./context/LanguageContext";

import {
  lazy,
  Suspense,
  useCallback,
} from "react";

import type { ReactNode } from "react";

import {
  createBrowserRouter,
  RouterProvider,
  Link,
  Navigate,
  Route,
  Routes,
} from "react-router-dom";

import {
  AuthProvider,
  useAuth,
} from "./context/AuthContext";

import ProtectedRoute from "./components/auth/ProtectedRoute";

import LoginPage from "./pages/LoginPage";
import RegisterPage from "./pages/RegisterPage";
import SettingsPage from "./pages/SettingsPage";
import LegalPage from "./pages/LegalPage";
import { ThemeProvider } from "./context/ThemeContext";
import { LanguageProvider } from "./context/LanguageContext";

import Icon from "./components/common/Icon";
import Brand from "./components/common/Brand";

import {
  useWorkspaceResource,
} from "./components/workspace/WorkspaceUI";

import { apiRequest } from "./services/api";

import {
  isLiveWorkspace,
  workspaceMode,
} from "./services/workspaceService";

const DashboardPage = lazy(
  () => import("./pages/DashboardPage"),
);

const UsersPage = lazy(
  () => import("./pages/UsersPage"),
);

const UploadPage = lazy(
  () => import("./pages/UploadPage"),
);

const DocumentsPage = lazy(
  () => import("./pages/DocumentsPage"),
);

const RoleDashboardPage = lazy(() => import("./pages/RoleDashboardPage"));

const LocalDashboardPage = lazy(
  () => import("./pages/LocalDashboardPage"),
);

const LocalUploadPage = lazy(
  () => import("./pages/LocalUploadPage"),
);

const LocalDocumentsPage = lazy(
  () => import("./pages/LocalDocumentsPage"),
);

const LocalDocumentDetailsPage = lazy(
  () => import("./pages/LocalDocumentDetailsPage"),
);

const LocalExportPage = lazy(
  () => import("./pages/LocalExportPage"),
);

const DocumentReviewPage = lazy(
  () => import("./pages/DocumentReviewPage"),
);

const EmailInboxPage = lazy(
  () => import("./pages/EmailInboxPage"),
);

const FinancialOperationsPage = lazy(
  () => import("./pages/FinancialOperationsPage"),
);

const OrderIntelligencePage = lazy(
  () => import("./pages/OrderIntelligencePage"),
);

const BusinessWorkspacePage = lazy(
  () => import("./pages/BusinessWorkspacePage"),
);

const BusinessExtendedPage = lazy(
  () => import("./pages/BusinessExtendedPage"),
);

const LiveBusinessPage = lazy(
  () => import("./pages/LiveBusinessPage"),
);

const FinancialCopilot = lazy(
  () => import("./components/workspace/FinancialCopilot"),
);

const integratedWorkspace =
  workspaceMode === "local" ||
  workspaceMode === "live";

interface ReadinessResponse {
  status: string;

  storage: "memory" | "postgres";

  persistent: boolean;

  database?: string;

  schema?: string;
}

function WorkspaceConnectionGate({
  children,
}: {
  children: ReactNode;
}) {
  const uiText = useUiText();

  const load = useCallback(
    async (signal: AbortSignal) => {
      const response =
        await apiRequest<ReadinessResponse>(
          "/ready",
          {
            signal,
            timeoutMs: 20000,
          },
        );

      const expectedStorage =
        workspaceMode === "live"
          ? "postgres"
          : "memory";

      if (
        response.status !== "ready" ||
        response.storage !== expectedStorage ||
        (
          workspaceMode === "live" &&
          !response.persistent
        )
      ) {
        throw new Error(
          `Storage configuration mismatch. ` +
          `Expected ${expectedStorage}, ` +
          `received ${response.storage}.`,
        );
      }

      return response;
    },
    [],
  );

  const resource =
    useWorkspaceResource(load);

  if (resource.loading) {
    return (
      <div
        className="df-state-loading"
        role="status"
      >
        <div className="df-state-spinner" />{uiText("Checking workspace connection...")}</div>
    );
  }

  if (resource.error || !resource.data) {
    return (
      <main className="df-state-screen">
        <div className="df-state-card">
          <div className="df-state-icon">
            <Icon
              name="file"
              size={32}
            />
          </div>

          <Brand to="/" />

          <h1 style={{ marginTop: 27 }}>{uiText("Workspace unavailable")}</h1>

          <p role="alert">
            {resource.error ||
              "The backend is not ready."}
          </p>

          <p>
            Verify the backend connection,
            storage configuration and
            database migrations.
          </p>

          <button
            type="button"
            className="df-btn df-btn--primary"
            onClick={resource.refresh}
          >{uiText("Retry connection")}</button>
        </div>
      </main>
    );
  }

  return <>{children}</>;
}

function Home() {
  const uiText = useUiText();

  const {
    isAuthenticated,
    isInitializing,
  } = useAuth();

  if (isInitializing) {
    return (
      <div
        className="df-state-loading"
        role="status"
      >
        <div className="df-state-spinner" />{uiText("Preparing DocFlow AI...")}</div>
    );
  }

  return (
    <Navigate
      to={
        isAuthenticated
          ? "/dashboard"
          : "/login"
      }
      replace
    />
  );
}

function NotFound() {
  const { isAuthenticated } = useAuth();

  const destination =
    isAuthenticated
      ? "/dashboard"
      : "/login";

  return (
    <main className="df-state-screen">
      <div className="df-state-card">
        <div className="df-state-icon">
          <Icon
            name="file"
            size={32}
          />
        </div>

        <Brand to={destination} />

        <h1 style={{ marginTop: 27 }}>
          This page went missing.
        </h1>

        <p>
          This address does not exist.
          Return to your workspace.
        </p>

        <Link
          className="df-btn df-btn--primary"
          to={destination}
        >
          Back to {
            isAuthenticated
              ? "dashboard"
              : "sign in"
          }

          <Icon
            name="arrow-right"
            size={17}
          />
        </Link>
      </div>
    </main>
  );
}

function AppRoutes() {
  return (
    <Routes>
      <Route
        path="/"
        element={<Home />}
      />

      <Route
        path="/login"
        element={<LoginPage />}
      />

      <Route
        path="/register"
        element={<RegisterPage />}
      />

      <Route path="/privacy" element={<LegalPage kind="privacy" />} />
      <Route path="/terms" element={<LegalPage kind="terms" />} />

      {/* AUTHENTICATED WORKSPACE */}

      <Route element={<ProtectedRoute />}>
        <Route path="/settings" element={<SettingsPage />} />
        <Route
          path="/dashboard"
          element={
            isLiveWorkspace
              ? <RoleDashboardPage />
              : integratedWorkspace
              ? <LocalDashboardPage />
              : <DashboardPage />
          }
        />

        <Route
          path="/upload"
          element={
            integratedWorkspace
              ? <LocalUploadPage />
              : <UploadPage />
          }
        />

        <Route
          path="/documents"
          element={
            integratedWorkspace
              ? <LocalDocumentsPage />
              : <DocumentsPage />
          }
        />

        {/* DOCUMENT DETAILS AND EXPORTS */}

        {integratedWorkspace && (
          <>
            <Route
              path="/documents/:id"
              element={<LocalDocumentDetailsPage />}
            />

            <Route element={<ProtectedRoute requiredPermissions={
              ["exports:create"]
            } />}>
              <Route path="/export" element={<LocalExportPage />} />
            </Route>
          </>
        )}

        {/* LOCAL FINANCIAL OPERATIONS */}

        {workspaceMode === "local" && (
          <Route
            path="/operations"
            element={<FinancialOperationsPage />}
          />
        )}

        {/* LOCAL BUSINESS WORKSPACE */}

        {workspaceMode === "local" && (
          <>
            <Route
              path="/operations/business"
              element={<BusinessWorkspacePage />}
            />

            <Route
              path="/operations/business/extended"
              element={<BusinessExtendedPage />}
            />
          </>
        )}

        {/* POSTGRESQL BUSINESS WORKSPACE */}

        {isLiveWorkspace && (
          <Route
            path="/operations/business"
            element={<LiveBusinessPage />}
          />
        )}

        {/* EMAIL AND ETA INTEGRATIONS */}

        {isLiveWorkspace && (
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
              path="/email"
              element={<EmailInboxPage />}
            />
          </Route>
        )}

        {/* LIVE DOCUMENT REVIEW */}

        {isLiveWorkspace && (
          <Route
            path="/documents/:id/review"
            element={<DocumentReviewPage />}
          />
        )}
      </Route>

      {/* LOCAL INTELLIGENCE ADMINISTRATION */}

      <Route
        element={
          <ProtectedRoute
            allowedRoles={["ADMIN"]}
          />
        }
      >
        {workspaceMode === "local" && (
          <Route
            path="/operations/intelligence"
            element={<OrderIntelligencePage />}
          />
        )}
      </Route>

      {/* TEAM ADMINISTRATION */}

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
          path="/admin/users"
          element={<UsersPage />}
        />
      </Route>

      {/* FALLBACK ROUTE */}

      <Route
        path="*"
        element={<NotFound />}
      />
    </Routes>
  );
}

/* GLOBAL AUTHENTICATED COMPONENTS */

function GlobalWorkspaceFeatures() {
  const {
    user,
    isAuthenticated,
    isInitializing,
  } = useAuth();

  if (
    !isLiveWorkspace ||
    isInitializing ||
    !isAuthenticated ||
    !user
  ) {
    return null;
  }

  return (
    <FinancialCopilot
      key={
        `${user.company_id}:${user.id}:${user.role}`
      }
    />
  );
}

/* APPLICATION PROVIDERS */

function AuthenticatedApplication() {
  return (
    <AuthProvider>
      <LanguageProvider>
      <ThemeProvider>
      <Suspense
        fallback={
          <div
            className="df-state-loading"
            role="status"
          >
            <div className="df-state-spinner" />

            Loading workspace...
          </div>
        }
      >
        <AppRoutes />
      </Suspense>

      <Suspense fallback={null}>
        <GlobalWorkspaceFeatures />
      </Suspense>
      </ThemeProvider>
      </LanguageProvider>
    </AuthProvider>
  );
}

function ApplicationRoot() {
  return integratedWorkspace ? (
    <WorkspaceConnectionGate>
      <AuthenticatedApplication />
    </WorkspaceConnectionGate>
  ) : (
    <AuthenticatedApplication />
  );
}

const router = createBrowserRouter([
  {
    path: "*",
    element: <ApplicationRoot />,
  },
]);

export default function App() {
  return (
    <RouterProvider router={router} />
  );
}
