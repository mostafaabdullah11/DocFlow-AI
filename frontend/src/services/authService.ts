import api, {
    setAccessToken,
    clearAccessToken,
    logoutBrowserSession,
} from "./api";

import { isMFAChallenge } from "../types/auth";

import type {
    RegisterCompanyRequest,
    RegisterCompanyResponse,
    LoginRequest,
    LoginResponse,
    LoginResult,
    CurrentUserResponse,
    CreateEmployeeRequest,
    CreateEmployeeResponse,
    EmployeeDetails,
    EmployeeListParams,
    UserListResponse,
    UpdateEmployeeRequest,
    UpdateEmployeeRoleRequest,
    UpdateEmployeeStatusRequest,
    EmployeePasswordResetResponse,
    CompleteTemporaryPasswordRequest,
    ChangePasswordRequest,
    AccountProfile,
    UpdateAccountProfileRequest,
    TransferOwnershipRequest,
    MFAFinishLoginRequest,
    MFACodeRequest,
    MFASetupResponse,
    MFAStatusResponse,
    UUID,
} from "../types/auth";

const protectedRequest = {
    requiresAuth: true,
};

const employeePath = (id: UUID) =>
    `/users/${encodeURIComponent(id)}`;

function validateLoginResponse(
    response: LoginResponse,
): LoginResponse {
    if (
        !response.access_token
        || response.token_type?.toLowerCase() !== "bearer"
        || !response.user
    ) {
        throw new Error(
            "Invalid authentication response received from the server.",
        );
    }

    return response;
}

export async function registerCompany(
    data: RegisterCompanyRequest,
): Promise<RegisterCompanyResponse> {
    return api.post(
        "/auth/register-company",
        data,
    );
}

export async function login(
    credentials: LoginRequest,
): Promise<LoginResult> {
    const response = await api.post<LoginResult>(
        "/auth/login",
        credentials,
        {
            credentials: "include",
            cache: "no-store",
        },
    );

    if (isMFAChallenge(response) || "email_verification_required" in response) {
        if (!response.challenge_token) {
            throw new Error(
                "Invalid MFA challenge received from the server.",
            );
        }

        clearAccessToken();

        return response;
    }

    const authenticated =
        validateLoginResponse(response);

    setAccessToken(
        authenticated.access_token,
    );

    return authenticated;
}

export function verifySignInEmail(challenge_token: string, code: string) {
    return api.post<import("../types/auth").MFAChallengeResponse>(
        "/auth/email/verify", { challenge_token, code }, { credentials: "include", cache: "no-store" },
    );
}

export async function verifyMFALogin(
    data: MFAFinishLoginRequest,
): Promise<LoginResponse> {
    const response = await api.post<LoginResponse>(
        "/auth/mfa/verify-login",
        data,
        {
            credentials: "include",
            cache: "no-store",
        },
    );

    const authenticated =
        validateLoginResponse(response);

    setAccessToken(
        authenticated.access_token,
    );

    return authenticated;
}

export async function getCurrentUser():
    Promise<CurrentUserResponse> {
    return api.get(
        "/auth/me",
        protectedRequest,
    );
}

export async function createEmployee(
    data: CreateEmployeeRequest,
): Promise<CreateEmployeeResponse> {
    return api.post(
        "/users",
        data,
        protectedRequest,
    );
}

export async function inviteEmployee(
    data: CreateEmployeeRequest,
): Promise<CreateEmployeeResponse> {
    return api.post(
        "/users/invite",
        data,
        protectedRequest,
    );
}

export async function getCompanyUsers(
    filters: EmployeeListParams = {},
): Promise<UserListResponse> {
    const page = filters.page ?? 1;
    const pageSize = filters.page_size ?? 20;

    if (
        !Number.isInteger(page)
        || page < 1
    ) {
        throw new Error(
            "Page must be a positive integer.",
        );
    }

    if (
        !Number.isInteger(pageSize)
        || pageSize < 1
        || pageSize > 100
    ) {
        throw new Error(
            "Page size must be between 1 and 100.",
        );
    }

    const search = filters.search?.trim();

    if (search && search.length > 150) {
        throw new Error(
            "Search must not exceed 150 characters.",
        );
    }

    return api.get(
        "/users",
        {
            ...protectedRequest,
            query: {
                page,
                page_size: pageSize,
                search,
                role: filters.role,
                status: filters.status,
            },
        },
    );
}

