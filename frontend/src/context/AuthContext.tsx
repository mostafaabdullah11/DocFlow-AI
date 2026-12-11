
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
} from "react";

import type { ReactNode } from "react";

import authService from "../services/authService";

import {
  getAccessToken,
  getSessionVersion,
  subscribeSessionExpired,
  SESSION_EXPIRED_MESSAGE,
} from "../services/api";

import {
  isMFAChallenge,
  canManageUsers,
} from "../types/auth";

import type {
  User,
  LoginRequest,
  LoginResponse,
  LoginResult,
  RegisterCompanyRequest,
  RegisterCompanyResponse,
  MFAFinishLoginRequest,
  CompleteTemporaryPasswordRequest,
} from "../types/auth";


// ==========================================
// AUTH CONTEXT INTERFACE
// ==========================================

export interface AuthContextValue {

  user: User | null;

  isAuthenticated: boolean;

  isAdmin: boolean;

  isEmployee: boolean;

  isLoading: boolean;

  isInitializing: boolean;

  error: string | null;

  login: (
    credentials: LoginRequest,
  ) => Promise<LoginResult>;

  verifyMFALogin?: (
    data: MFAFinishLoginRequest,
  ) => Promise<LoginResponse>;

  completeTemporaryPassword?: (
    data: CompleteTemporaryPasswordRequest,
  ) => Promise<void>;

  registerCompany: (
    data: RegisterCompanyRequest,
  ) => Promise<RegisterCompanyResponse>;

  logout: () => void;

  refreshCurrentUser: () => Promise<User | null>;

  clearError: () => void;

}


// ==========================================
// CREATE CONTEXT
// ==========================================

export const AuthContext =
  createContext<AuthContextValue | undefined>(
    undefined,
  );


// ==========================================
// ERROR MESSAGE HELPER
// ==========================================

const message = (error: unknown) =>

  error instanceof Error
    && error.message.trim()

    ? error.message

    : "An unexpected error occurred.";


// ==========================================
// AUTH PROVIDER
// ==========================================

export function AuthProvider({
  children,
}: {
  children: ReactNode;
}) {

  const [user, setUser] =
    useState<User | null>(null);

  const [isLoading, setIsLoading] =
    useState(false);

  const [isInitializing, setIsInitializing] =
    useState(true);

  const [error, setError] =
    useState<string | null>(null);


  // ========================================
  // CLEAR ERROR
  // ========================================

  const clearError = useCallback(() => {

    setError(null);

  }, []);


  // ========================================
  // LOGOUT
  // ========================================

  const logout = useCallback(() => {

    authService.logout();

    setUser(null);

    setError(null);

    setIsLoading(false);

  }, []);


  // ========================================
  // SESSION EXPIRATION
  // ========================================

  useEffect(() =>

    subscribeSessionExpired(() => {

      setUser(null);

      setIsLoading(false);

      setIsInitializing(false);

      setError(SESSION_EXPIRED_MESSAGE);

    }),

    []);


  // ========================================
  // REFRESH CURRENT USER
  // ========================================

  const refreshCurrentUser =
    useCallback(async () => {

      if (!getAccessToken()) {

        setUser(null);

        return null;

      }

      const version = getSessionVersion();

      try {

        const current =
          await authService.getCurrentUser();

        if (version !== getSessionVersion()) {

          return null;

        }

        setUser(current);

        setError(null);

        return current;

      } catch (reason) {

        if (version === getSessionVersion()) {

          setError(message(reason));

        }

        throw reason;

      }

    }, []);


  // ========================================
  // INITIAL AUTHENTICATION CHECK
  // ========================================

  useEffect(() => {

    let active = true;

    const version = getSessionVersion();

    if (!getAccessToken()) {

      setIsInitializing(false);

      return;

    }

    authService.getCurrentUser()

      .then(current => {

        if (
          active
          && version === getSessionVersion()
        ) {

          setUser(current);

          setError(null);

        }

      })

      .catch(reason => {

        if (
          active
          && version === getSessionVersion()
        ) {

          setUser(null);

          setError(message(reason));

        }

      })

      .finally(() => {

        if (active) {

          setIsInitializing(false);

        }

      });

    return () => {

      active = false;

    };

  }, []);


  // ========================================
  // LOGIN
  // ========================================

  const login = useCallback(
    async (
      credentials: LoginRequest,
    ): Promise<LoginResult> => {

      setIsLoading(true);

      setError(null);

      try {

        const response =
          await authService.login(credentials);

        // An MFA challenge is not an
        // authenticated session.

        if (isMFAChallenge(response)) {

          setUser(null);

          return response;

        }

        // Authentication is complete.

        setUser(response.user);

        return response;

      } catch (reason) {

        setError(message(reason));

        throw reason;

      } finally {

        setIsLoading(false);

      }

    },
    [],
  );


  // ========================================
  // VERIFY MFA LOGIN
  // ========================================

  const verifyMFALogin = useCallback(
    async (
      data: MFAFinishLoginRequest,
    ): Promise<LoginResponse> => {

      setIsLoading(true);

      setError(null);

      try {

        const response =
          await authService.verifyMFALogin(data);

        setUser(response.user);

        return response;

      } catch (reason) {

        setError(message(reason));

        throw reason;

      } finally {

        setIsLoading(false);

      }

    },
    [],
  );


  // ========================================
  // COMPLETE TEMPORARY PASSWORD
  // ========================================

  const completeTemporaryPassword = useCallback(
    async (
      data: CompleteTemporaryPasswordRequest,
    ): Promise<void> => {

      setIsLoading(true);

      setError(null);

      try {

        await authService.completeTemporaryPassword(
          data,
        );

        // Changing a temporary password
        // does not authenticate the user.

        setUser(null);

      } catch (reason) {

        setError(message(reason));

        throw reason;

      } finally {

        setIsLoading(false);

      }

    },
    [],
  );


  // ========================================
  // REGISTER COMPANY
  // ========================================

  const registerCompany = useCallback(
    async (data: RegisterCompanyRequest) => {

      setIsLoading(true);

      setError(null);

      try {

        return await authService.registerCompany(
          data,
        );

      } catch (reason) {

        setError(message(reason));

        throw reason;

      } finally {

        setIsLoading(false);

      }

    },
    [],
  );


  // ========================================
  // AUTHENTICATION & ROLE FLAGS
  // ========================================

  const isAuthenticated =
    user !== null
    && Boolean(getAccessToken());

  // Legacy administrative UI flag.
  // Both OWNER and ADMIN can manage users.

  const isAdmin =
    isAuthenticated
    && canManageUsers(user);

  const isEmployee =
    isAuthenticated
    && user?.role === "EMPLOYEE";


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

      verifyMFALogin,

      completeTemporaryPassword,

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
      verifyMFALogin,
      completeTemporaryPassword,
      registerCompany,
      logout,
      refreshCurrentUser,
      clearError,
    ],

  );


  // ========================================
  // CONTEXT PROVIDER
  // ========================================

  return (

    <AuthContext.Provider value={contextValue}>

      {children}

    </AuthContext.Provider>

  );

}


// ==========================================
// USE AUTH HOOK
// ==========================================

export function useAuth() {

  const context = useContext(AuthContext);

  if (!context) {

    throw new Error(
      "useAuth must be used inside AuthProvider.",
    );

  }

  return context;

}


export default AuthProvider;
