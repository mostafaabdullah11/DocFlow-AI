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

import Icon from "./components/common/Icon";
import Brand from "./components/common/Brand";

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
  const { isAuthenticated } = useAuth();

  const destination = isAuthenticated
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
          Looks like this address doesn&apos;t exist.
          Let&apos;s get you back to where the good
          work happens.
        </p>

        <Link
          className="df-btn df-btn--primary"
          to={destination}
        >
          Back to {isAuthenticated
            ? "dashboard"
            : "sign in"}

          <Icon name="arrow-right" size={17} />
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
          element={<DashboardPage />}
        />

        <Route
          path="/upload"
          element={<UploadPage />}
        />

        <Route
          path="/documents"
          element={<DocumentsPage />}
        />
      </Route>

      <Route
        element={
          <ProtectedRoute allowedRoles={["ADMIN"]} />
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