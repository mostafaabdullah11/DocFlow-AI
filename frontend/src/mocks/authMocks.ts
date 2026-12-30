
/**
 * DOCFLOW AI - AUTHENTICATION MOCK DATA
 * Sprint 1 + Sprint 2
 *
 * Development and testing only.
 * No real credentials or valid JWTs.
 */

import type {
  Company,
  User,
  EmployeeDetails,
  RegisterCompanyResponse,
  LoginResponse,
  CurrentUserResponse,
  CreateEmployeeResponse,
  UserListResponse,
  APIErrorResponse,
  EmployeeListParams,
} from "../types/auth";

// ==========================================
// MOCK IDENTIFIERS
// ==========================================

export const MOCK_IDS = {
  COMPANY: "550e8400-e29b-41d4-a716-446655440001",
  ADMIN: "550e8400-e29b-41d4-a716-446655440002",
  EMPLOYEE_1: "550e8400-e29b-41d4-a716-446655440003",
  EMPLOYEE_2: "550e8400-e29b-41d4-a716-446655440004",
  EMPLOYEE_3: "550e8400-e29b-41d4-a716-446655440005",
} as const;

// ==========================================
// MOCK DATES
// ==========================================

export const MOCK_DATES = {
  COMPANY_CREATED: "2026-10-27T10:00:00Z",
  ADMIN_CREATED: "2026-10-27T10:00:00Z",
  EMPLOYEE_1_CREATED: "2026-10-27T10:30:00Z",
  EMPLOYEE_2_CREATED: "2026-10-27T11:00:00Z",
  EMPLOYEE_3_CREATED: "2026-10-27T11:30:00Z",
} as const;

// ==========================================
// MOCK COMPANY
// ==========================================

export const MOCK_COMPANY: Company = {
  id: MOCK_IDS.COMPANY,
  name: "DocFlow Demo Company",
  created_at: MOCK_DATES.COMPANY_CREATED,
};

// ==========================================
// MOCK USERS
// ==========================================

export const MOCK_ADMIN_USER: User = {
  id: MOCK_IDS.ADMIN,
  company_id: MOCK_IDS.COMPANY,
  full_name: "Ahmed Ali",
  email: "admin@docflow-demo.com",
  role: "ADMIN",
  is_active: true,
  created_at: MOCK_DATES.ADMIN_CREATED,
};

export const MOCK_EMPLOYEE_1: User = {
  id: MOCK_IDS.EMPLOYEE_1,
  company_id: MOCK_IDS.COMPANY,
  full_name: "Sara Hassan",
  email: "sara@docflow-demo.com",
  role: "EMPLOYEE",
  is_active: true,
  created_at: MOCK_DATES.EMPLOYEE_1_CREATED,
};

export const MOCK_EMPLOYEE_2: User = {
  id: MOCK_IDS.EMPLOYEE_2,
  company_id: MOCK_IDS.COMPANY,
  full_name: "Omar Mohamed",
  email: "omar@docflow-demo.com",
  role: "EMPLOYEE",
  is_active: true,
  created_at: MOCK_DATES.EMPLOYEE_2_CREATED,
};

export const MOCK_EMPLOYEE_3: User = {
  id: MOCK_IDS.EMPLOYEE_3,
  company_id: MOCK_IDS.COMPANY,
  full_name: "Mona Khaled",
  email: "mona@docflow-demo.com",
  role: "EMPLOYEE",
  is_active: false,
  created_at: MOCK_DATES.EMPLOYEE_3_CREATED,
};

export const MOCK_USERS: User[] = [
  MOCK_ADMIN_USER,
  MOCK_EMPLOYEE_1,
  MOCK_EMPLOYEE_2,
  MOCK_EMPLOYEE_3,
];

// ==========================================
// EMPLOYEE DETAILS CONVERSION
// ==========================================

function toEmployeeDetails(
  user: User
): EmployeeDetails {
  return {
    ...user,
    role: user.role === "OWNER" || user.role === "ADMIN" || user.role === "MANAGER" ? user.role : "EMPLOYEE",
    company_id: user.company_id ?? MOCK_IDS.COMPANY,
    approval_limit: null,
    phone: null,
    must_change_password: false,
  };
}

// ==========================================
// REGISTRATION RESPONSE
// ==========================================

export const MOCK_REGISTER_RESPONSE:
  RegisterCompanyResponse = {
  company: MOCK_COMPANY,
  admin_user: MOCK_ADMIN_USER,
};

// ==========================================
// MOCK ACCESS TOKEN
// ==========================================

export const MOCK_ACCESS_TOKEN =
  "mock-access-token-for-development-only";

// ==========================================
// LOGIN RESPONSES
// ==========================================

export const MOCK_LOGIN_RESPONSE:
  LoginResponse = {
  access_token: MOCK_ACCESS_TOKEN,
  token_type: "bearer",
  user: MOCK_ADMIN_USER,
};

