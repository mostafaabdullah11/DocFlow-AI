/**
 * ============================================================
 * DOCFLOW AI - API CLIENT
 * ============================================================
 *
 * Sprint 1 - Frontend
 *
 * Centralized HTTP client for communication with
 * the DocFlow AI FastAPI Backend.
 *
 * Features:
 * - GET / POST / PUT / PATCH / DELETE
 * - JSON request and response handling
 * - JWT Bearer authentication
 * - Standardized API errors
 * - Network error handling
 * - Request timeouts
 * - Query parameters
 * - FormData support
 *
 * Uses the native Fetch API.
 * No Axios dependency is required.
 *
 * ============================================================
 */

import type {
  APIErrorResponse,
} from "../types/auth";


/* ============================================================
   1. API CONFIGURATION
   ============================================================ */

/**
 * Backend URL from the Vite environment.
 *
 * Example:
 * VITE_API_BASE_URL=http://localhost:8000
 */

const DEFAULT_API_BASE_URL = "http://localhost:8000";

type ViteEnvironment = {
  readonly VITE_API_BASE_URL?: string;
};

const viteEnv = (
  import.meta as ImportMeta & {
    readonly env?: ViteEnvironment;
  }
).env;

export const API_BASE_URL = (
  viteEnv?.VITE_API_BASE_URL?.trim() ||
  DEFAULT_API_BASE_URL
).replace(/\/+$/, "");

/**
 * Default request timeout in milliseconds.
 */
export const DEFAULT_TIMEOUT_MS = 20000;


/* ============================================================
   2. HTTP METHODS
   ============================================================ */

export type HttpMethod =
  | "GET"
  | "POST"
  | "PUT"
  | "PATCH"
  | "DELETE";


/* ============================================================
   3. QUERY PARAMETER TYPES
   ============================================================ */

export type QueryValue =
  | string
  | number
  | boolean
  | null
  | undefined;


export type QueryParams = Record<
  string,
  QueryValue
>;


/* ============================================================
   4. REQUEST OPTIONS
   ============================================================ */

export interface ApiRequestOptions
  extends Omit<RequestInit, "body" | "method"> {

  method?: HttpMethod;

  body?: unknown;

  query?: QueryParams;

  requiresAuth?: boolean;

  timeoutMs?: number;
}


/* ============================================================
   5. API ERROR CLASS
   ============================================================ */

/**
 * Represents an error returned by the Backend
 * or caused by a failed network request.
 */

export class ApiClientError extends Error {

  public readonly status: number;

  public readonly code: string;

  constructor(
    message: string,
    status: number,
    code: string = "API_ERROR"
  ) {
    super(message);

    this.name = "ApiClientError";

    this.status = status;

    this.code = code;

    Object.setPrototypeOf(
      this,
      ApiClientError.prototype
    );
  }

  /**
   * HTTP 401
   */
  get isUnauthorized(): boolean {
    return this.status === 401;
  }

  /**
   * HTTP 403
   */
  get isForbidden(): boolean {
    return this.status === 403;
  }

  /**
   * HTTP 422
   */
  get isValidationError(): boolean {
    return this.status === 422;
  }

  /**
   * Network errors use status 0.
   */
  get isNetworkError(): boolean {
    return this.code === "NETWORK_ERROR";
  }

}


/* ============================================================
   6. ACCESS TOKEN MANAGEMENT
   ============================================================ */

/**
 * The token is stored in application memory.
 *
 * This module does not persist tokens to
 * localStorage or sessionStorage.
 *
 * The future AuthContext will manage
 * authentication lifecycle decisions.
 */

let currentAccessToken: string | null = null;


/**
 * Store a token after successful login.
 */
export function setAccessToken(
  token: string | null
): void {

  currentAccessToken = token?.trim() || null;

}


/**
 * Retrieve the currently stored token.
 */
export function getAccessToken(): string | null {

  return currentAccessToken;

}


