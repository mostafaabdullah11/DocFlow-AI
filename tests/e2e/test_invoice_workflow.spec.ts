// QA-01 §V Scenario 1 — complete invoice workflow:
// register → login → upload → processing → review → validation issue →
// correct → save → mark reviewed → approve → export.

import { expect, test } from "@playwright/test";
import fs from "node:fs";

import { PASSWORD, loginUi, navigate, openReview, sample, uniqueEmail, uploadUi } from "./fixtures/helpers";

test("an employee takes an invoice from upload to export", async ({ page }) => {
  const email = uniqueEmail("invoice");
  const company = `E2E Invoice Co ${Date.now()}`;

  // Register a company through the UI.
  await page.goto("/register");
  await page.getByLabel("Company name").fill(company);
  await page.getByLabel("Administrator full name").fill("E2E Invoice Admin");
  await page.getByLabel("Email address").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(PASSWORD);
  await page.getByLabel("Confirm password", { exact: true }).fill(PASSWORD);
  await page.getByRole("checkbox").check();
  await page.getByRole("button", { name: /create company/i }).click();
  await expect(page.getByText("Your company is ready.")).toBeVisible();

  // Log in.
  await loginUi(page, { email, company });

  // Upload an invoice and follow its processing.
  const id = await uploadUi(page, sample("invoice_with_items_01.pdf"));
  await openReview(page, id);
  const number = page.getByLabel("Invoice number");
  await expect(number).not.toHaveValue("");
  const invoiceNumber = await number.inputValue();

  // Introduce a wrong total: the backend reports an R1 validation error.
  const total = page.getByLabel("Total amount");
  const correctTotal = await total.inputValue();
  await total.fill("99999.00");
  await page.getByLabel("Manual verification note").fill("E2E: wrong total entered on purpose");
  await page.getByRole("button", { name: "Save verified data" }).click();
  await expect(page.getByText(/R1/).first()).toBeVisible();

  // Correct the value and save again: the R1 issue disappears.
  await total.fill(correctTotal);
  await page.getByLabel("Manual verification note").fill("E2E: total corrected from the original");
  await page.getByRole("button", { name: "Save verified data" }).click();
  await expect(page.getByText(/R1/)).toHaveCount(0);

  // Review and approve (confirmation dialog accepted).
  await page.getByRole("button", { name: "Mark reviewed" }).click();
  const approve = page.getByRole("button", { name: "Approve document" });
  await expect(approve).toBeEnabled();
  page.once("dialog", (dialog) => dialog.accept());
  await approve.click();
  await expect(page.getByText("Document approved successfully.")).toBeVisible();
  await expect(page.getByLabel("Invoice number")).toBeDisabled();

  // Export the approved data as CSV and inspect the file.
  await navigate(page, "/export");
  await page.getByRole("button", { name: /CSV/ }).first().click();
  const [download] = await Promise.all([
    page.waitForEvent("download"),
    page.getByRole("button", { name: "Download CSV" }).click(),
  ]);
  expect(download.suggestedFilename()).toMatch(/\.csv$/);
  const csv = fs.readFileSync(await download.path(), "utf-8");
  expect(csv).toContain(invoiceNumber);
  expect(csv.split(/\r?\n/)[0]).toContain("Line total");
});
