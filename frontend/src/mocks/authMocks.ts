// ==========================================
// DOCFLOW AI - AUTHENTICATION MOCK DATA
// ==========================================
//
// Project:
// DocFlow AI
//
// Sprint:
// Sprint 1
//
// Purpose:
// Provide realistic mock responses for
// authentication and user management.
//
// These mocks follow the Backend API
// contract defined in docs/api.md.
//
// IMPORTANT:
// Mock data is used for development only.
// No real passwords or valid JWTs are stored.
//
// ==========================================


// ==========================================
// IMPORT TYPES
// ==========================================

import type {
  Company,
  User,
  RegisterCompanyResponse,
  LoginResponse,
  CurrentUserResponse,
  CreateEmployeeResponse,
  UserListResponse,
  APIErrorResponse,
  PaginationParams,
} from "../types/auth";


// ==========================================
// MOCK IDENTIFIERS
// ==========================================

export const MOCK_IDS = {

  COMPANY:
    "550e8400-e29b-41d4-a716-446655440001",

  ADMIN:
    "550e8400-e29b-41d4-a716-446655440002",

  EMPLOYEE_1:
    "550e8400-e29b-41d4-a716-446655440003",

  EMPLOYEE_2:
    "550e8400-e29b-41d4-a716-446655440004",

  EMPLOYEE_3:
    "550e8400-e29b-41d4-a716-446655440005",

} as const;


// ==========================================
// MOCK DATES
// ==========================================

