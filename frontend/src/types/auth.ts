
/**
 * ============================================================
 * DOCFLOW AI - AUTHENTICATION TYPES
 * ============================================================
 *
 * Sprint 1 + Sprint 2 (BE-02-E)
 *
 * Backend contracts:
 *
 * backend/app/schemas/auth.py
 * backend/app/schemas/accounts.py
 * backend/app/schemas/employee_management.py
 *
 * ============================================================
 */


/* ============================================================
   1. COMMON DATA TYPES
   ============================================================ */

export type UUID = string;

export type ISODateTimeString = string;

export type DecimalString = string;


/* ============================================================
   2. USER ROLES
   ============================================================ */

export const USER_ROLES = {
  OWNER: "OWNER",
  ADMIN: "ADMIN",
  MANAGER: "MANAGER",
  EMPLOYEE: "EMPLOYEE",
} as const;

export type UserRole =
  (typeof USER_ROLES)[keyof typeof USER_ROLES];

export type AssignableUserRole = Exclude<
  UserRole,
  "OWNER"
>;

export type EmployeeStatus =
  | "ACTIVE"
  | "INACTIVE";

export type ThemePreference =
  | "LIGHT"
  | "DARK"
  | "SYSTEM";


/* ============================================================
   3. COMPANY MODEL
   ============================================================ */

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
 * Never include passwords, password hashes,
 * temporary credentials or MFA secrets.
 */

export interface User {
  id: UUID;

  company_id: UUID;

  full_name: string;

  email: string;

  role: UserRole;

  is_active: boolean;

  created_at: ISODateTimeString | null;
  permissions?: string[];
}


/* ============================================================
   5. COMPANY REGISTRATION
   ============================================================ */

export interface RegisterCompanyRequest {
  company_name: string;

  admin_full_name: string;

  email: string;

  password: string;
}

export interface RegisterCompanyResponse {
  company: Company;

  admin_user: User;
}


/* ============================================================
   6. LOGIN REQUEST
   ============================================================ */

export interface LoginRequest {
  email: string;

  password: string;
}


/* ============================================================
   7. LOGIN RESPONSE
   ============================================================ */

export interface LoginResponse {
  access_token: string;

  token_type: "bearer";

  user: User;
}


/* ============================================================
   8. MFA LOGIN CONTRACTS
   ============================================================ */

export interface MFAChallengeResponse {
  mfa_required: true;

  challenge_token: string;
}

/**
 * Login can return either a complete session
 * or an MFA challenge.
 */

export type LoginResult =
  | LoginResponse
  | MFAChallengeResponse;

export interface MFACodeRequest {
  code: string;
}

export interface MFAFinishLoginRequest
  extends MFACodeRequest {
  challenge_token: string;
}

export interface MFASetupResponse {
  secret: string;

  otpauth_uri: string;
}

export interface MFAStatusResponse {
  enabled: boolean;
}

export function isMFAChallenge(
  result: LoginResult
): result is MFAChallengeResponse {
  return (
    "mfa_required" in result &&
    result.mfa_required === true
  );
}


/* ============================================================
   9. CURRENT USER RESPONSE
   ============================================================ */

export interface CurrentUserResponse extends User {
  permissions: string[];
}


/* ============================================================
   10. EMPLOYEE CREATION REQUEST
   ============================================================ */

/**
 * POST /users
 * POST /users/invite
 *
 * The backend generates a temporary password.
 *
 * company_id, password, temporary_password
 * and is_active must not be supplied.
 *
 * Managers require an explicit approval limit.
 */

interface EmployeeIdentity {
  full_name: string;

  email: string;
}

export type CreateEmployeeRequest =
  EmployeeIdentity &
  (
    | {
      role?: "EMPLOYEE" | "ADMIN";

      approval_limit?: null;
    }
    | {
      role: "MANAGER";

      approval_limit:
      | DecimalString
      | number;
    }
  );


/* ============================================================
   11. EMPLOYEE DETAILS
   ============================================================ */

export interface EmployeeDetails extends User {
  approval_limit: DecimalString | null;

  phone: string | null;

  must_change_password: boolean;
}


/* ============================================================
   12. EMPLOYEE CREATION RESPONSE
   ============================================================ */

/**
 * HTTP 201 Created.
 *
 * The temporary password is returned once.
 *
 * Never store this response in localStorage,
 * sessionStorage, logs or persistent auth state.
 */

export interface CreateEmployeeResponse
  extends EmployeeDetails {
  temporary_password: string;
}


/* ============================================================
   13. EMPLOYEE UPDATE REQUESTS
   ============================================================ */

export interface UpdateEmployeeRequest {
  full_name?: string;

  role?: AssignableUserRole;

  approval_limit?:
  | DecimalString
  | number
  | null;
}

export interface UpdateEmployeeStatusRequest {
  is_active: boolean;
}

export interface UpdateEmployeeRoleRequest {
  role: AssignableUserRole;

