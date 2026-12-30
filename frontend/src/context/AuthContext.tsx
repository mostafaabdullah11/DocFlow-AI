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
    clearAccessToken,
    refreshAccessToken,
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
        const pending = authService.logout();

        setUser(null);
        setError(null);
        setIsLoading(false);
        setIsInitializing(false);

        void pending.catch(() => {
            setError(
                "Signed out locally. Server session revocation could not be confirmed.",
            );
        });
    }, []);

    useEffect(() =>
        subscribeSessionExpired(() => {
            setUser(null);
            setIsLoading(false);
            setIsInitializing(false);
            setError(SESSION_EXPIRED_MESSAGE);
        }),
        [],
    );

    const refreshCurrentUser = useCallback(
        async () => {
            if (!getAccessToken()) {
                setUser(null);
                return null;
            }

            const version = getSessionVersion();

            try {
                const current =
                    await authService.getCurrentUser();

                if (
                    version !== getSessionVersion()
                ) return null;

                setUser(current);
                setError(null);

                return current;

            } catch (reason) {
                if (
                    version === getSessionVersion()
                ) {
                    setError(message(reason));
                }

                throw reason;
            }
        },
        [],
    );

    useEffect(() => {
        let active = true;

        const version = getSessionVersion();

        const ready = getAccessToken()

            ? Promise.resolve(getAccessToken())

            : refreshAccessToken();

        ready.then(token =>

            token

                ? authService.getCurrentUser()

                : null

        )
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
        async (
            credentials: LoginRequest,
        ): Promise<LoginResult> => {
            setIsLoading(true);
            setError(null);

            try {
                const response =
                    await authService.login(credentials);

                if (isMFAChallenge(response) || "email_verification_required" in response) {
                    setUser(null);

                    return response;
                }

                const version =
                    getSessionVersion();

                try {

                    const current =
                        await authService.getCurrentUser();

                    if (
                        version !== getSessionVersion()
                    ) {

                        throw new Error(
                            "Session changed. Sign in again.",
                        );

                    }

                    setUser(current);

                } catch (error) {

                    if (
                        version === getSessionVersion()
                    ) {

                        clearAccessToken();

                    }

                    throw error;

                }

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

    const verifyMFALogin = useCallback(
        async (
            data: MFAFinishLoginRequest,
        ): Promise<LoginResponse> => {
            setIsLoading(true);
            setError(null);

            try {
                const response =
                    await authService.verifyMFALogin(data);

                const version =
                    getSessionVersion();

                try {

                    const current =
                        await authService.getCurrentUser();

                    if (
                        version !== getSessionVersion()
                    ) {

                        throw new Error(
                            "Session changed. Sign in again.",
                        );

                    }

                    setUser(current);

                } catch (error) {

                    if (
                        version === getSessionVersion()
                    ) {

                        clearAccessToken();

                    }

                    throw error;

                }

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

    const registerCompany = useCallback(
        async (
            data: RegisterCompanyRequest,
        ) => {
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
        && canManageUsers(user);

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