export async function getEmployee(
    userId: UUID,
): Promise<EmployeeDetails> {
    return api.get(
        employeePath(userId),
        protectedRequest,
    );
}

export async function updateEmployee(
    userId: UUID,
    data: UpdateEmployeeRequest,
): Promise<EmployeeDetails> {
    return api.patch(
        employeePath(userId),
        data,
        protectedRequest,
    );
}

export async function updateEmployeeRole(
    userId: UUID,
    data: UpdateEmployeeRoleRequest,
): Promise<EmployeeDetails> {
    return api.patch(
        `${employeePath(userId)}/role`,
        data,
        protectedRequest,
    );
}

export async function updateEmployeeStatus(
    userId: UUID,
    data: UpdateEmployeeStatusRequest,
): Promise<EmployeeDetails> {
    return api.patch(
        `${employeePath(userId)}/status`,
        data,
        protectedRequest,
    );
}

export async function resetEmployeePassword(
    userId: UUID,
): Promise<EmployeePasswordResetResponse> {
    return api.post(
        `${employeePath(userId)}/reset-password`,
        undefined,
        protectedRequest,
    );
}

export async function revokeEmployeeSessions(
    userId: UUID,
): Promise<void> {
    await api.post(
        `${employeePath(userId)}/revoke-sessions`,
        undefined,
        protectedRequest,
    );
}

export async function completeTemporaryPassword(
    data: CompleteTemporaryPasswordRequest,
): Promise<void> {
    await api.post(
        "/auth/complete-temporary-password",
        data,
    );

    clearAccessToken();
}

export async function getAccountProfile():
    Promise<AccountProfile> {
    return api.get(
        "/account/profile",
        protectedRequest,
    );
}

export async function updateAccountProfile(
    data: UpdateAccountProfileRequest,
): Promise<AccountProfile> {
    return api.patch(
        "/account/profile",
        data,
        protectedRequest,
    );
}

export async function changePassword(
    data: ChangePasswordRequest,
): Promise<void> {
    await api.post(
        "/account/change-password",
        data,
        protectedRequest,
    );

    clearAccessToken();
}

export async function transferOwnership(
    data: TransferOwnershipRequest,
): Promise<void> {
    await api.post(
        "/company/transfer-ownership",
        data,
        protectedRequest,
    );

    clearAccessToken();
}

export async function getMFAStatus():
    Promise<MFAStatusResponse> {
    return api.get(
        "/auth/mfa/status",
        {
            ...protectedRequest,
            cache: "no-store",
        },
    );
}

export async function setupMFA():
    Promise<MFASetupResponse> {
    return api.post(
        "/auth/mfa/setup",
        undefined,
        {
            ...protectedRequest,
            cache: "no-store",
        },
    );
}

export async function enableMFA(
    data: MFACodeRequest,
): Promise<void> {
    await api.post(
        "/auth/mfa/enable",
        data,
        {
            ...protectedRequest,
            credentials: "include",
            cache: "no-store",
        },
    );
}

export async function disableMFA(
    data: MFACodeRequest & {
        password?: string;
    },
): Promise<void> {
    await api.post(
        "/auth/mfa/disable",
        data,
        {
            ...protectedRequest,
            credentials: "include",
            cache: "no-store",
        },
    );
}

export async function logout(): Promise<void> {
    await logoutBrowserSession();
}

export const authService = {
    registerCompany,
    login,
    verifyMFALogin,
    getCurrentUser,
    createEmployee,
    inviteEmployee,
    getCompanyUsers,
    getEmployee,
    updateEmployee,
    updateEmployeeRole,
    updateEmployeeStatus,
    resetEmployeePassword,
    revokeEmployeeSessions,
    completeTemporaryPassword,
    getAccountProfile,
    updateAccountProfile,
    changePassword,
    transferOwnership,
    getMFAStatus,
    setupMFA,
    enableMFA,
    disableMFA,
    logout,
};

export default authService;
