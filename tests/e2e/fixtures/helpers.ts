// Shared helpers for the DocFlow AI browser tests.
//
// UI actions are used for everything a scenario is meant to verify.
// The REST API is used only to prepare data quickly (fixtures), never
// to replace the behaviour under test.

import { expect, request, type APIRequestContext, type Page } from "@playwright/test";
import { createHmac } from "node:crypto";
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

type TestSession = { secret: string; usedStep?: number; token?: string };
const sessions = new Map<string, TestSession>();

async function nextTotp(email: string, secret?: string) {
  const session = sessions.get(email) ?? { secret: secret ?? "" };
  if (secret) session.secret = secret;
  if (!session.secret) throw new Error("MFA enrollment did not return a test account secret.");
  const periodMs = 30_000;
  const current = Date.now();
  const stepStart = Math.max(Math.floor(current / periodMs), (session.usedStep ?? -1) + 1) * periodMs;
  const wait = stepStart > current ? stepStart - current + 150 : periodMs - current % periodMs < 1500 ? 1700 : 0;
  if (wait) await new Promise((resolve) => setTimeout(resolve, wait));
  const step = Math.floor(Date.now() / periodMs);
  const alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567";
  const bits = session.secret.toUpperCase().replace(/=+$/, "").split("")
    .map((character) => alphabet.indexOf(character).toString(2).padStart(5, "0")).join("");
  const key = Buffer.from((bits.match(/.{8}/g) ?? []).map((byte) => Number.parseInt(byte, 2)));
  const counter = Buffer.alloc(8);
  counter.writeBigUInt64BE(BigInt(step));
  const digest = createHmac("sha1", key).update(counter).digest();
  const offset = digest[digest.length - 1] & 15;
  const value = (digest.readUInt32BE(offset) & 0x7fffffff) % 1_000_000;
  session.usedStep = step;
  sessions.set(email, session);
  return String(value).padStart(6, "0");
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
  let token = sessions.get(account.email)?.token;
  if (!token) {
    const anonymous = await request.newContext({ baseURL: API_URL });
    try {
      const login = await anonymous.post("/auth/login", { data: { email: account.email, password: PASSWORD } });
      expect(login.status()).toBe(200);
      const challenge = await login.json();
      expect(challenge.mfa_required).toBe(true);
      const code = await nextTotp(account.email, challenge.secret);
      const verified = await anonymous.post("/auth/mfa/verify-login", {
        data: { challenge_token: challenge.challenge_token, code, email: account.email },
      });
      expect(verified.status()).toBe(200);
      token = (await verified.json()).access_token as string;
      sessions.get(account.email)!.token = token;
    } finally {
      await anonymous.dispose();
    }
  }
  expect(token).toBeTruthy();
  return request.newContext({ baseURL: API_URL, extraHTTPHeaders: { Authorization: `Bearer ${token}` } });
}

export async function loginUi(page: Page, account: Account): Promise<void> {
  await page.goto("/login");
  await page.getByLabel("Email address").fill(account.email);
  await page.getByLabel("Password", { exact: true }).fill(PASSWORD);
  const response = page.waitForResponse((result) => result.url().endsWith("/auth/login") && result.request().method() === "POST");
  await page.getByRole("button", { name: /sign in/i }).click();
  const login = await response;
  expect(login.status()).toBe(200);
  const challenge = await login.json();
  expect(challenge.mfa_required).toBe(true);
  const code = await nextTotp(account.email, challenge.secret);
  await page.locator("#login-mfa-code").fill(code);
  const verification = page.waitForResponse((result) => result.url().endsWith("/auth/mfa/verify-login") && result.request().method() === "POST");
  await page.locator("#login-submit-btn").click();
  const result = await verification;
  expect(result.status()).toBe(200);
  const session = await result.json();
  sessions.get(account.email)!.token = session.access_token;
  if (session.recovery_codes?.length) {
    await page.getByLabel("I saved my recovery codes securely.").check();
    await page.getByRole("button", { name: "Continue to workspace" }).click();
  }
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
  await page.getByRole("button", { name: type === "PO" ? "Purchase Order" : "Invoice", exact: true }).click();
  await page.getByLabel("Choose document").setInputFiles(file);
  await page.getByRole("button", { name: "Upload document", exact: true }).click();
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
  await expect(
    page.getByText("Extraction in progress. Status refreshes automatically."),
  ).toHaveCount(0, { timeout: 90_000 });
  await expect(page.getByRole("button", { name: "Reprocess document" })).toBeVisible({
    timeout: 90_000,
  });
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
