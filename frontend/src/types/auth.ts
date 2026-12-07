/**
 * ============================================================
 * DOCFLOW AI - AUTHENTICATION TYPES
 * ============================================================
 *
 * Sprint 1 - Frontend
 *
 * This file defines the TypeScript contracts used by:
 *
 * - Company registration
 * - User login
 * - JWT authentication
 * - Current user profile
 * - Employee creation
 * - Company user listing
 * - API error handling
 * - Pagination
 * - Authentication state
 *
 * These types must remain consistent with:
 *
 * backend/app/schemas/auth.py
 * docs/api.md
 *
 * ============================================================
 */


/* ============================================================
   1. COMMON DATA TYPES
   ============================================================ */

/**
 * UUID values are represented as strings in JSON.
 */
export type UUID = string;


/**
 * The Backend returns datetime values
 * as ISO 8601 strings.
 *
 * Some fields may contain null.
 */
export type ISODateTimeString = string;


/* ============================================================
   2. USER ROLES
   ============================================================ */

/**
 * Supported user roles.
 *
 * ADMIN:
 *   Can manage employees and list company users.
 *
 * EMPLOYEE:
 *   Can access their own authenticated profile.
 */

export const USER_ROLES = {
  ADMIN: "ADMIN",
  EMPLOYEE: "EMPLOYEE",
} as const;


/**
 * Generates the union:
 *
 * "ADMIN" | "EMPLOYEE"
 */
export type UserRole =
  (typeof USER_ROLES)[keyof typeof USER_ROLES];


/* ============================================================
   3. COMPANY MODEL
   ============================================================ */

/**
 * Public company information.
 *
 * Matches:
 * backend/app/schemas/auth.py
 *
 * CompanyResponse
 */
export interface Company {
  id: UUID;

  name: string;

  created_at: ISODateTimeString | null;
}


/* ============================================================
   4. USER MODEL
   ============================================================ */

/**
 * Public user information.
 *
 * Matches:
 * UserResponse
 *
 * Security:
 * Passwords and password hashes must
 * never appear in this interface.
 */
export interface User {
  id: UUID;

  company_id: UUID;

  full_name: string;

  email: string;

  role: UserRole;

  is_active: boolean;

  created_at: ISODateTimeString | null;
}


/* ============================================================
   5. COMPANY REGISTRATION REQUEST
   ============================================================ */

/**
 * Request:
 *
 * POST /auth/register-company
 *
 * The Backend automatically creates
 * the initial ADMIN user.
 */
export interface RegisterCompanyRequest {
  company_name: string;

  admin_full_name: string;

  email: string;

  password: string;
}


/* ============================================================
   6. COMPANY REGISTRATION RESPONSE
   ============================================================ */

/**
 * Response:
 *
 * POST /auth/register-company
 *
 * HTTP 201 Created
 */
export interface RegisterCompanyResponse {
  company: Company;

  admin_user: User;
}


/* ============================================================
   7. LOGIN REQUEST
   ============================================================ */

/**
 * Request:
 *
 * POST /auth/login
 */
export interface LoginRequest {
  email: string;

  password: string;
}


/* ============================================================
   8. LOGIN RESPONSE
   ============================================================ */

/**
 * Response:
 *
 * POST /auth/login
 *
 * HTTP 200 OK
 *
 * The Backend returns a signed JWT.
 */
export interface LoginResponse {
  access_token: string;

  token_type: "bearer";

  user: User;
}


/* ============================================================
   9. CURRENT USER RESPONSE
   ============================================================ */

/**
 * Response:
 *
 * GET /auth/me
 *
 * Requires:
 * Authorization: Bearer <token>
 */
export type CurrentUserResponse = User;


/* ============================================================
   10. EMPLOYEE CREATION REQUEST
   ============================================================ */

/**
 * Request:
 *
 * POST /users
 *
 * ADMIN only.
 *
 * Important:
 *
 * The Frontend must not provide:
 *
 * - role
 * - company_id
 * - is_active
 *
 * The Backend assigns the company
 * and EMPLOYEE role automatically.
 */