export const MOCK_EMPLOYEE_LOGIN_RESPONSE:
  LoginResponse = {
  access_token: MOCK_ACCESS_TOKEN,
  token_type: "bearer",
  user: MOCK_EMPLOYEE_1,
};

// ==========================================
// CURRENT USER RESPONSE
// ==========================================

export const MOCK_CURRENT_USER_RESPONSE:
  CurrentUserResponse = {
  ...MOCK_ADMIN_USER,
  permissions: [
    "users:manage",
    "company:settings",
  ],
};

// ==========================================
// CREATE EMPLOYEE RESPONSE
// ==========================================

export const MOCK_CREATE_EMPLOYEE_RESPONSE:
  CreateEmployeeResponse = {
  ...toEmployeeDetails(MOCK_EMPLOYEE_1),
  must_change_password: true,
  temporary_password:
    "MockTemporary123!",
};

// ==========================================
// COMPANY USERS RESPONSE
// ==========================================

export const MOCK_USERS_RESPONSE:
  UserListResponse = {
  items: MOCK_USERS.map(toEmployeeDetails),
  total: MOCK_USERS.length,
  page: 1,
  page_size: 20,
};

// ==========================================
// PAGINATED MOCK USER RESPONSE
// ==========================================

export function getMockCompanyUsers(
  pagination: EmployeeListParams = {}
): UserListResponse {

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

  const search =
    pagination.search?.trim().toLowerCase();

  const filtered = MOCK_USERS.filter((user) => {

    if (
      search &&
      !user.full_name.toLowerCase().includes(search) &&
      !user.email.toLowerCase().includes(search)
    ) {
      return false;
    }

    if (
      pagination.role &&
      user.role !== pagination.role
    ) {
      return false;
    }

    if (
      pagination.status === "ACTIVE" &&
      !user.is_active
    ) {
      return false;
    }

    if (
      pagination.status === "INACTIVE" &&
      user.is_active
    ) {
      return false;
    }

    return true;
  });

  const startIndex = (page - 1) * pageSize;
  const endIndex = startIndex + pageSize;

  const items = filtered
    .slice(startIndex, endIndex)
    .map(toEmployeeDetails);

  return {
    items,
    total: filtered.length,
    page,
    page_size: pageSize,
  };
}

// ==========================================
// MOCK API ERRORS
// ==========================================

export const MOCK_INVALID_CREDENTIALS_ERROR:
  APIErrorResponse = {
  error: {
    code: "AUTHENTICATION_FAILED",
    message: "Invalid email or password.",
  },
};

export const MOCK_EXPIRED_TOKEN_ERROR:
  APIErrorResponse = {
  error: {
    code: "AUTHENTICATION_FAILED",
    message: "Authentication token has expired.",
  },
};

export const MOCK_PERMISSION_DENIED_ERROR:
  APIErrorResponse = {
  error: {
    code: "PERMISSION_DENIED",
    message: "Administrator privileges are required.",
  },
};

export const MOCK_DUPLICATE_EMAIL_ERROR:
  APIErrorResponse = {
  error: {
    code: "RESOURCE_CONFLICT",
    message: "Email address is already registered.",
  },
};

export const MOCK_VALIDATION_ERROR:
  APIErrorResponse = {
  error: {
    code: "VALIDATION_ERROR",
    message: "The request contains invalid or missing data.",
  },
};

export const MOCK_SERVER_ERROR:
  APIErrorResponse = {
  error: {
    code: "INTERNAL_SERVER_ERROR",
    message: "An unexpected server error occurred.",
  },
};

// ==========================================
// ERROR COLLECTION
// ==========================================

export const MOCK_AUTH_ERRORS = {
  INVALID_CREDENTIALS:
    MOCK_INVALID_CREDENTIALS_ERROR,

  EXPIRED_TOKEN:
    MOCK_EXPIRED_TOKEN_ERROR,

  PERMISSION_DENIED:
    MOCK_PERMISSION_DENIED_ERROR,

  DUPLICATE_EMAIL:
    MOCK_DUPLICATE_EMAIL_ERROR,

  VALIDATION_ERROR:
    MOCK_VALIDATION_ERROR,

  SERVER_ERROR:
    MOCK_SERVER_ERROR,
};

// ==========================================
// MOCK RESPONSE COLLECTION
// ==========================================

export const AUTH_MOCKS = {
  company: MOCK_COMPANY,
  adminUser: MOCK_ADMIN_USER,

  employees: [
    MOCK_EMPLOYEE_1,
    MOCK_EMPLOYEE_2,
    MOCK_EMPLOYEE_3,
  ],

  users: MOCK_USERS,
  registration: MOCK_REGISTER_RESPONSE,
  login: MOCK_LOGIN_RESPONSE,
  employeeLogin: MOCK_EMPLOYEE_LOGIN_RESPONSE,
  currentUser: MOCK_CURRENT_USER_RESPONSE,
  createEmployee: MOCK_CREATE_EMPLOYEE_RESPONSE,
  usersResponse: MOCK_USERS_RESPONSE,
  errors: MOCK_AUTH_ERRORS,
};

export default AUTH_MOCKS;
