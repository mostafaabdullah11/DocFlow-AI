
import api, {
  setAccessToken,
  clearAccessToken,
} from "./api";

import {
  isMFAChallenge,
} from "../types/auth";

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


// ==========================================
// API ENDPOINTS
// ==========================================

const AUTH_ENDPOINTS = {
  REGISTER_COMPANY: "/auth/register-company",

  LOGIN: "/auth/login",

  CURRENT_USER: "/auth/me",

  USERS: "/users",

  INVITE_EMPLOYEE: "/users/invite",

  COMPLETE_TEMPORARY_PASSWORD:
    "/auth/complete-temporary-password",

  PROFILE: "/account/profile",

  CHANGE_PASSWORD: "/account/change-password",

  TRANSFER_OWNERSHIP:
    "/company/transfer-ownership",

  MFA_STATUS: "/auth/mfa/status",

  MFA_SETUP: "/auth/mfa/setup",

  MFA_ENABLE: "/auth/mfa/enable",

  MFA_DISABLE: "/auth/mfa/disable",

  MFA_VERIFY_LOGIN: "/auth/mfa/verify-login",
} as const;


// ==========================================
// VALIDATE AUTHENTICATION RESPONSE
// ==========================================

function validateLoginResponse(
  response: LoginResponse
): LoginResponse {

  if (
    !response.access_token ||
    response.token_type?.toLowerCase() !== "bearer" ||
    !response.user
  ) {
    throw new Error(
      "Invalid authentication response received from the server."
    );
  }

  return response;
}


// ==========================================
// REGISTER COMPANY
// Public endpoint
// ==========================================

export async function registerCompany(
  data: RegisterCompanyRequest
): Promise<RegisterCompanyResponse> {

  return api.post<RegisterCompanyResponse>(
    AUTH_ENDPOINTS.REGISTER_COMPANY,
    data
  );
}


// ==========================================
// LOGIN
// Public endpoint
// ==========================================

export async function login(
  credentials: LoginRequest
): Promise<LoginResult> {

  const response = await api.post<LoginResult>(
    AUTH_ENDPOINTS.LOGIN,
    credentials
  );

  // MFA authentication is not complete yet.
  // Do not store an access token.

  if (isMFAChallenge(response)) {

    if (!response.challenge_token) {
      throw new Error(
        "Invalid MFA challenge received from the server."
      );
    }

    clearAccessToken();

    return response;
  }

  const authenticated =
    validateLoginResponse(response);

  setAccessToken(authenticated.access_token);

  return authenticated;
}


// ==========================================
// COMPLETE MFA LOGIN
// Public endpoint
// ==========================================

export async function verifyMFALogin(
  data: MFAFinishLoginRequest
): Promise<LoginResponse> {

  const response = await api.post<LoginResponse>(
    AUTH_ENDPOINTS.MFA_VERIFY_LOGIN,
    data
  );

  const authenticated =
    validateLoginResponse(response);

  setAccessToken(authenticated.access_token);

  return authenticated;
}


// ==========================================
// CURRENT USER
// Protected endpoint
// ==========================================

export async function getCurrentUser():
  Promise<CurrentUserResponse> {

  return api.get<CurrentUserResponse>(
    AUTH_ENDPOINTS.CURRENT_USER,
    {
      requiresAuth: true,
    }
  );
}


// ==========================================
// CREATE EMPLOYEE
// OWNER / ADMIN
// ==========================================

export async function createEmployee(
  data: CreateEmployeeRequest
): Promise<CreateEmployeeResponse> {

  return api.post<CreateEmployeeResponse>(
    AUTH_ENDPOINTS.USERS,
    data,
    {
      requiresAuth: true,
    }
  );
}


// ==========================================
// INVITE EMPLOYEE
// OWNER / ADMIN
// ==========================================

export async function inviteEmployee(
  data: CreateEmployeeRequest
): Promise<CreateEmployeeResponse> {

  return api.post<CreateEmployeeResponse>(
    AUTH_ENDPOINTS.INVITE_EMPLOYEE,
    data,
    {
      requiresAuth: true,
    }
  );
}


// ==========================================
// GET COMPANY USERS
// Search, filtering and pagination
// ==========================================

export async function getCompanyUsers(
  filters: EmployeeListParams = {}
): Promise<UserListResponse> {

  const page = filters.page ?? 1;

  const pageSize = filters.page_size ?? 20;

  if (
    !Number.isInteger(page) ||
    page < 1
  ) {
    throw new Error(
      "Page must be a positive integer."
    );
  }

  if (
    !Number.isInteger(pageSize) ||
    pageSize < 1 ||
    pageSize > 100
  ) {
    throw new Error(
      "Page size must be between 1 and 100."
    );
  }

  const params = new URLSearchParams({
    page: String(page),
    page_size: String(pageSize),
  });

  const search = filters.search?.trim();

  if (search) {

    if (search.length > 150) {
      throw new Error(
        "Search must not exceed 150 characters."
      );
    }

    params.set("search", search);
  }

  if (filters.role) {
    params.set("role", filters.role);
  }

  if (filters.status) {
    params.set("status", filters.status);
  }

  return api.get<UserListResponse>(
    `${AUTH_ENDPOINTS.USERS}?${params.toString()}`,
    {
      requiresAuth: true,
    }
  );
}


// ==========================================
// GET EMPLOYEE DETAILS
// ==========================================

export async function getEmployee(
  userId: UUID
): Promise<EmployeeDetails> {

  return api.get<EmployeeDetails>(
    `${AUTH_ENDPOINTS.USERS}/${encodeURIComponent(userId)}`,
    {
      requiresAuth: true,
    }
  );
}