/**
 * Clear the stored token.
 *
 * Used during logout or session invalidation.
 */
export function clearAccessToken(): void {

  currentAccessToken = null;

}


/**
 * Check whether a token is currently available.
 *
 * This does not verify whether the JWT is valid.
 */
export function hasAccessToken(): boolean {

  return currentAccessToken !== null;

}


/* ============================================================
   7. URL BUILDER
   ============================================================ */

/**
 * Build a complete API URL.
 *
 * Example:
 *
 * buildApiUrl("/users", {
 *   page: 1,
 *   page_size: 20
 * })
 *
 * Result:
 *
 * http://localhost:8000/users?page=1&page_size=20
 */

export function buildApiUrl(
  endpoint: string,
  query?: QueryParams
): string {

  const trimmedEndpoint = endpoint.trim();

  if (
    !trimmedEndpoint ||
    trimmedEndpoint.startsWith("//") ||
    /^[a-zA-Z][a-zA-Z0-9+.-]*:/.test(trimmedEndpoint)
  ) {
    throw new ApiClientError(
      "Invalid API endpoint.",
      0,
      "INVALID_ENDPOINT"
    );
  }

  const normalizedEndpoint =
    trimmedEndpoint.startsWith("/")
      ? trimmedEndpoint
      : `/${trimmedEndpoint}`;

  const url = new URL(
    `${API_BASE_URL}${normalizedEndpoint}`
  );

  if (query) {

    Object.entries(query).forEach(
      ([key, value]) => {

        if (
          value !== null &&
          value !== undefined
        ) {
          url.searchParams.set(
            key,
            String(value)
          );
        }

      }
    );

  }

  return url.toString();

}


/* ============================================================
   8. API ERROR RESPONSE VALIDATION
   ============================================================ */

/**
 * Check whether a response matches:
 *
 * {
 *   error: {
 *     code: string,
 *     message: string
 *   }
 * }
 */

function isApiErrorResponse(
  value: unknown
): value is APIErrorResponse {

  if (
    typeof value !== "object" ||
    value === null
  ) {
    return false;
  }

  if (!("error" in value)) {
    return false;
  }

  const error = value.error;

  if (
    typeof error !== "object" ||
    error === null
  ) {
    return false;
  }

  return (
    "code" in error &&
    "message" in error &&
    typeof error.code === "string" &&
    typeof error.message === "string"
  );

}


/* ============================================================
   9. DEFAULT HTTP ERROR MESSAGES
   ============================================================ */

function getDefaultErrorMessage(
  status: number
): string {

  switch (status) {

    case 400:
      return "Invalid request.";

    case 401:
      return "Authentication required.";

    case 403:
      return "You do not have permission to perform this action.";

    case 404:
      return "The requested resource was not found.";

    case 409:
      return "The requested action conflicts with existing data.";

    case 413:
      return "The uploaded file is too large.";

    case 415:
      return "Unsupported file type.";

    case 422:
      return "The submitted data is invalid.";

    case 429:
      return "Too many requests. Please try again later.";

    case 500:
      return "An unexpected server error occurred.";

    case 503:
      return "The service is temporarily unavailable.";

    default:
      return "The request could not be completed.";

  }

}


/* ============================================================
   10. REQUEST BODY PREPARATION
   ============================================================ */

/**
 * Convert a request body into a format
 * supported by the Fetch API.
 *
 * Objects are serialized as JSON.
 *
 * FormData is passed directly to the browser
 * so it can generate the multipart boundary.
 */

function prepareRequestBody(
  body: unknown,
  headers: Headers
): BodyInit | undefined {

  if (
    body === undefined ||
    body === null
  ) {
    return undefined;
  }

  if (typeof body === "string") {
    return body;
  }

  if (body instanceof FormData) {
    return body;
  }

  if (body instanceof Blob) {
    return body;
  }

  if (body instanceof URLSearchParams) {
    return body;
  }

  if (body instanceof ArrayBuffer) {
    return body;
  }

  if (!headers.has("Content-Type")) {
    headers.set(
      "Content-Type",
      "application/json"
    );
  }

  return JSON.stringify(body);

}


