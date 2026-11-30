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

import type {
  User,
  LoginRequest,
  LoginResponse,
  RegisterCompanyRequest,
  RegisterCompanyResponse,
} from "../types/auth";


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
  ) => Promise<LoginResponse>;

  registerCompany: (
    data: RegisterCompanyRequest,
  ) => Promise<RegisterCompanyResponse>;

  logout: () => void;

  refreshCurrentUser: () => Promise<User | null>;

  clearError: () => void;

}


export const AuthContext =
  createContext<AuthContextValue | undefined>(
    undefined,
  );


const message = (error: unknown) =>

  error instanceof Error
  && error.message.trim()

    ? error.message

    : "An unexpected error occurred.";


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


  const clearError = useCallback(() => {

    setError(null);

  }, []);


  const logout = useCallback(() => {

    authService.logout();

    setUser(null);

    setError(null);

    setIsLoading(false);

  }, []);


  useEffect(() =>

    subscribeSessionExpired(() => {

      setUser(null);

      setIsLoading(false);

      setIsInitializing(false);

      setError(SESSION_EXPIRED_MESSAGE);

    }),

  []);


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


  const login = useCallback(
    async (credentials: LoginRequest) => {

      setIsLoading(true);

      setError(null);

      try {

        const response =
          await authService.login(credentials);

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


  const isAuthenticated =
    user !== null
    && Boolean(getAccessToken());

  const isAdmin =
    isAuthenticated
    && user?.role === "ADMIN";

  const isEmployee =
    isAuthenticated
    && user?.role === "EMPLOYEE";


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
    ],

  );


  return (

    <AuthContext.Provider value={contextValue}>

      {children}

    </AuthContext.Provider>

  );

}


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