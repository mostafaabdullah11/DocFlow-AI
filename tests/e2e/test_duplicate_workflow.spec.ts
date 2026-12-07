// QA-01 §V Scenario 2 — duplicate invoice workflow:
// upload the same invoice twice → duplicate warning → inspect the matched
// document → confirm the duplicate → document becomes DUPLICATE (read-only).

import { expect, test } from "@playwright/test";

import { loginUi, openReview, registerByApi, sample, uploadUi } from "./fixtures/helpers";

test("the same invoice uploaded twice is flagged and confirmed as duplicate", async ({ page }) => {
  const account = await registerByApi("duplicate");
  await loginUi(page, account);

  const first = await uploadUi(page, sample("invoice_with_items_01.pdf"));
  const second = await uploadUi(page, sample("invoice_with_items_01.pdf"));
  expect(second).not.toBe(first);

  await openReview(page, second);
  await expect(page.getByText("Potential duplicate")).toBeVisible();
  const matched = page.getByRole("link", { name: "View matched document" });
  await expect(matched).toHaveAttribute("href", `/documents/${first}`);

  await page.getByLabel("Decision note").fill("E2E: identical file uploaded twice");
  page.once("dialog", (dialog) => dialog.accept());
  await page.getByRole("button", { name: "Confirm duplicate" }).click();

  await expect(page.getByRole("button", { name: "Confirm duplicate" })).toHaveCount(0);
  await expect(page.getByText(/confirmed/i).first()).toBeVisible();
  await expect(page.getByLabel("Invoice number")).toBeDisabled();

  // The matched (original) document can be opened and is not affected.
  await matched.click();
  await expect(page).toHaveURL(new RegExp(`/documents/${first}$`));
});
