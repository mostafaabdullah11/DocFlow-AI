import type { APIErrorResponse } from "../types/auth";

export const API_BASE_URL = (
  import.meta.env.VITE_API_BASE_URL?.trim() ||
  (
    import.meta.env.PROD
      ? window.location.origin
      : "http://localhost:8000"
  )
).replace(/\/+$/, "");

export const DEFAULT_TIMEOUT_MS = 20000;

export type HttpMethod =
  | "GET"
  | "POST"
  | "PUT"
  | "PATCH"
  | "DELETE";

export type QueryValue =
  | string
  | number
  | boolean
  | null
  | undefined;

export type QueryParams = Record<string, QueryValue>;

export interface ApiRequestOptions
  extends Omit<RequestInit, "body" | "method"> {

  method?: HttpMethod;
  body?: unknown;
  query?: QueryParams;
  requiresAuth?: boolean;
  timeoutMs?: number;

}


export class ApiClientError extends Error {

  constructor(
    message: string,
    public readonly status: number,
    public readonly code = "API_ERROR",
  ) {

    super(message);

    this.name = "ApiClientError";

  }

  get isUnauthorized() {
    return this.status === 401;
  }

  get isForbidden() {
    return this.status === 403;
  }

  get isValidationError() {
    return this.status === 422;
  }

  get isNetworkError() {
    return this.code === "NETWORK_ERROR";
  }

}


let currentAccessToken: string | null = null;

let sessionVersion = 0;

let expiryTimer:
  | ReturnType<typeof setTimeout>
  | undefined;

const listeners = new Set<() => void>();

export const SESSION_EXPIRED_MESSAGE =
  "Your session expired. Please sign in again. Unsaved changes were not saved.";


export function subscribeSessionExpired(
  listener: () => void,
): () => void {

  listeners.add(listener);

  return () => {
    listeners.delete(listener);
  };

}


function expireSession(version: number) {

  if (
    version !== sessionVersion
    || !currentAccessToken
  ) {
    return;
  }

  clearAccessToken();

  listeners.forEach(listener => listener());

}


function expiryTime(
  token: string,
): number | null {

  try {

    const payload = token.split(".")[1];

    if (!payload) return null;

    const encoded = payload
      .replace(/-/g, "+")
      .replace(/_/g, "/");

    const { exp } = JSON.parse(
      atob(
        encoded.padEnd(
          Math.ceil(encoded.length / 4) * 4,
          "=",
        ),
      ),
    );

    return typeof exp === "number"
      && Number.isFinite(exp)
      ? exp * 1000
      : null;

  } catch {

    return null;

  }

}


export function setAccessToken(
  token: string | null,
): void {

  if (expiryTimer !== undefined) {
    clearTimeout(expiryTimer);
  }

  expiryTimer = undefined;

  currentAccessToken = token?.trim() || null;

  const version = ++sessionVersion;

  if (!currentAccessToken) return;

  const expiry = expiryTime(currentAccessToken);

  if (expiry === null) return;

  const schedule = () => {

    if (version !== sessionVersion) return;

    const remaining = expiry - Date.now();

    if (remaining <= 0) {

      expireSession(version);

      return;

    }

    expiryTimer = setTimeout(
      schedule,
      Math.min(remaining, 2147483647),
    );

  };

  expiryTimer = setTimeout(
    schedule,
    Math.max(
      0,
      Math.min(
        expiry - Date.now(),
        2147483647,
      ),
    ),
  );

}


export function getAccessToken() {
  return currentAccessToken;
}

export function getSessionVersion() {
  return sessionVersion;
}

export function clearAccessToken() {
  setAccessToken(null);
}

export function hasAccessToken() {
  return currentAccessToken !== null;
}


export function buildApiUrl(
  endpoint: string,
  query?: QueryParams,
): string {

  const path = endpoint.trim();

  if (
    !path
    || path.startsWith("//")
    || path.includes("\\")
    || /^[a-zA-Z][a-zA-Z0-9+.-]*:/.test(path)
  ) {

    throw new ApiClientError(
      "Invalid API endpoint.",
      0,
      "INVALID_ENDPOINT",
    );

  }

  const url = new URL(
    `${API_BASE_URL}${path.startsWith("/") ? path : `/${path}`}`,
    window.location.origin,
  );

  for (const [key, value] of Object.entries(query ?? {})) {

    if (value !== null && value !== undefined) {

      url.searchParams.set(
        key,
        String(value),
      );

    }

  }

  return url.toString();

}


function isApiErrorResponse(
  value: unknown,
): value is APIErrorResponse {

  if (
    !value
    || typeof value !== "object"
    || !("error" in value)
  ) {
    return false;
  }

  const error = value.error;

  return !!error
    && typeof error === "object"
    && "code" in error
    && "message" in error
    && typeof error.code === "string"
    && typeof error.message === "string";

}


function defaultError(status: number): string {

  const messages: Record<number, string> = {

    400: "Invalid request.",

    401: "Authentication required.",

    403: "You do not have permission to perform this action.",

    404: "The requested resource was not found.",

    409: "The requested action conflicts with existing data.",

    413: "The uploaded file is too large.",

    415: "Unsupported file type.",

    422: "The submitted data is invalid.",

    429: "Too many requests. Please try again later.",

    500: "An unexpected server error occurred.",

    503: "The service is temporarily unavailable.",

  };

  return messages[status]
    ?? "The request could not be completed.";

}


function prepareBody(
  body: unknown,
  headers: Headers,
): BodyInit | undefined {

  if (body === undefined || body === null) {
    return undefined;
  }

  if (
    typeof body === "string"
    || body instanceof FormData
    || body instanceof Blob
    || body instanceof URLSearchParams
    || body instanceof ArrayBuffer
  ) {
    return body;
  }

  if (!headers.has("Content-Type")) {

    headers.set(
      "Content-Type",
      "application/json",
    );

  }

  return JSON.stringify(body);

}


