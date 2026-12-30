import type { ReactNode } from "react";
import {
  Link,
  Navigate,
  Outlet,
  useLocation,
} from "react-router-dom";

import { useAuth } from "../../context/AuthContext";
import { useUiText } from "../../context/LanguageContext";
import type { AccountRole } from "../../types/auth";
import {
  defaultAuthenticatedPath,
  hasPermission,
  isPlatformUser,
} from "../../types/auth";
import { V22Icon } from "../ui/V22Icons";

export interface ProtectedRouteProps {
  children?: ReactNode;
  allowedRoles?: readonly AccountRole[];
  requiredPermissions?: readonly string[];
  scope?: "tenant" | "platform";
  loginRedirectTo?: string;
  forbiddenRedirectTo?: string;
}

function AuthLoading() {
  const uiText = useUiText();

  return (
    <div
      className="min-h-screen w-full bg-[#F8FAFC] flex flex-col items-center justify-center gap-3 text-[#667085] text-[13.5px] font-medium"
      role="status"
      aria-live="polite"
    >
      <span className="w-8 h-8 rounded-full border-2 border-[#E2E8F0] border-t-[#1D63ED] spinner" />
      <p>{uiText("Checking your session...")}</p>
    </div>
  );
}

interface AccessDeniedProps {
  message: string;
  returnTo?: string;
  returnLabel?: string;
}

function AccessDenied({
  message,
  returnTo = "/dashboard",
  returnLabel = "Return to Dashboard",
}: AccessDeniedProps) {
  const uiText = useUiText();

  return (
    <main className="min-h-screen w-full bg-[#F8FAFC] flex items-center justify-center p-5">
      <div
        className="card-crisp max-w-[460px] w-full p-8 text-center view-enter"
        role="alert"
      >
        <div className="w-14 h-14 rounded-2xl bg-red-50 border border-red-200 text-red-600 flex items-center justify-center mx-auto">
          <V22Icon name="lock" size={26} />
        </div>
        <h2 className="mt-4 text-[11.5px] font-bold uppercase tracking-wider text-red-600">
          {uiText("Error 403")}
        </h2>
        <h1 className="mt-1.5 text-[21px] font-bold tracking-tight text-[#101828]">
          {uiText("Access Denied")}
        </h1>
        <p className="mt-2.5 text-[13.5px] text-[#667085] leading-relaxed">
          {uiText(message)}
        </p>
        <div className="mt-6 flex justify-center">
          <Link
            to={returnTo}
            className="px-4 py-2.5 rounded-xl bg-[#1D63ED] hover:bg-[#1D4ED8] text-white text-[13px] font-semibold transition"
          >
            {uiText(returnLabel)}
          </Link>
        </div>
      </div>
    </main>
  );
}

export function ProtectedRoute({
  children,
  allowedRoles,
  requiredPermissions,
  scope = "tenant",
  loginRedirectTo = "/login",
  forbiddenRedirectTo,
}: ProtectedRouteProps) {
  const { user, isAuthenticated, isInitializing } = useAuth();
  const location = useLocation();

  if (isInitializing) {
    return <AuthLoading />;
  }

  if (!isAuthenticated || user === null) {
    const requestedPath =
      location.pathname + location.search + location.hash;

    return (
      <Navigate
        to={loginRedirectTo}
        replace
        state={{ from: requestedPath }}
      />
    );
  }

  const fallbackHome = defaultAuthenticatedPath(user);
  const fallbackLabel = isPlatformUser(user)
    ? "Return to Platform Workspace"
    : "Return to Dashboard";

  if (!user.is_active) {
    return (
      <AccessDenied
        message={
          "Your account is inactive. Please contact your company administrator."
        }
        returnTo={fallbackHome}
        returnLabel={fallbackLabel}
      />
    );
  }

  const platformAccount = isPlatformUser(user);
  const scopeMatches =
    scope === "platform" ? platformAccount : !platformAccount;

  const hasRequiredRole =
    !allowedRoles ||
    allowedRoles.length === 0 ||
    allowedRoles.includes(user.role);

  if (
    !scopeMatches ||
    !hasRequiredRole ||
    (requiredPermissions &&
      !requiredPermissions.every((permission) =>
        hasPermission(user, permission),
      ))
  ) {
    if (forbiddenRedirectTo) {
      return <Navigate to={forbiddenRedirectTo} replace />;
    }

    return (
      <AccessDenied
        message={"You do not have permission to access this page."}
        returnTo={fallbackHome}
        returnLabel={fallbackLabel}
      />
    );
  }

  if (children !== undefined) {
    return <>{children}</>;
  }

  return <Outlet />;
}

export default ProtectedRoute;
