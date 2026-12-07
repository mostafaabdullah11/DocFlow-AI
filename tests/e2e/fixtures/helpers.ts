// Shared helpers for the DocFlow AI browser tests.
//
// UI actions are used for everything a scenario is meant to verify.
// The REST API is used only to prepare data quickly (fixtures), never
// to replace the behaviour under test.

import { expect, request, type APIRequestContext, type Page } from "@playwright/test";
import path from "node:path";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));

export const ROOT = path.resolve(here, "..", "..", "..");

export const API_URL = process.env.E2E_API_URL ?? "http://127.0.0.1:8000";

export const PASSWORD = "E2e-Fixture-Passw0rd!";

export const sample = (name: string) => path.join(ROOT, "ai-eval", "documents", name);

export const testData = (name: string) => path.join(ROOT, "test-data", "documents", name);

export function uniqueEmail(label: string): string {
  return `e2e-${label}-${Date.now()}-${Math.random().toString(36).slice(2, 8)}@example.com`;
}

export interface Account {
  email: string;
  company: string;
}

/** Registers a fictional company through the API (fixture setup). */
export async function registerByApi(label: string): Promise<Account> {
  const api = await request.newContext({ baseURL: API_URL });
  const email = uniqueEmail(label);
  const company = `E2E ${label} ${Date.now()}`;
  const response = await api.post("/auth/register-company", {
    data: { company_name: company, admin_full_name: `E2E ${label} Admin`, email, password: PASSWORD },
  });
  expect(response.status(), await response.text()).toBe(201);
  await api.dispose();
  return { email, company };
}

/** Authenticated API context for fixture setup and server-side assertions. */
export async function apiAs(account: Account): Promise<APIRequestContext> {
  const anonymous = await request.newContext({ baseURL: API_URL });
  const login = await anonymous.post("/auth/login", { data: { email: account.email, password: PASSWORD } });
  expect(login.status()).toBe(200);
  const token = (await login.json()).access_token as string;
  await anonymous.dispose();
  return request.newContext({ baseURL: API_URL, extraHTTPHeaders: { Authorization: `Bearer ${token}` } });
}

export async function loginUi(page: Page, account: Account): Promise<void> {
  await page.goto("/login");
  await page.getByLabel("Email address").fill(account.email);
  await page.getByLabel("Password", { exact: true }).fill(PASSWORD);
  await page.getByRole("button", { name: /sign in/i }).click();
  await expect(page).toHaveURL(/\/dashboard$/);
}

/**
 * Client-side navigation. The access token lives only in memory (XSS
 * hardening), so a full page load would sign the user out; this changes
 * the route the same way an in-app link does.
 */
export async function navigate(page: Page, route: string): Promise<void> {
  await page.evaluate((target) => {
    window.history.pushState({}, "", target);
    window.dispatchEvent(new PopStateEvent("popstate"));
  }, route);
  await expect(page).toHaveURL(new RegExp(`${route.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}$`));
}

/** Uploads through the Upload page and returns the new document id. */
export async function uploadUi(page: Page, file: string, type: "INVOICE" | "PO" = "INVOICE"): Promise<string> {
  await navigate(page, "/upload");
  await page.locator("select").first().selectOption(type);
  await page.getByLabel("Choose document").setInputFiles(file);
  await page.getByRole("button", { name: "Upload document" }).click();
  const review = page.getByRole("link", { name: "Track extraction & review" });
  await expect(review).toBeVisible();
  const href = await review.getAttribute("href");
  const id = href?.split("/")[2];
  expect(id).toBeTruthy();
  return id as string;
}

/** Opens the review page and waits until background extraction finished. */
export async function openReview(page: Page, id: string): Promise<void> {
  await navigate(page, `/documents/${id}/review`);
  await expect(page.getByRole("button", { name: "Save verified data" })).toBeVisible();
  await expect(page.getByText(/^Processing$/i)).toHaveCount(0, { timeout: 90_000 });
}

const MIME: Record<string, string> = { ".pdf": "application/pdf", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png" };

export const mimeFor = (file: string) => MIME[path.extname(file).toLowerCase()] ?? "application/octet-stream";

export async function uploadByApi(api: APIRequestContext, file: string, type: "INVOICE" | "PO"): Promise<string> {
  const fs = await import("node:fs");
  const response = await api.post("/documents", {
    multipart: {
      document_type: type,
      file: { name: path.basename(file), mimeType: mimeFor(file), buffer: fs.readFileSync(file) },
    },
  });
  expect(response.status(), await response.text()).toBe(201);
  return (await response.json()).document_id as string;
}

/** Waits until background extraction has finished (status left UPLOADED/PROCESSING). */
export async function waitForExtraction(api: APIRequestContext, id: string): Promise<Record<string, unknown>> {
  let current: Record<string, unknown> = {};
  await expect
    .poll(async () => {
      current = await (await api.get(`/documents/${id}`)).json();
      return String(current.status);
    }, { timeout: 90_000, intervals: [500, 1000, 2000] })
    .not.toMatch(/^(UPLOADED|PROCESSING)$/);
  return current;
}

export async function saveByApi(api: APIRequestContext, id: string, data: Record<string, unknown>): Promise<void> {
  const current = await waitForExtraction(api, id);
  const response = await api.put(`/documents/${id}/data`, {
    data: { revision: current.updated_at, data, note: "E2E fixture data" },
  });
  expect(response.status(), await response.text()).toBe(200);
}