  approval_limit?:
  | DecimalString
  | number
  | null;
}


/* ============================================================
   14. EMPLOYEE PASSWORD RESET
   ============================================================ */

export interface EmployeePasswordResetResponse {
  user_id: UUID;

  must_change_password: boolean;

  temporary_password: string;
}


/* ============================================================
   15. TEMPORARY PASSWORD COMPLETION
   ============================================================ */

/**
 * POST /auth/complete-temporary-password
 *
 * HTTP 204 No Content
 */

export interface CompleteTemporaryPasswordRequest {
  email: string;

  temporary_password: string;

  new_password: string;
}


/* ============================================================
   16. CHANGE PASSWORD
   ============================================================ */

/**
 * POST /account/change-password
 *
 * HTTP 204 No Content
 */

export interface ChangePasswordRequest {
  current_password: string;

  new_password: string;
}


/* ============================================================
   17. ACCOUNT PROFILE
   ============================================================ */

export interface AccountProfile {
  id: UUID;

  full_name: string;

  email: string;

  role: UserRole;

  phone: string | null;

  theme_preference: ThemePreference;

  must_change_password: boolean;
}

export interface UpdateAccountProfileRequest {
  full_name?: string;

  phone?: string | null;

  theme_preference?: ThemePreference;
}


/* ============================================================
   18. COMPANY OWNERSHIP TRANSFER
   ============================================================ */

/**
 * POST /company/transfer-ownership
 *
 * Requires current password and MFA verification.
 */

export interface TransferOwnershipRequest {
  new_owner_id: UUID;

  current_password: string;

  mfa_code: string;
}


/* ============================================================
   19. PAGINATION PARAMETERS
   ============================================================ */

export interface PaginationParams {
  page?: number;

  page_size?: number;
}

export interface EmployeeListParams
  extends PaginationParams {
  search?: string;

  role?: UserRole;

  status?: EmployeeStatus;
}


/* ============================================================
   20. PAGINATED RESPONSE
   ============================================================ */

export interface PaginatedResponse<T> {
  items: T[];

  total: number;

  page: number;

  page_size: number;
}


/* ============================================================
   21. COMPANY USERS RESPONSE
   ============================================================ */

export type UserListResponse =
  PaginatedResponse<EmployeeDetails>;


/* ============================================================
   22. API ERROR DETAILS
   ============================================================ */

export interface APIValidationIssue {
  field: string;

  type: string;
}

export interface APIErrorDetail {
  code: string;

  message: string;

  details?: Record<string, unknown> | null;
}

export interface APIErrorResponse {
  error: APIErrorDetail;
}


/* ============================================================
   23. APPLICATION REQUEST STATUS
   ============================================================ */

export type RequestStatus =
  | "idle"
  | "loading"
  | "success"
  | "error";


/* ============================================================
   24. AUTHENTICATION STATE
   ============================================================ */

export interface AuthState {
  user: User | null;

  accessToken: string | null;

  isAuthenticated: boolean;

  isLoading: boolean;
}


/* ============================================================
   25. AUTHENTICATED SESSION
   ============================================================ */

export interface AuthSession {
  user: User;

  accessToken: string;
}


/* ============================================================
   26. FORM VALIDATION ERRORS
   ============================================================ */

export type FormErrors<T> = Partial<
  Record<keyof T, string>
>;


/* ============================================================
   27. ROLE CHECK HELPERS
   ============================================================ */

export function isOwner(
  user: User | null | undefined
): boolean {
  return user?.role === USER_ROLES.OWNER;
}

export function isAdmin(
  user: User | null | undefined
): boolean {
  return user?.role === USER_ROLES.ADMIN;
}

export function isManager(
  user: User | null | undefined
): boolean {
  return user?.role === USER_ROLES.MANAGER;
}

export function isEmployee(
  user: User | null | undefined
): boolean {
  return user?.role === USER_ROLES.EMPLOYEE;
}

export function hasRole(
  user: User | null | undefined,
  role: UserRole
): boolean {
  return user?.role === role;
}

export function isActiveUser(
  user: User | null | undefined
): boolean {
  return user?.is_active === true;
}


/* ============================================================
   28. PERMISSION HELPERS
   ============================================================ */

/**
 * These helpers are for UI visibility only.
 * Backend authorization remains mandatory.
 */

export function canManageUsers(
  user: User | null | undefined
): boolean {
  return (
    isActiveUser(user) &&
    (isOwner(user) || isAdmin(user))
  );
}

export function canManageAdmins(
  user: User | null | undefined
): boolean {
  return (
    isActiveUser(user) &&
    isOwner(user)
  );
}

export function hasPermission(
  user: User | null | undefined,
  permission: string
): boolean {
  return (
    user?.is_active === true &&
    user.permissions?.includes(permission) === true
  );
}


/* ============================================================
   END OF AUTHENTICATION TYPES
   ============================================================ */