export interface CreateEmployeeRequest {
  full_name: string;

  email: string;

  password: string;
}


/* ============================================================
   11. EMPLOYEE CREATION RESPONSE
   ============================================================ */

/**
 * Response:
 *
 * POST /users
 *
 * HTTP 201 Created
 */
export type CreateEmployeeResponse = User;


/* ============================================================
   12. PAGINATION PARAMETERS
   ============================================================ */

/**
 * Query parameters used by list endpoints.
 *
 * Defaults provided by the Backend:
 *
 * page = 1
 * page_size = 20
 *
 * Maximum page_size = 100
 */
export interface PaginationParams {
  page?: number;

  page_size?: number;
}


/* ============================================================
   13. PAGINATED RESPONSE
   ============================================================ */

/**
 * Generic pagination structure.
 *
 * T represents the item type.
 */
export interface PaginatedResponse<T> {
  items: T[];

  total: number;

  page: number;

  page_size: number;
}


/* ============================================================
   14. COMPANY USERS RESPONSE
   ============================================================ */

/**
 * Response:
 *
 * GET /users
 *
 * ADMIN only.
 */
export type UserListResponse = PaginatedResponse<User>;


/* ============================================================
   15. API ERROR DETAILS
   ============================================================ */

/**
 * Error information returned by the Backend.
 */
export interface APIErrorDetail {
  code: string;

  message: string;
}


/* ============================================================
   16. STANDARD API ERROR RESPONSE
   ============================================================ */

/**
 * All Backend errors follow:
 *
 * {
 *   "error": {
 *     "code": "...",
 *     "message": "..."
 *   }
 * }
 */
export interface APIErrorResponse {
  error: APIErrorDetail;
}


/* ============================================================
   17. APPLICATION REQUEST STATUS
   ============================================================ */

/**
 * Useful for:
 *
 * - Login forms
 * - Registration forms
 * - Employee creation
 * - API data loading
 */
export type RequestStatus =
  | "idle"
  | "loading"
  | "success"
  | "error";


/* ============================================================
   18. AUTHENTICATION STATE
   ============================================================ */

/**
 * Represents authentication information
 * stored in the React application state.
 *
 * The authentication provider will manage
 * this state in a later file.
 */
export interface AuthState {
  user: User | null;

  accessToken: string | null;

  isAuthenticated: boolean;

  isLoading: boolean;
}


/* ============================================================
   19. AUTHENTICATED SESSION
   ============================================================ */

/**
 * Represents a successfully authenticated
 * session returned after login.
 */
export interface AuthSession {
  user: User;

  accessToken: string;
}


/* ============================================================
   20. FORM VALIDATION ERRORS
   ============================================================ */

/**
 * Maps request fields to optional
 * validation messages.
 *
 * Example:
 *
 * {
 *   email: "Invalid email address",
 *   password: "Password is too short"
 * }
 */
export type FormErrors<T> = Partial<
  Record<keyof T, string>
>;


/* ============================================================
   21. ROLE CHECK HELPERS
   ============================================================ */

/**
 * Returns true if the user is an ADMIN.
 */
export function isAdmin(
  user: User | null | undefined
): boolean {
  return user?.role === USER_ROLES.ADMIN;
}


/**
 * Returns true if the user is an EMPLOYEE.
 */
export function isEmployee(
  user: User | null | undefined
): boolean {
  return user?.role === USER_ROLES.EMPLOYEE;
}


/**
 * Returns true if the user has
 * the requested role.
 */
export function hasRole(
  user: User | null | undefined,
  role: UserRole
): boolean {
  return user?.role === role;
}


/**
 * Returns true if the user is active.
 */
export function isActiveUser(
  user: User | null | undefined
): boolean {
  return user?.is_active === true;
}


/* ============================================================
   END OF AUTHENTICATION TYPES
   ============================================================ */