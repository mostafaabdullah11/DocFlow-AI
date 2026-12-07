// QA-01 §V Scenario 3 — invoice ↔ purchase-order matching:
// PO 100 × 50 EGP vs invoice 100 × 55 EGP → unit-price difference 5.00 and
// total difference 500.00 are displayed and the comparison is stored.

import { expect, test } from "@playwright/test";

import { apiAs, loginUi, openReview, registerByApi, sample, saveByApi, uploadByApi } from "./fixtures/helpers";

test("a 50 vs 55 EGP unit-price difference is reported and saved", async ({ page }) => {
  const account = await registerByApi("matching");
  const api = await apiAs(account);

  // Fixture data: real uploads, then the agreed business values.
  const po = await uploadByApi(api, sample("po_01.pdf"), "PO");
  await saveByApi(api, po, {
    number: "PO-E2E-100", supplier_name: "ABC Supplies", business_date: "2026-10-01",
    currency: "EGP", total_amount: "5000.00",
    items: [{ description: "Product A", quantity: "100", unit_price: "50.00", line_total: "5000.00" }],
  });
  const invoice = await uploadByApi(api, sample("invoice_with_items_01.pdf"), "INVOICE");
  await saveByApi(api, invoice, {
    number: "INV-E2E-555", supplier_name: "ABC Supplies", business_date: "2026-10-20",
    currency: "EGP", subtotal: "5500.00", tax_amount: "0.00", discount_amount: "0.00",
    total_amount: "5500.00",
    items: [{ description: "Product A", quantity: "100", unit_price: "55.00", line_total: "5500.00" }],
  });

  await loginUi(page, account);
  await openReview(page, invoice);

  const select = page.getByLabel("Purchase order from same supplier");
  await expect(select.locator("option", { hasText: "PO-E2E-100" })).toHaveCount(1);
  await select.selectOption(po);
  await page.getByRole("button", { name: "Compare documents" }).click();

  const unitPrice = page.getByRole("row", { name: /Unit price/ });
  await expect(unitPrice).toContainText("55.00");
  await expect(unitPrice).toContainText("50.00");
  await expect(unitPrice).toContainText("5.00");
  await expect(unitPrice).toHaveClass(/wf-difference/);
  await expect(page.getByRole("row", { name: /Total amount/ })).toContainText("500.00");
  await expect(page.getByText(/has differences/i).first()).toBeVisible();

  // The comparison is persisted server-side.
  const stored = await (await api.get(`/documents/${invoice}/matches`)).json();
  expect(stored[0].result).toBe("HAS_DIFFERENCES");
  await api.dispose();
});