/* ============================================================
   11. RESPONSE PARSER
   ============================================================ */

/**
 * Parse a response body safely.
 *
 * Some endpoints may return HTTP 204
 * without a response body.
 */

async function parseResponseBody(
  response: Response
): Promise<unknown> {

  if (
    response.status === 204 ||
    response.status === 205
  ) {
    return null;
  }

  const text = await response.text();

  if (!text.trim()) {
    return null;
  }

  try {

    return JSON.parse(text);

  } catch {

    if (response.ok) {

      throw new ApiClientError(
        "The server returned an invalid JSON response.",
        response.status,
        "INVALID_RESPONSE"
      );

    }

    return null;

  }

}


/* ============================================================
   12. MAIN API REQUEST FUNCTION
   ============================================================ */

/**
 * Send an HTTP request to the Backend.
 *
 * T represents the expected successful
 * response data type.
 */

export async function apiRequest<T>(
  endpoint: string,
  options: ApiRequestOptions = {}
): Promise<T> {

  const {
    method = "GET",
    body,
    query,
    requiresAuth = false,
    timeoutMs = DEFAULT_TIMEOUT_MS,
    headers: customHeaders,
    signal: externalSignal,
    ...fetchOptions
  } = options;


  /* ----------------------------------------------------------
     A. Build URL
     ---------------------------------------------------------- */

  const url = buildApiUrl(
    endpoint,
    query
  );


  /* ----------------------------------------------------------
     B. Prepare Headers
     ---------------------------------------------------------- */

  const headers = new Headers(
    customHeaders
  );

  if (!headers.has("Accept")) {

    headers.set(
      "Accept",
      "application/json"
    );

  }


  /* ----------------------------------------------------------
     C. Authentication
     ---------------------------------------------------------- */

  if (requiresAuth) {

    const token = getAccessToken();

    if (!token) {

      throw new ApiClientError(
        "Please log in to continue.",
        401,
        "AUTHENTICATION_REQUIRED"
      );

    }

    headers.set(
      "Authorization",
      `Bearer ${token}`
    );

  }


  /* ----------------------------------------------------------
     D. Prepare Request Body
     ---------------------------------------------------------- */

  const requestBody = prepareRequestBody(
    body,
    headers
  );


  /* ----------------------------------------------------------
     E. Abort Controller
     ---------------------------------------------------------- */

  const controller = new AbortController();

  let didTimeout = false;

  const handleExternalAbort = () => {
    controller.abort();
  };

  if (externalSignal?.aborted) {

    controller.abort();

  } else {

    externalSignal?.addEventListener(
      "abort",
      handleExternalAbort,
      { once: true }
    );

  }


  /* ----------------------------------------------------------
     F. Timeout
     ---------------------------------------------------------- */

  const timeoutId =
    timeoutMs > 0
      ? setTimeout(() => {

          didTimeout = true;

          controller.abort();

        }, timeoutMs)
      : null;


  /* ----------------------------------------------------------
     G. Execute Request
     ---------------------------------------------------------- */

  try {

    const response = await fetch(
      url,
      {
        ...fetchOptions,

        method,

        headers,

        body: requestBody,

        signal: controller.signal,

        credentials:
          fetchOptions.credentials ?? "omit",
      }
    );


    /* --------------------------------------------------------
       H. Parse Response
       -------------------------------------------------------- */

    const data = await parseResponseBody(
      response
    );


    /* --------------------------------------------------------
       I. Handle HTTP Errors
       -------------------------------------------------------- */

    if (!response.ok) {

      if (isApiErrorResponse(data)) {

        throw new ApiClientError(
          data.error.message,
          response.status,
          data.error.code
        );

      }

      throw new ApiClientError(
        getDefaultErrorMessage(
          response.status
        ),
        response.status,
        "HTTP_ERROR"
      );

    }


    /* --------------------------------------------------------
       J. Return Successful Response
       -------------------------------------------------------- */

    return data as T;

  } catch (error) {


    /* --------------------------------------------------------
       K. Preserve Known API Errors
       -------------------------------------------------------- */

    if (error instanceof ApiClientError) {

      throw error;

    }


    /* --------------------------------------------------------
       L. Handle Aborted Requests
       -------------------------------------------------------- */

    if (
      error instanceof Error &&
      error.name === "AbortError"
    ) {

      if (didTimeout) {

        throw new ApiClientError(
          "The request timed out. Please try again.",
          0,
          "REQUEST_TIMEOUT"
        );

      }

      throw new ApiClientError(
        "The request was cancelled.",
        0,
        "REQUEST_ABORTED"
      );

    }


    /* --------------------------------------------------------
       M. Handle Network Errors
       -------------------------------------------------------- */

    throw new ApiClientError(
      "Unable to connect to the server. Please check your connection.",
      0,
      "NETWORK_ERROR"
    );

  } finally {


    /* --------------------------------------------------------
       N. Cleanup Timeout
       -------------------------------------------------------- */

    if (timeoutId !== null) {

      clearTimeout(timeoutId);

    }


    /* --------------------------------------------------------
       O. Cleanup Abort Listener
       -------------------------------------------------------- */

    externalSignal?.removeEventListener(
      "abort",
      handleExternalAbort
    );

  }

}


