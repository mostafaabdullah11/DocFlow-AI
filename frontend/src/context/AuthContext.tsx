// ==========================================
// DOCFLOW AI - AUTH CONTEXT
// ==========================================
//
// Project: DocFlow AI
// Sprint: 1
//
// Purpose:
// Manage authentication state globally.
//
// Features:
// - Login
// - Register company
// - Logout
// - Current user
// - Authentication status
// - Role checks
// - Loading states
// - Error handling
// - Refresh current user
//
// ==========================================


// ==========================================
// REACT IMPORTS
// ==========================================

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
} from "react";

import type {
  ReactNode,
} from "react";


// ==========================================
// AUTH SERVICE IMPORTS
// ==========================================

import authService from "../services/authService";

import {
  getAccessToken,
} from "../services/api";


// ==========================================
// AUTH TYPES
// ==========================================

import type {
  User,
  LoginRequest,
  LoginResponse,
  RegisterCompanyRequest,
  RegisterCompanyResponse,
} from "../types/auth";


// ==========================================
// AUTH CONTEXT INTERFACE
// ==========================================

export interface AuthContextValue {

  // Current authenticated user

  user: User | null;


  // Authentication status

  isAuthenticated: boolean;


  // User permissions

  isAdmin: boolean;

  isEmployee: boolean;


  // Loading states

  isLoading: boolean;

  isInitializing: boolean;


  // Error state

  error: string | null;


  // Authentication actions

  login: (
    credentials: LoginRequest
  ) => Promise<LoginResponse>;


  registerCompany: (
    data: RegisterCompanyRequest
  ) => Promise<RegisterCompanyResponse>;


  logout: () => void;


  // Refresh current user

  refreshCurrentUser: () => Promise<User | null>;


  // Clear displayed error

  clearError: () => void;

}


// ==========================================
// PROVIDER PROPS
// ==========================================

interface AuthProviderProps {

  children: ReactNode;

}


// ==========================================
// CREATE AUTH CONTEXT
// ==========================================

export const AuthContext =
  createContext<AuthContextValue | undefined>(
    undefined
  );


// ==========================================
// ERROR MESSAGE HELPER
// ==========================================

function getErrorMessage(
  error: unknown
): string {

  if (
    error instanceof Error &&
    error.message.trim().length > 0
  ) {

    return error.message;

  }

  return "An unexpected error occurred.";

}


// ==========================================
// UNAUTHORIZED ERROR HELPER
// ==========================================
//
// Used to identify HTTP 401 errors.
//
// ==========================================

function isUnauthorizedError(
  error: unknown
): boolean {

  if (
    typeof error !== "object" ||
    error === null
  ) {

    return false;

  }

  if ("status" in error) {

    return error.status === 401;

  }

  return false;

}


// ==========================================
// AUTH PROVIDER
// ==========================================