export const MOCK_DATES = {

  COMPANY_CREATED:
    "2026-10-27T10:00:00Z",

  ADMIN_CREATED:
    "2026-10-27T10:00:00Z",

  EMPLOYEE_1_CREATED:
    "2026-10-27T10:30:00Z",

  EMPLOYEE_2_CREATED:
    "2026-10-27T11:00:00Z",

  EMPLOYEE_3_CREATED:
    "2026-10-27T11:30:00Z",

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
// MOCK ADMIN USER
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


// ==========================================
// MOCK EMPLOYEE 1
// ==========================================

export const MOCK_EMPLOYEE_1: User = {

  id: MOCK_IDS.EMPLOYEE_1,

  company_id: MOCK_IDS.COMPANY,

  full_name: "Sara Hassan",

  email: "sara@docflow-demo.com",

  role: "EMPLOYEE",

  is_active: true,

  created_at: MOCK_DATES.EMPLOYEE_1_CREATED,

};


// ==========================================
// MOCK EMPLOYEE 2
// ==========================================

export const MOCK_EMPLOYEE_2: User = {

  id: MOCK_IDS.EMPLOYEE_2,

  company_id: MOCK_IDS.COMPANY,

  full_name: "Omar Mohamed",

  email: "omar@docflow-demo.com",

  role: "EMPLOYEE",

  is_active: true,

  created_at: MOCK_DATES.EMPLOYEE_2_CREATED,

};


// ==========================================
// MOCK EMPLOYEE 3
// ==========================================

export const MOCK_EMPLOYEE_3: User = {

  id: MOCK_IDS.EMPLOYEE_3,

  company_id: MOCK_IDS.COMPANY,

  full_name: "Mona Khaled",

  email: "mona@docflow-demo.com",

  role: "EMPLOYEE",

  is_active: false,

  created_at: MOCK_DATES.EMPLOYEE_3_CREATED,

};


// ==========================================
// ALL MOCK USERS
// ==========================================

export const MOCK_USERS: User[] = [

  MOCK_ADMIN_USER,

  MOCK_EMPLOYEE_1,

  MOCK_EMPLOYEE_2,

  MOCK_EMPLOYEE_3,

];


// ==========================================
// MOCK COMPANY REGISTRATION RESPONSE
// ==========================================
//
// Endpoint:
// POST /auth/register-company
//
// HTTP Status:
// 201 Created
//
// ==========================================

export const MOCK_REGISTER_RESPONSE:
  RegisterCompanyResponse = {

  company: MOCK_COMPANY,

  admin_user: MOCK_ADMIN_USER,

};


// ==========================================
// MOCK ACCESS TOKEN
// ==========================================
//
// WARNING:
//
// This is NOT a real JWT.
//
// It must never be used as a valid
// authentication token against the
// production Backend.
//
// ==========================================

export const MOCK_ACCESS_TOKEN =
  "mock-access-token-for-development-only";


// ==========================================
// MOCK LOGIN RESPONSE
// ==========================================
//
// Endpoint:
// POST /auth/login
//
// HTTP Status:
// 200 OK
//
// ==========================================

export const MOCK_LOGIN_RESPONSE:
  LoginResponse = {

  access_token: MOCK_ACCESS_TOKEN,

  token_type: "bearer",

  user: MOCK_ADMIN_USER,

};


// ==========================================
// MOCK EMPLOYEE LOGIN RESPONSE
// ==========================================

export const MOCK_EMPLOYEE_LOGIN_RESPONSE:
  LoginResponse = {

  access_token: MOCK_ACCESS_TOKEN,

  token_type: "bearer",

  user: MOCK_EMPLOYEE_1,

};


// ==========================================
// MOCK CURRENT USER RESPONSE
// ==========================================
//
// Endpoint:
// GET /auth/me
//
// HTTP Status:
// 200 OK
//
// ==========================================

export const MOCK_CURRENT_USER_RESPONSE:
  CurrentUserResponse = {

  ...MOCK_ADMIN_USER,

};


// ==========================================
// MOCK CREATE EMPLOYEE RESPONSE
// ==========================================
//
// Endpoint:
// POST /users
//
// HTTP Status:
// 201 Created
//
// ==========================================

export const MOCK_CREATE_EMPLOYEE_RESPONSE:
  CreateEmployeeResponse = {

  ...MOCK_EMPLOYEE_1,

};


// ==========================================
// MOCK COMPANY USERS RESPONSE
// ==========================================
//
// Endpoint:
// GET /users?page=1&page_size=20
//
// HTTP Status:
// 200 OK
//
// ==========================================

export const MOCK_USERS_RESPONSE:
  UserListResponse = {

  items: [...MOCK_USERS],

  total: MOCK_USERS.length,

  page: 1,

  page_size: 20,

};


// ==========================================
// PAGINATED MOCK USER RESPONSE
// ==========================================
//
// Function:
// getMockCompanyUsers
//
// Purpose:
// Simulate the Backend pagination logic.
//
// ==========================================

export function getMockCompanyUsers(
  pagination: Partial<PaginationParams> = {}
): UserListResponse {

  // ========================================
  // STEP 1: PAGINATION DEFAULTS
  // ========================================

  const page = pagination.page ?? 1;

  const pageSize =
    pagination.page_size ?? 20;


  // ========================================
  // STEP 2: VALIDATION
  // ========================================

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


  // ========================================
  // STEP 3: CALCULATE START AND END
  // ========================================

  const startIndex =
    (page - 1) * pageSize;

  const endIndex =
    startIndex + pageSize;


  // ========================================
  // STEP 4: GET PAGE ITEMS
  // ========================================

  const items = MOCK_USERS
    .slice(startIndex, endIndex)
    .map((user) => ({ ...user }));


  // ========================================
  // STEP 5: RETURN PAGINATED RESPONSE
  // ========================================

  return {

    items,

    total: MOCK_USERS.length,

    page,

    page_size: pageSize,

  };

}


// ==========================================
// MOCK API ERRORS
// ==========================================
//
// All errors follow:
//
// {
//   error: {
//     code: string,
//     message: string
//   }
// }
//
// ==========================================


// ==========================================
// 401 - INVALID CREDENTIALS
// ==========================================

export const MOCK_INVALID_CREDENTIALS_ERROR:
  APIErrorResponse = {

  error: {

    code: "AUTHENTICATION_FAILED",

    message: "Invalid email or password.",

  },

};


// ==========================================
// 401 - EXPIRED TOKEN
// ==========================================

export const MOCK_EXPIRED_TOKEN_ERROR:
  APIErrorResponse = {

  error: {

    code: "AUTHENTICATION_FAILED",

    message: "Authentication token has expired.",

  },

};


// ==========================================
// 403 - PERMISSION DENIED
// ==========================================

export const MOCK_PERMISSION_DENIED_ERROR:
  APIErrorResponse = {

  error: {

    code: "PERMISSION_DENIED",

    message:
      "Administrator privileges are required.",

  },

};


// ==========================================
// 409 - EMAIL ALREADY EXISTS
// ==========================================

export const MOCK_DUPLICATE_EMAIL_ERROR:
  APIErrorResponse = {

  error: {

    code: "RESOURCE_CONFLICT",

    message:
      "Email address is already registered.",

  },

};


// ==========================================
// 422 - VALIDATION ERROR
// ==========================================

export const MOCK_VALIDATION_ERROR:
  APIErrorResponse = {

  error: {

    code: "VALIDATION_ERROR",

    message:
      "The request contains invalid or missing data.",

  },

};


// ==========================================
// 500 - INTERNAL SERVER ERROR
// ==========================================

export const MOCK_SERVER_ERROR:
  APIErrorResponse = {

  error: {

    code: "INTERNAL_SERVER_ERROR",

    message:
      "An unexpected server error occurred.",

  },

};


// ==========================================
// GROUP ALL ERROR RESPONSES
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
//
// Useful for:
// - Frontend development
// - UI previews
// - Component tests
// - API mocking
//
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

  registration:
    MOCK_REGISTER_RESPONSE,

  login:
    MOCK_LOGIN_RESPONSE,

  employeeLogin:
    MOCK_EMPLOYEE_LOGIN_RESPONSE,

  currentUser:
    MOCK_CURRENT_USER_RESPONSE,

  createEmployee:
    MOCK_CREATE_EMPLOYEE_RESPONSE,

  usersResponse:
    MOCK_USERS_RESPONSE,

  errors:
    MOCK_AUTH_ERRORS,

};


// ==========================================
// DEFAULT EXPORT
// ==========================================

export default AUTH_MOCKS;