/* ============================================================
   13. CONVENIENT HTTP METHODS
   ============================================================ */

/**
 * Options used by method-specific helpers.
 *
 * The helper determines the HTTP method
 * and request body automatically.
 */

export type ApiMethodOptions = Omit<
  ApiRequestOptions,
  "method" | "body"
>;


/**
 * Central API client.
 *
 * Example:
 *
 * api.get<User>("/auth/me", {
 *   requiresAuth: true
 * });
 */

export const api = {

  /**
   * GET request
   */
  get<T>(
    endpoint: string,
    options: ApiMethodOptions = {}
  ): Promise<T> {

    return apiRequest<T>(
      endpoint,
      {
        ...options,
        method: "GET",
      }
    );

  },


  /**
   * POST request
   */
  post<T>(
    endpoint: string,
    body?: unknown,
    options: ApiMethodOptions = {}
  ): Promise<T> {

    return apiRequest<T>(
      endpoint,
      {
        ...options,
        method: "POST",
        body,
      }
    );

  },


  /**
   * PUT request
   */
  put<T>(
    endpoint: string,
    body?: unknown,
    options: ApiMethodOptions = {}
  ): Promise<T> {

    return apiRequest<T>(
      endpoint,
      {
        ...options,
        method: "PUT",
        body,
      }
    );

  },


  /**
   * PATCH request
   */
  patch<T>(
    endpoint: string,
    body?: unknown,
    options: ApiMethodOptions = {}
  ): Promise<T> {

    return apiRequest<T>(
      endpoint,
      {
        ...options,
        method: "PATCH",
        body,
      }
    );

  },


  /**
   * DELETE request
   */
  delete<T>(
    endpoint: string,
    options: ApiMethodOptions = {}
  ): Promise<T> {

    return apiRequest<T>(
      endpoint,
      {
        ...options,
        method: "DELETE",
      }
    );

  },

};


/* ============================================================
   14. API ERROR TYPE GUARD
   ============================================================ */

/**
 * Utility for detecting known API errors.
 */

export function isApiClientError(
  error: unknown
): error is ApiClientError {

  return error instanceof ApiClientError;

}


/* ============================================================
   15. API CLIENT EXPORT
   ============================================================ */

export default api;


/* ============================================================
   END OF API CLIENT
   ============================================================ */