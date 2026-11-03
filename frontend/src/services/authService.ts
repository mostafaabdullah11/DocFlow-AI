
import api, {
  setAccessToken,
  clearAccessToken,
} from "./api";

import type {
  RegisterCompanyRequest,
  RegisterCompanyResponse,
  LoginRequest,
  LoginResponse,
  CurrentUserResponse,
  CreateEmployeeRequest,
  CreateEmployeeResponse,
  PaginationParams,
  UserListResponse,
} from "../types/auth";

// ==========================================
// API ENDPOINTS
// ==========================================

const AUTH_ENDPOINTS = {
  REGISTER_COMPANY: "/auth/register-company",
  LOGIN: "/auth/login",
  CURRENT_USER: "/auth/me",
  USERS: "/users",
} as const;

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
): Promise<LoginResponse> {
  const response = await api.post<LoginResponse>(
    AUTH_ENDPOINTS.LOGIN,
    credentials
  );

  if (
    !response.access_token ||
    response.token_type?.toLowerCase() !== "bearer"
  ) {
    throw new Error(
      "Invalid authentication response received from the server."
    );
  }

  setAccessToken(response.access_token);

  return response;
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
// ADMIN only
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
// GET COMPANY USERS
// ADMIN only
// ==========================================

export async function getCompanyUsers(
  pagination: Partial<PaginationParams> = {}
): Promise<UserListResponse> {
  const page = pagination.page ?? 1;

  const pageSize = pagination.page_size ?? 20;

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

  return api.get<UserListResponse>(
    `${AUTH_ENDPOINTS.USERS}?${params.toString()}`,
    {
      requiresAuth: true,
    }
  );
}

// ==========================================
// LOGOUT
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
  getCurrentUser,
  createEmployee,
  getCompanyUsers,
  logout,
};

export default authService;