async function parseJson(
  response: Response,
): Promise<unknown> {

  if (
    response.status === 204
    || response.status === 205
  ) {
    return null;
  }

  const body = await response.text();

  if (!body.trim()) return null;

  try {

    return JSON.parse(body);

  } catch {

    if (response.ok) {

      throw new ApiClientError(
        "The server returned an invalid JSON response.",
        response.status,
        "INVALID_RESPONSE",
      );

    }

    return null;

  }

}


async function request<T>(
  endpoint: string,
  options: ApiRequestOptions,
  format: "json" | "blob",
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

  const url = buildApiUrl(
    endpoint,
    query,
  );

  const headers = new Headers(customHeaders);

  if (!headers.has("Accept")) {

    headers.set(
      "Accept",
      format === "blob"
        ? "*/*"
        : "application/json",
    );

  }

  const version = sessionVersion;

  if (requiresAuth) {

    if (!currentAccessToken) {

      throw new ApiClientError(
        "Please log in to continue.",
        401,
        "AUTHENTICATION_REQUIRED",
      );

    }

    headers.set(
      "Authorization",
      `Bearer ${currentAccessToken}`,
    );

  }

  const controller = new AbortController();

  const abort = () => controller.abort();

  if (externalSignal?.aborted) {

    abort();

  } else {

    externalSignal?.addEventListener(
      "abort",
      abort,
      { once: true },
    );

  }

  let timedOut = false;

  const timer = timeoutMs > 0

    ? setTimeout(() => {

        timedOut = true;

        abort();

      }, timeoutMs)

    : undefined;

  try {

    const response = await fetch(url, {

      ...fetchOptions,

      method,

      headers,

      body: prepareBody(body, headers),

      signal: controller.signal,

      credentials:
        fetchOptions.credentials ?? "omit",

    });

    if (
      requiresAuth
      && version !== sessionVersion
    ) {

      throw new ApiClientError(
        "The session changed. Please retry.",
        401,
        "SESSION_CHANGED",
      );

    }

    if (
      response.status === 401
      && requiresAuth
    ) {

      expireSession(version);

      throw new ApiClientError(
        SESSION_EXPIRED_MESSAGE,
        401,
        "SESSION_EXPIRED",
      );

    }

    if (!response.ok) {

      const data = await parseJson(response);

      if (isApiErrorResponse(data)) {

        throw new ApiClientError(
          data.error.message,
          response.status,
          data.error.code,
        );

      }

      const detail =
        data
        && typeof data === "object"
        && "detail" in data
        && typeof data.detail === "string"
          ? data.detail
          : null;

      throw new ApiClientError(
        detail || defaultError(response.status),
        response.status,
        "HTTP_ERROR",
      );

    }

    const result =
      format === "blob"
        ? await response.blob()
        : await parseJson(response);

    if (
      requiresAuth
      && version !== sessionVersion
    ) {

      throw new ApiClientError(
        "The session changed. Please retry.",
        401,
        "SESSION_CHANGED",
      );

    }

    return result as T;

  } catch (error) {

    if (error instanceof ApiClientError) {
      throw error;
    }

    if (controller.signal.aborted) {

      throw new ApiClientError(
        timedOut
          ? "The request timed out. Please try again."
          : "The request was cancelled.",
        0,
        timedOut
          ? "REQUEST_TIMEOUT"
          : "REQUEST_ABORTED",
      );

    }

    throw new ApiClientError(
      "Unable to connect to the server. Please check your connection.",
      0,
      "NETWORK_ERROR",
    );

  } finally {

    if (timer !== undefined) {
      clearTimeout(timer);
    }

    externalSignal?.removeEventListener(
      "abort",
      abort,
    );

  }

}


export function apiRequest<T>(
  endpoint: string,
  options: ApiRequestOptions = {},
) {

  return request<T>(
    endpoint,
    options,
    "json",
  );

}


export function apiRequestBlob(
  endpoint: string,
  options: ApiRequestOptions = {},
) {

  return request<Blob>(
    endpoint,
    options,
    "blob",
  );

}


export type ApiMethodOptions = Omit<
  ApiRequestOptions,
  "method" | "body"
>;


export const api = {

  get<T>(
    endpoint: string,
    options: ApiMethodOptions = {},
  ) {

    return apiRequest<T>(
      endpoint,
      {
        ...options,
        method: "GET",
      },
    );

  },

  post<T>(
    endpoint: string,
    body?: unknown,
    options: ApiMethodOptions = {},
  ) {

    return apiRequest<T>(
      endpoint,
      {
        ...options,
        method: "POST",
        body,
      },
    );

  },

  put<T>(
    endpoint: string,
    body?: unknown,
    options: ApiMethodOptions = {},
  ) {

    return apiRequest<T>(
      endpoint,
      {
        ...options,
        method: "PUT",
        body,
      },
    );

  },

  patch<T>(
    endpoint: string,
    body?: unknown,
    options: ApiMethodOptions = {},
  ) {

    return apiRequest<T>(
      endpoint,
      {
        ...options,
        method: "PATCH",
        body,
      },
    );

  },

  delete<T>(
    endpoint: string,
    options: ApiMethodOptions = {},
  ) {

    return apiRequest<T>(
      endpoint,
      {
        ...options,
        method: "DELETE",
      },
    );

  },

};


export function isApiClientError(
  error: unknown,
): error is ApiClientError {

  return error instanceof ApiClientError;

}


export default api;