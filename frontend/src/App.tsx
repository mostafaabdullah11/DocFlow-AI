import { useCallback } from "react";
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
import DashboardPage from "./pages/DashboardPage";
import UsersPage from "./pages/UsersPage";
import UploadPage from "./pages/UploadPage";
import DocumentsPage from "./pages/DocumentsPage";

import LocalDashboardPage from "./pages/LocalDashboardPage";
import LocalUploadPage from "./pages/LocalUploadPage";
import LocalDocumentsPage from "./pages/LocalDocumentsPage";
import LocalDocumentDetailsPage from "./pages/LocalDocumentDetailsPage";
import LocalExportPage from "./pages/LocalExportPage";
import DocumentReviewPage from "./pages/DocumentReviewPage";
import EmailInboxPage from "./pages/EmailInboxPage";

import FinancialOperationsPage from "./pages/FinancialOperationsPage";
import OrderIntelligencePage from "./pages/OrderIntelligencePage";
import BusinessWorkspacePage from "./pages/BusinessWorkspacePage";
import BusinessExtendedPage from "./pages/BusinessExtendedPage";

import Icon from "./components/common/Icon";
import Brand from "./components/common/Brand";

import {
  useWorkspaceResource,
} from "./components/workspace/WorkspaceUI";

import {
  apiRequest,
} from "./services/api";

import {
  isLiveWorkspace,
  workspaceMode,
} from "./services/workspaceService";


const integratedWorkspace =
  workspaceMode === "local"
  || workspaceMode === "live";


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
        response.status !== "ready"

        || response.storage !== expectedStorage

        || (
          workspaceMode === "live"
          && !response.persistent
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

  const resource = useWorkspaceResource(load);

  if (resource.loading) {
    return (
      <div
        className="df-state-loading"
        role="status"
      >
        <div className="df-state-spinner" />
        Checking workspace connection...
      </div>
    );
  }

  if (resource.error || !resource.data) {
    return (
      <main className="df-state-screen">
        <div className="df-state-card">
          <div className="df-state-icon">
            <Icon name="file" size={32} />
          </div>

          <Brand to="/" />

          <h1 style={{ marginTop: 27 }}>
            Workspace unavailable
          </h1>

          <p role="alert">
            {resource.error || "The backend is not ready."}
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
          >
            Retry connection
          </button>
        </div>
      </main>
    );
  }

  return <>{children}</>;
}


function Home() {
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
        <div className="df-state-spinner" />
        Preparing DocFlow AI...
      </div>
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
  const {
    isAuthenticated,
  } = useAuth();

  const destination =
    isAuthenticated
      ? "/dashboard"
      : "/login";

  return (
    <main className="df-state-screen">
      <div className="df-state-card">
        <div className="df-state-icon">
          <Icon name="file" size={32} />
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

      <Route element={<ProtectedRoute />}>
        <Route
          path="/dashboard"
          element={
            integratedWorkspace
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

        {integratedWorkspace && (
          <>
            <Route
              path="/documents/:id"
              element={
                <LocalDocumentDetailsPage />
              }
            />

            <Route
              path="/export"
              element={
                <LocalExportPage />
              }
            />
          </>
        )}

        {workspaceMode === "local" && (
          <Route
            path="/operations"
            element={
              <FinancialOperationsPage />
            }
          />
        )}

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

        {isLiveWorkspace && (
          <Route element={<ProtectedRoute allowedRoles={["OWNER", "ADMIN"]} />}>
            <Route path="/email" element={<EmailInboxPage />} />
          </Route>
        )}

        {isLiveWorkspace && (
          <Route
            path="/documents/:id/review"
            element={
              <DocumentReviewPage />
            }
          />
        )}
      </Route>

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

      <Route element={<ProtectedRoute allowedRoles={["OWNER", "ADMIN"]} />}>
        <Route path="/admin/users" element={<UsersPage />} />
      </Route>

      <Route
        path="*"
        element={<NotFound />}
      />
    </Routes>
  );
}


function AuthenticatedApplication() {
  return (
    <AuthProvider>
      <AppRoutes />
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