// ==========================================
// UPDATE EMPLOYEE
// ==========================================

export async function updateEmployee(
  userId: UUID,
  data: UpdateEmployeeRequest
): Promise<EmployeeDetails> {

  return api.patch<EmployeeDetails>(
    `${AUTH_ENDPOINTS.USERS}/${encodeURIComponent(userId)}`,
    data,
    {
      requiresAuth: true,
    }
  );
}


// ==========================================
// UPDATE EMPLOYEE ROLE
// ==========================================

export async function updateEmployeeRole(
  userId: UUID,
  data: UpdateEmployeeRoleRequest
): Promise<EmployeeDetails> {

  return api.patch<EmployeeDetails>(
    `${AUTH_ENDPOINTS.USERS}/${encodeURIComponent(userId)}/role`,
    data,
    {
      requiresAuth: true,
    }
  );
}


// ==========================================
// ACTIVATE / DEACTIVATE EMPLOYEE
// ==========================================

export async function updateEmployeeStatus(
  userId: UUID,
  data: UpdateEmployeeStatusRequest
): Promise<EmployeeDetails> {

  return api.patch<EmployeeDetails>(
    `${AUTH_ENDPOINTS.USERS}/${encodeURIComponent(userId)}/status`,
    data,
    {
      requiresAuth: true,
    }
  );
}


// ==========================================
// RESET EMPLOYEE PASSWORD
// ==========================================

export async function resetEmployeePassword(
  userId: UUID
): Promise<EmployeePasswordResetResponse> {

  return api.post<EmployeePasswordResetResponse>(
    `${AUTH_ENDPOINTS.USERS}/${encodeURIComponent(userId)}/reset-password`,
    undefined,
    {
      requiresAuth: true,
    }
  );
}


// ==========================================
// REVOKE EMPLOYEE SESSIONS
// ==========================================

export async function revokeEmployeeSessions(
  userId: UUID
): Promise<void> {

  await api.post<void>(
    `${AUTH_ENDPOINTS.USERS}/${encodeURIComponent(userId)}/revoke-sessions`,
    undefined,
    {
      requiresAuth: true,
    }
  );
}


// ==========================================
// COMPLETE TEMPORARY PASSWORD
// Public endpoint
// ==========================================

export async function completeTemporaryPassword(
  data: CompleteTemporaryPasswordRequest
): Promise<void> {

  await api.post<void>(
    AUTH_ENDPOINTS.COMPLETE_TEMPORARY_PASSWORD,
    data
  );

  // Password completion does not create
  // an authenticated session.
  // The user must log in again.

  clearAccessToken();
}


// ==========================================
// GET ACCOUNT PROFILE
// ==========================================

export async function getAccountProfile():
  Promise<AccountProfile> {

  return api.get<AccountProfile>(
    AUTH_ENDPOINTS.PROFILE,
    {
      requiresAuth: true,
    }
  );
}


// ==========================================
// UPDATE ACCOUNT PROFILE
// ==========================================

export async function updateAccountProfile(
  data: UpdateAccountProfileRequest
): Promise<AccountProfile> {

  return api.patch<AccountProfile>(
    AUTH_ENDPOINTS.PROFILE,
    data,
    {
      requiresAuth: true,
    }
  );
}


// ==========================================
// CHANGE ACCOUNT PASSWORD
// ==========================================

export async function changePassword(
  data: ChangePasswordRequest
): Promise<void> {

  await api.post<void>(
    AUTH_ENDPOINTS.CHANGE_PASSWORD,
    data,
    {
      requiresAuth: true,
    }
  );

  // Existing access and refresh sessions
  // are invalidated by the backend.

  clearAccessToken();
}


// ==========================================
// TRANSFER COMPANY OWNERSHIP
// OWNER only, password and MFA required
// ==========================================

export async function transferOwnership(
  data: TransferOwnershipRequest
): Promise<void> {

  await api.post<void>(
    AUTH_ENDPOINTS.TRANSFER_OWNERSHIP,
    data,
    {
      requiresAuth: true,
    }
  );

  // The previous owner's session
  // becomes invalid after the transfer.

  clearAccessToken();
}


// ==========================================
// GET MFA STATUS
// ==========================================

export async function getMFAStatus():
  Promise<MFAStatusResponse> {

  return api.get<MFAStatusResponse>(
    AUTH_ENDPOINTS.MFA_STATUS,
    {
      requiresAuth: true,
    }
  );
}


// ==========================================
// BEGIN MFA SETUP
// ==========================================

export async function setupMFA():
  Promise<MFASetupResponse> {

  return api.post<MFASetupResponse>(
    AUTH_ENDPOINTS.MFA_SETUP,
    undefined,
    {
      requiresAuth: true,
    }
  );
}


// ==========================================
// ENABLE MFA
// ==========================================

export async function enableMFA(
  data: MFACodeRequest
): Promise<void> {

  await api.post<void>(
    AUTH_ENDPOINTS.MFA_ENABLE,
    data,
    {
      requiresAuth: true,
    }
  );
}


// ==========================================
// DISABLE MFA
// ==========================================

export async function disableMFA(
  data: MFACodeRequest
): Promise<void> {

  await api.post<void>(
    AUTH_ENDPOINTS.MFA_DISABLE,
    data,
    {
      requiresAuth: true,
    }
  );
}


// ==========================================
// LOCAL LOGOUT
// ==========================================

export function logout(): void {

  clearAccessToken();
}


// ==========================================
// AUTH SERVICE
// ==========================================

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
