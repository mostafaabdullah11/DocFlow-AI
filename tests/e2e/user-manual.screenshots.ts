// Captures every User Manual screenshot from the real, running application
// (FE-01 §X). Data is fictional and created in a fresh company per run.
// Images are written to docs/user-manual/images/.

import { expect, test, type Page } from "@playwright/test";
import path from "node:path";

import {
  PASSWORD, ROOT, apiAs, loginUi, navigate, openReview, registerByApi, sample,
  saveByApi, uniqueEmail, uploadByApi, uploadUi, waitForExtraction,
} from "./fixtures/helpers";

const OUT = path.join(ROOT, "docs", "user-manual", "images");

async function shot(page: Page, name: string, fullPage = true): Promise<void> {
  await page.waitForLoadState("networkidle");
  // Wait for statistics and document previews to finish loading.
  await expect(page.getByText(/^Loading/)).toHaveCount(0, { timeout: 30_000 });
  // Full-page captures of a scrolled page misplace the sticky sidebar.
  await page.evaluate(() => window.scrollTo(0, 0));
  await page.screenshot({ path: path.join(OUT, `${name}.png`), fullPage });
}

test("capture user manual screenshots", async ({ page }) => {
  // 1. Register a company.
  await page.goto("/register");
  await page.getByLabel("Company name").fill("Nile Fictional Trading");
  await page.getByLabel("Administrator full name").fill("Mona Example");
  await page.getByLabel("Email address").fill(uniqueEmail("manual-register"));
  await page.getByLabel("Password", { exact: true }).fill(PASSWORD);
  await page.getByLabel("Confirm password").fill(PASSWORD);
  await shot(page, "01-register");

  // Fixture data for a realistic workspace (fictional documents only).
  const account = await registerByApi("manual");
  const api = await apiAs(account);
  const po = await uploadByApi(api, sample("po_01.pdf"), "PO");
  await saveByApi(api, po, {
    number: "PO-2026-100", supplier_name: "ABC Supplies", business_date: "2026-10-01",
    currency: "EGP", total_amount: "5000.00",
    items: [{ description: "Product A", quantity: "100", unit_price: "50.00", line_total: "5000.00" }],
  });
  const matched = await uploadByApi(api, sample("invoice_alt_layout_03.pdf"), "INVOICE");
  await saveByApi(api, matched, {
    number: "INV-2026-555", supplier_name: "ABC Supplies", business_date: "2026-10-20",
    currency: "EGP", subtotal: "5500.00", tax_amount: "0.00", discount_amount: "0.00",
    total_amount: "5500.00",
    items: [{ description: "Product A", quantity: "100", unit_price: "55.00", line_total: "5500.00" }],
  });
  const warned = await uploadByApi(api, sample("invoice_jpg_lowq_13.jpg"), "INVOICE");
  await waitForExtraction(api, warned);

  // 2. Log in.
  await page.goto("/login");
  await page.getByLabel("Email address").fill(account.email);
  await page.getByLabel("Password", { exact: true }).fill(PASSWORD);
  await shot(page, "02-login", false);
  await loginUi(page, account);

  // 3. Upload an invoice (the same file twice to show duplicate detection later).
  await navigate(page, "/upload");
  await shot(page, "03-upload", false);
  const first = await uploadUi(page, sample("invoice_with_items_01.pdf"));
  await shot(page, "03b-upload-result", false);
  const second = await uploadUi(page, sample("invoice_with_items_01.pdf"));

  // 4. Processing results in the document list.
  await openReview(page, first);
  await openReview(page, second);
  await navigate(page, "/documents");
  await expect(page.getByText("invoice_with_items_01.pdf").first()).toBeVisible();
  await shot(page, "04-documents");

  // 5. Review extracted information with confidence indicators.
  await openReview(page, first);
  await shot(page, "05-review");

  // 6. Inspect validation issues (wrong total entered on purpose).
  const total = page.getByLabel("Total amount", { exact: true });
  const correctTotal = await total.inputValue();
  await total.fill("99999.00");
  await page.getByLabel("Manual verification note").fill("Typed the wrong total on purpose");
  await page.getByRole("button", { name: "Save verified data" }).click();
  await expect(page.getByText(/R1/).first()).toBeVisible();
  await shot(page, "06-validation-issues");

  // 9. Correct extracted information.
  await total.fill(correctTotal);
  await page.getByLabel("Manual verification note").fill("Total corrected from the paper original");
  await page.getByRole("button", { name: "Save verified data" }).click();
  await expect(page.getByText(/R1/)).toHaveCount(0);
  await shot(page, "09-corrected");

  // 10. Mark reviewed and approve.
  await page.getByRole("button", { name: "Mark reviewed" }).click();
  page.once("dialog", (dialog) => dialog.accept());
  await page.getByRole("button", { name: "Approve document" }).click();
  await expect(page.getByText("Document approved successfully.")).toBeVisible();
  await shot(page, "10-approved");

  // 7. Resolve a duplicate warning.
  await openReview(page, second);
  await expect(page.getByText("Potential duplicate")).toBeVisible();
  await page.getByLabel("Decision note").fill("Same file uploaded twice by mistake");
  await shot(page, "07-duplicate");

  // 8. Compare an invoice with a purchase order.
  await openReview(page, matched);
  await page.getByLabel("Purchase order from same supplier").selectOption(po);
  await page.getByRole("button", { name: "Compare documents" }).click();
  await expect(page.getByRole("row", { name: /Unit price/ })).toBeVisible();
  await shot(page, "08-po-matching");

  // 11. Export results.
  await navigate(page, "/export");
  await page.getByRole("button", { name: /CSV/ }).first().click();
  await shot(page, "11-export");

  // 12. Dashboard.
  await navigate(page, "/dashboard");
  await shot(page, "12-dashboard");

  // Administrator user management.
  await navigate(page, "/admin/users");
  await shot(page, "13-users");

  await api.dispose();
});