export function AuthProvider({
  children,
}: AuthProviderProps) {


  // ========================================
  // USER STATE
  // ========================================

  const [user, setUser] =
    useState<User | null>(null);


  // ========================================
  // LOADING STATE
  // ========================================

  const [isLoading, setIsLoading] =
    useState<boolean>(false);


  // ========================================
  // INITIALIZATION STATE
  // ========================================

  const [
    isInitializing,
    setIsInitializing,
  ] = useState<boolean>(true);


  // ========================================
  // ERROR STATE
  // ========================================

  const [error, setError] =
    useState<string | null>(null);


  // ========================================
  // CLEAR ERROR
  // ========================================

  const clearError = useCallback((): void => {

    setError(null);

  }, []);


  // ========================================
  // LOGOUT
  // ========================================

  const logout = useCallback((): void => {

    // Clear token from API client

    authService.logout();


    // Clear current user

    setUser(null);


    // Clear existing errors

    setError(null);


    // Reset loading state

    setIsLoading(false);

  }, []);


  // ========================================
  // REFRESH CURRENT USER
  // ========================================

  const refreshCurrentUser =
    useCallback(async (): Promise<User | null> => {

      // Check whether a token exists

      const token = getAccessToken();

      if (!token) {

        setUser(null);

        return null;

      }

      try {

        // Request the authenticated user

        const currentUser =
          await authService.getCurrentUser();


        // Update user state

        setUser(currentUser);


        // Clear errors

        setError(null);


        return currentUser;

      } catch (requestError) {

        // Remove invalid authentication

        if (isUnauthorizedError(requestError)) {

          authService.logout();

          setUser(null);

        }


        // Save error message

        setError(
          getErrorMessage(requestError)
        );


        // Allow callers to handle errors

        throw requestError;

      }

    }, []);


  // ========================================
  // INITIAL AUTHENTICATION CHECK
  // ========================================
  //
  // If an access token is available,
  // attempt to retrieve the current user.
  //
  // Sprint 1 stores tokens in memory.
  // After a full page refresh, the
  // token will normally be unavailable.
  //
  // ========================================

  useEffect(() => {

    let isMounted = true;


    const initializeAuth = async (): Promise<void> => {

      // Check token

      const token = getAccessToken();


      // No token means no active session

      if (!token) {

        if (isMounted) {

          setUser(null);

          setIsInitializing(false);

        }

        return;

      }


      try {

        // Retrieve current user

        const currentUser =
          await authService.getCurrentUser();


        if (isMounted) {

          setUser(currentUser);

          setError(null);

        }

      } catch (requestError) {

        if (isMounted) {

          // Clear an invalid token

          if (isUnauthorizedError(requestError)) {

            authService.logout();

          }

          setUser(null);

          setError(
            getErrorMessage(requestError)
          );

        }

      } finally {

        if (isMounted) {

          setIsInitializing(false);

        }

      }

    };


    void initializeAuth();


    // Cleanup on unmount

    return () => {

      isMounted = false;

    };

  }, []);


  // ========================================
  // LOGIN
  // ========================================

  const login = useCallback(
    async (
      credentials: LoginRequest
    ): Promise<LoginResponse> => {

      // Start loading

      setIsLoading(true);

      setError(null);


      try {

        // Send login request

        const response =
          await authService.login(credentials);


        // Store authenticated user

        setUser(response.user);


        // Return complete response

        return response;

      } catch (requestError) {

        // Save error message

        setError(
          getErrorMessage(requestError)
        );


        // Preserve the error for the UI

        throw requestError;

      } finally {

        // Stop loading

        setIsLoading(false);

      }

    },
    []
  );


  // ========================================
  // REGISTER COMPANY
  // ========================================

  const registerCompany = useCallback(
    async (
      data: RegisterCompanyRequest
    ): Promise<RegisterCompanyResponse> => {

      // Start loading

      setIsLoading(true);

      setError(null);


      try {

        // Send registration request

        const response =
          await authService.registerCompany(data);


        // Registration does not
        // automatically log the user in.

        return response;

      } catch (requestError) {

        // Save error message

        setError(
          getErrorMessage(requestError)
        );


        throw requestError;

      } finally {

        // Stop loading

        setIsLoading(false);

      }

    },
    []
  );


  // ========================================
  // AUTHENTICATION STATUS
  // ========================================

  const isAuthenticated =
    user !== null &&
    Boolean(getAccessToken());


  // ========================================
  // ADMIN ROLE CHECK
  // ========================================

  const isAdmin =
    isAuthenticated &&
    user?.role === "ADMIN";


  // ========================================
  // EMPLOYEE ROLE CHECK
  // ========================================

  const isEmployee =
    isAuthenticated &&
    user?.role === "EMPLOYEE";


  // ========================================
  // CONTEXT VALUE
  // ========================================

  const contextValue = useMemo<AuthContextValue>(
    () => ({

      user,

      isAuthenticated,

      isAdmin,

      isEmployee,

      isLoading,

      isInitializing,

      error,

      login,

      registerCompany,

      logout,

      refreshCurrentUser,

      clearError,

    }),
    [

      user,

      isAuthenticated,

      isAdmin,

      isEmployee,

      isLoading,

      isInitializing,

      error,

      login,

      registerCompany,

      logout,

      refreshCurrentUser,

      clearError,

    ]
  );


  // ========================================
  // PROVIDE AUTHENTICATION STATE
  // ========================================

  return (

    <AuthContext.Provider value={contextValue}>

      {children}

    </AuthContext.Provider>

  );

}


// ==========================================
// CUSTOM AUTH HOOK
// ==========================================
//
// Allows components to access
// authentication information.
//
// Example:
//
// const { user, login, logout } = useAuth();
//
// ==========================================

export function useAuth(): AuthContextValue {

  const context = useContext(AuthContext);


  if (context === undefined) {

    throw new Error(
      "useAuth must be used inside AuthProvider."
    );

  }


  return context;

}


// ==========================================
// DEFAULT EXPORT
// ==========================================

export default AuthProvider;