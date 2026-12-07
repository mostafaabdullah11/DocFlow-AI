// QA-01 §V Scenario 4 — failed AI extraction and manual entry:
// an unreadable document ends as FAILED, stays reviewable, and an employee
// enters the data by hand, reviews and approves it.

import { expect, test } from "@playwright/test";

import { loginUi, openReview, registerByApi, testData, uploadUi } from "./fixtures/helpers";

test("a failed extraction can be completed manually and approved", async ({ page }) => {
  const account = await registerByApi("failed");
  await loginUi(page, account);

  const id = await uploadUi(page, testData("blank_unreadable.pdf"));
  await openReview(page, id);
  await expect(page.getByText("Extraction failed").first()).toBeVisible();

  await page.getByLabel("Invoice number", { exact: true }).fill("INV-MANUAL-001");
  await page.getByLabel("Supplier", { exact: true }).fill("Manual Entry Supplies");
  await page.getByLabel("Document date", { exact: true }).fill("2026-10-20");
  await page.getByLabel("Currency", { exact: true }).fill("EGP");
  await page.getByLabel("Subtotal", { exact: true }).fill("200.00");
  await page.getByLabel("Tax amount", { exact: true }).fill("28.00");
  await page.getByLabel("Discount amount", { exact: true }).fill("0.00");
  await page.getByLabel("Total amount", { exact: true }).fill("228.00");

  if (await page.getByLabel("Description item 1").count() === 0) {
    await page.getByRole("button", { name: "+ Add line item" }).click();
  }
  await page.getByLabel("Description item 1").fill("Manual service");
  await page.getByLabel("Quantity item 1").fill("2");
  await page.getByLabel("Unit price item 1").fill("100.00");
  await page.getByLabel("Line total item 1").fill("200.00");

  await page.getByLabel("Manual verification note").fill("E2E: entered from the paper original");
  await page.getByRole("button", { name: "Save verified data" }).click();
  await expect(page.getByRole("button", { name: "Mark reviewed" })).toBeEnabled();

  await page.getByRole("button", { name: "Mark reviewed" }).click();
  page.once("dialog", (dialog) => dialog.accept());
  await page.getByRole("button", { name: "Approve document" }).click();
  await expect(page.getByText("Document approved successfully.")).toBeVisible();
  // The original AI outcome is still visible after manual correction.
  await expect(page.getByText("Extraction failed").first()).toBeVisible();
});
