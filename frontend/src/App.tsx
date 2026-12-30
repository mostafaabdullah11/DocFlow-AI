import { lazy, Suspense, useCallback } from "react";
import type { ReactNode } from "react";
import {
  createBrowserRouter,
  RouterProvider,
  Link,
  Navigate,
  Route,
  Routes,
  useLocation,
} from "react-router-dom";

import { AuthProvider, useAuth } from "./context/AuthContext";
import { ThemeProvider } from "./context/ThemeContext";
import { LanguageProvider, useUiText } from "./context/LanguageContext";
import ProtectedRoute from "./components/auth/ProtectedRoute";
import Brand from "./components/common/Brand";
import { V22Icon } from "./components/ui/V22Icons";
import { V22LoadingScreen } from "./components/ui/Modal";
import { useWorkspaceResource } from "./components/workspace/WorkspaceUI";
import { apiRequest } from "./services/api";
import { defaultAuthenticatedPath, isPlatformUser } from "./types/auth";
import {
  isLiveWorkspace,
  workspaceMode,
} from "./services/workspaceService";

const LandingPage = lazy(() => import("./pages/LandingPage"));
const PlatformWorkspace = lazy(() => import("./pages/platform/PlatformWorkspace"));
const LoginPage = lazy(() => import("./pages/LoginPage"));
const RegisterPage = lazy(() => import("./pages/RegisterPage"));
const SettingsPage = lazy(() => import("./pages/SettingsPage"));
const LegalPage = lazy(() => import("./pages/LegalPage"));
const DashboardPage = lazy(() => import("./pages/DashboardPage"));
const UsersPage = lazy(() => import("./pages/UsersPage"));
const UploadPage = lazy(() => import("./pages/UploadPage"));
const DocumentsPage = lazy(() => import("./pages/DocumentsPage"));
const RoleDashboardPage = lazy(() => import("./pages/RoleDashboardPage"));
const LocalDashboardPage = lazy(() => import("./pages/LocalDashboardPage"));
const LocalUploadPage = lazy(() => import("./pages/LocalUploadPage"));
const LocalDocumentsPage = lazy(() => import("./pages/LocalDocumentsPage"));
const LocalDocumentDetailsPage = lazy(
  () => import("./pages/LocalDocumentDetailsPage"),
);
const LocalExportPage = lazy(() => import("./pages/LocalExportPage"));
const DocumentReviewPage = lazy(() => import("./pages/DocumentReviewPage"));
const EmailInboxPage = lazy(() => import("./pages/EmailInboxPage"));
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
const LiveBusinessPage = lazy(() => import("./pages/LiveBusinessPage"));
const FinancialCopilot = lazy(
  () => import("./components/workspace/FinancialCopilot"),
);

const integratedWorkspace =
  workspaceMode === "local" || workspaceMode === "live";

interface ReadinessResponse {
  status: string;
  storage: "memory" | "postgres";
  persistent: boolean;
  database?: string;
  schema?: string;
}

function WorkspaceConnectionGate({ children }: { children: ReactNode }) {
  const uiText = useUiText();

  const load = useCallback(async (signal: AbortSignal) => {
    const response = await apiRequest<ReadinessResponse>("/ready", {
      signal,
      timeoutMs: 20000,
    });

    const expectedStorage = workspaceMode === "live" ? "postgres" : "memory";

    if (
      response.status !== "ready" ||
      response.storage !== expectedStorage ||
      (workspaceMode === "live" && !response.persistent)
    ) {
      throw new Error(
        `Storage configuration mismatch. Expected ${expectedStorage}, received ${response.storage}.`,
      );
    }

    return response;
  }, []);

  const resource = useWorkspaceResource(load);

  if (resource.loading) {
    return (
      <V22LoadingScreen label={uiText("Checking workspace connection...")} />
    );
  }

  if (resource.error || !resource.data) {
    return (
      <main className="min-h-screen w-full bg-[#F8FAFC] flex items-center justify-center p-5">
        <div className="card-crisp max-w-[480px] w-full p-8 text-center view-enter">
          <div className="w-14 h-14 rounded-2xl bg-amber-50 border border-amber-200 text-amber-600 flex items-center justify-center mx-auto mb-5">
            <V22Icon name="alert" size={26} />
          </div>
          <div className="flex justify-center mb-4">
            <Brand to="/" />
          </div>
          <h1 className="text-[22px] font-bold tracking-tight text-[#101828]">
            {uiText("Workspace unavailable")}
          </h1>
          <p
            role="alert"
            className="mt-2.5 p-3 rounded-xl bg-red-50 border border-red-200 text-[13px] font-medium text-red-800"
          >
            {resource.error || uiText("The backend is not ready.")}
          </p>
          <p className="mt-3 text-[13px] text-[#667085] leading-relaxed">
            {uiText(
              "Verify the backend connection, storage configuration and database migrations.",
            )}
          </p>
          <button
            type="button"
            className="mt-6 w-full h-11 rounded-xl bg-[#1D63ED] hover:bg-[#1D4ED8] text-white text-[13.5px] font-semibold shadow-sm transition inline-flex items-center justify-center gap-2"
            onClick={resource.refresh}
          >
            <V22Icon name="refresh" size={16} />
            <span>{uiText("Retry connection")}</span>
          </button>
        </div>
      </main>
    );
  }

  return <>{children}</>;
}

function Home() {
  const { isAuthenticated, user } = useAuth();

  if (isAuthenticated) {
    return <Navigate to={defaultAuthenticatedPath(user)} replace />;
  }

  return <LandingPage />;
}

