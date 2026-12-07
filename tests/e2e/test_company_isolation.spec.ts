// QA-01 §V Scenario 5 — company data isolation:
// Company B cannot see, open or download Company A's document.

import { expect, test } from "@playwright/test";

import { apiAs, loginUi, navigate, registerByApi, sample, uploadUi } from "./fixtures/helpers";

test("another company cannot access a document or its original file", async ({ page }) => {
  const companyA = await registerByApi("isolation-a");
  const companyB = await registerByApi("isolation-b");

  await loginUi(page, companyA);
  const id = await uploadUi(page, sample("invoice_with_items_01.pdf"));

  // Log out by starting a fresh browser session for Company B.
  await page.context().clearCookies();
  await loginUi(page, companyB);

  await navigate(page, "/documents");
  await expect(page.getByText("invoice_with_items_01.pdf")).toHaveCount(0);

  await navigate(page, `/documents/${id}`);
  await expect(page.getByRole("alert").first()).toBeVisible();
  await expect(page.getByText("invoice_with_items_01.pdf")).toHaveCount(0);

  const api = await apiAs(companyB);
  expect((await api.get(`/documents/${id}`)).status()).toBe(404);
  expect((await api.get(`/documents/${id}/file`)).status()).toBe(404);
  await api.dispose();
});
