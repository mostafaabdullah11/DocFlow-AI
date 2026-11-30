import {
  BrowserRouter,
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

import LiveUploadPage from "./pages/LiveUploadPage";
import LiveDocumentsPage from "./pages/LiveDocumentsPage";

import LocalDashboardPage from "./pages/LocalDashboardPage";
import LocalUploadPage from "./pages/LocalUploadPage";
import LocalDocumentsPage from "./pages/LocalDocumentsPage";
import LocalDocumentDetailsPage from "./pages/LocalDocumentDetailsPage";
import LocalExportPage from "./pages/LocalExportPage";

import Icon from "./components/common/Icon";
import Brand from "./components/common/Brand";


const mode = (
  import.meta as {
    env?: {
      VITE_DOCUMENTS_MODE?: string;
    };
  }
).env?.VITE_DOCUMENTS_MODE;


const localWorkspace =
  mode === "local";

const liveDocuments =
  mode === "live";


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
          Looks like this address doesn&apos;t exist.
          Let&apos;s get you back to where the good
          work happens.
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
            localWorkspace
              ? <LocalDashboardPage />
              : <DashboardPage />
          }
        />

        <Route
          path="/upload"
          element={
            localWorkspace
              ? <LocalUploadPage />
              : liveDocuments
                ? <LiveUploadPage />
                : <UploadPage />
          }
        />

        <Route
          path="/documents"
          element={
            localWorkspace
              ? <LocalDocumentsPage />
              : liveDocuments
                ? <LiveDocumentsPage />
                : <DocumentsPage />
          }
        />

        {localWorkspace && (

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

      </Route>

      <Route
        element={
          <ProtectedRoute
            allowedRoles={["ADMIN"]}
          />
        }
      >

        <Route
          path="/admin/users"
          element={<UsersPage />}
        />

      </Route>

      <Route
        path="*"
        element={<NotFound />}
      />

    </Routes>
  );
}


export default function App() {

  return (
    <BrowserRouter>

      <AuthProvider>

        <AppRoutes />

      </AuthProvider>

    </BrowserRouter>
  );
}