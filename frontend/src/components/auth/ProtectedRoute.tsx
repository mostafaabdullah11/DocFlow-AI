import { useUiText } from "../../context/LanguageContext";
// ==========================================
// DOCFLOW AI - PROTECTED ROUTE
// ==========================================
//
// Project: DocFlow AI
// Sprint: 1
//
// Purpose:
// Protect application routes based on:
//
// 1. Authentication status
// 2. User account status
// 3. User role
//
// Supported roles:
// - ADMIN
// - EMPLOYEE
//
// ==========================================


// ==========================================
// REACT IMPORTS
// ==========================================

import type {
  ReactNode,
} from "react";


// ==========================================
// REACT ROUTER IMPORTS
// ==========================================

import {
  Navigate,
  Outlet,
  useLocation,
} from "react-router-dom";


// ==========================================
// AUTH CONTEXT
// ==========================================

import {
  useAuth,
} from "../../context/AuthContext";


// ==========================================
// AUTH TYPES
// ==========================================

import type { UserRole } from "../../types/auth";
import { hasPermission } from "../../types/auth";


// ==========================================
// PROTECTED ROUTE PROPS
// ==========================================

export interface ProtectedRouteProps {

  // Optional child component

  children?: ReactNode;


  // Roles permitted to access the route

  allowedRoles?: readonly UserRole[];
  requiredPermissions?: readonly string[];


  // Redirect unauthenticated users

  loginRedirectTo?: string;


  // Optional redirect for forbidden access

  forbiddenRedirectTo?: string;

}


// ==========================================
// LOADING COMPONENT
// ==========================================

function AuthLoading() {
  const uiText = useUiText();


  return (

    <div
      className="auth-route-loading"
      role="status"
      aria-live="polite"
    >

      <p>{uiText("Checking your session...")}</p>

    </div>

  );

}


// ==========================================
// ACCESS DENIED COMPONENT
// ==========================================

interface AccessDeniedProps {

  message: string;

}

function AccessDenied({
  message,
}: AccessDeniedProps) {
  const uiText = useUiText();


  return (

    <div
      className="auth-access-denied"
      role="alert"
    >

      <h1>{uiText("Access Denied")}</h1>

      <h2>{uiText("Error 403")}</h2>

      <p>
        {message}
      </p>

    </div>

  );

}


// ==========================================
// PROTECTED ROUTE COMPONENT
// ==========================================

export function ProtectedRoute({

  children,

  allowedRoles,
  requiredPermissions,

  loginRedirectTo = "/login",

  forbiddenRedirectTo,

}: ProtectedRouteProps) {


  // ========================================
  // STEP 1: GET AUTHENTICATION STATE
  // ========================================

  const {

    user,

    isAuthenticated,

    isInitializing,

  } = useAuth();


  // ========================================
  // STEP 2: GET CURRENT LOCATION
  // ========================================

  const location = useLocation();


  // ========================================
  // STEP 3: WAIT FOR AUTH INITIALIZATION
  // ========================================

  if (isInitializing) {

    return <AuthLoading />;

  }


  // ========================================
  // STEP 4: CHECK AUTHENTICATION
  // ========================================

  if (
    !isAuthenticated ||
    user === null
  ) {

    // Save the originally requested path

    const requestedPath =
      location.pathname +
      location.search +
      location.hash;


    // Redirect to login page

    return (

      <Navigate
        to={loginRedirectTo}
        replace
        state={{
          from: requestedPath,
        }}
      />

    );

  }


  // ========================================
  // STEP 5: CHECK ACCOUNT STATUS
  // ========================================

  if (!user.is_active) {

    return (

      <AccessDenied
        message={
          "Your account is inactive. " +
          "Please contact your company administrator."
        }
      />

    );

  }


  // ========================================
  // STEP 6: CHECK USER ROLE
  // ========================================

  const hasRequiredRole =

    !allowedRoles ||

    allowedRoles.length === 0 ||

    allowedRoles.includes(user.role);


  if (

    !hasRequiredRole

    || (

      requiredPermissions

      && !requiredPermissions.every(

        permission => hasPermission(
          user,
          permission,
        ),

      )

    )

  ) {


    // ======================================
    // OPTIONAL FORBIDDEN REDIRECT
    // ======================================

    if (forbiddenRedirectTo) {

      return (

        <Navigate
          to={forbiddenRedirectTo}
          replace
        />

      );

    }


    // ======================================
    // DEFAULT ACCESS DENIED SCREEN
    // ======================================

    return (

      <AccessDenied
        message={
          "You do not have permission " +
          "to access this page."
        }
      />

    );

  }


  // ========================================
  // STEP 7: ALLOW ACCESS
  // ========================================

  // Render children if provided

  if (children !== undefined) {

    return (
      <>
        {children}
      </>
    );

  }


  // Otherwise render nested routes

  return <Outlet />;

}


// ==========================================
// DEFAULT EXPORT
// ==========================================

export default ProtectedRoute;