function NotFound() {
  const uiText = useUiText();
  const { isAuthenticated, user } = useAuth();
  const destination = isAuthenticated ? defaultAuthenticatedPath(user) : "/login";

  return (
    <main className="min-h-screen w-full bg-[#F8FAFC] flex items-center justify-center p-5">
      <div className="card-crisp max-w-[460px] w-full p-8 text-center view-enter">
        <div className="w-14 h-14 rounded-2xl bg-[#EFF6FF] border border-blue-200 text-[#1D63ED] flex items-center justify-center mx-auto mb-5">
          <V22Icon name="file" size={26} />
        </div>
        <div className="flex justify-center mb-4">
          <Brand to={destination} />
        </div>
        <div className="text-[11px] font-bold uppercase tracking-wider text-[#1D63ED]">
          Error 404
        </div>
        <h1 className="mt-1.5 text-[22px] font-bold tracking-tight text-[#101828]">
          {uiText("This page went missing.")}
        </h1>
        <p className="mt-2 text-[13.5px] text-[#667085] leading-relaxed">
          {uiText("This address does not exist. Return to your workspace.")}
        </p>
        <Link
          className="mt-6 h-11 px-5 rounded-xl bg-[#1D63ED] hover:bg-[#1D4ED8] text-white text-[13.5px] font-semibold inline-flex items-center justify-center gap-2 transition"
          to={destination}
        >
          <span>
            {isAuthenticated
              ? uiText("Back to dashboard")
              : uiText("Back to sign in")}
          </span>
          <V22Icon name="chevron-right" size={16} />
        </Link>
      </div>
    </main>
  );
}

function AppRoutes() {
  return (
    <Routes>
      <Route path="/" element={<Home />} />
      <Route path="/login" element={<LoginPage />} />
      <Route path="/register" element={<RegisterPage />} />
      <Route path="/privacy" element={<LegalPage kind="privacy" />} />
      <Route path="/terms" element={<LegalPage kind="terms" />} />

      <Route element={<ProtectedRoute scope="platform" />}>
        <Route path="/platform/*" element={<PlatformWorkspace />} />
      </Route>
      {/* AUTHENTICATED WORKSPACE */}
      <Route element={<ProtectedRoute />}>
        <Route path="/settings" element={<SettingsPage />} />
        <Route
          path="/dashboard"
          element={
            isLiveWorkspace ? (
              <RoleDashboardPage />
            ) : integratedWorkspace ? (
              <LocalDashboardPage />
            ) : (
              <DashboardPage />
            )
          }
        />

        <Route
          path="/upload"
          element={
            integratedWorkspace ? <LocalUploadPage /> : <UploadPage />
          }
        />

        <Route
          path="/documents"
          element={
            integratedWorkspace ? <LocalDocumentsPage /> : <DocumentsPage />
          }
        />

        {integratedWorkspace && (
          <>
            <Route
              path="/documents/:id"
              element={<LocalDocumentDetailsPage />}
            />

            <Route
              element={
                <ProtectedRoute requiredPermissions={["exports:create"]} />
              }
            >
              <Route path="/export" element={<LocalExportPage />} />
            </Route>
          </>
        )}

        {workspaceMode === "local" && (
          <Route path="/operations" element={<FinancialOperationsPage />} />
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
          <Route
            path="/operations/business"
            element={<LiveBusinessPage />}
          />
        )}

        {isLiveWorkspace && (
          <Route
            element={
              <ProtectedRoute allowedRoles={["OWNER", "ADMIN"]} />
            }
          >
            <Route path="/email" element={<EmailInboxPage />} />
          </Route>
        )}

        {isLiveWorkspace && (
          <Route
            path="/documents/:id/review"
            element={<DocumentReviewPage />}
          />
        )}
      </Route>

      {/* LOCAL INTELLIGENCE ADMINISTRATION */}
      <Route element={<ProtectedRoute allowedRoles={["ADMIN"]} />}>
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
          <ProtectedRoute allowedRoles={["OWNER", "ADMIN"]} />
        }
      >
        <Route path="/admin/users" element={<UsersPage />} />
      </Route>

      <Route path="*" element={<NotFound />} />
    </Routes>
  );
}

function GlobalWorkspaceFeatures() {
  const { user, isAuthenticated, isInitializing } = useAuth();

  if (!isLiveWorkspace || isInitializing || !isAuthenticated || !user || isPlatformUser(user)) {
    return null;
  }

  return (
    <FinancialCopilot
      key={`${user.company_id}:${user.id}:${user.role}`}
    />
  );
}

function RoutedContent() {
  const location = useLocation();
  const isPublicMarketing =
    location.pathname === "/" ||
    location.pathname === "/privacy" ||
    location.pathname === "/terms";

  const content = (
    <>
      <Suspense fallback={<V22LoadingScreen label="Loading workspace..." />}>
        <AppRoutes />
      </Suspense>

      <Suspense fallback={null}>
        <GlobalWorkspaceFeatures />
      </Suspense>
    </>
  );

  return integratedWorkspace && !isPublicMarketing ? (
    <WorkspaceConnectionGate>{content}</WorkspaceConnectionGate>
  ) : (
    content
  );
}

function ApplicationRoot() {
  return (
    <AuthProvider>
      <LanguageProvider>
        <ThemeProvider>
          <RoutedContent />
        </ThemeProvider>
      </LanguageProvider>
    </AuthProvider>
  );
}

const router = createBrowserRouter([
  {
    path: "*",
    element: <ApplicationRoot />,
  },
]);

export default function App() {
  return <RouterProvider router={router} />;
}
