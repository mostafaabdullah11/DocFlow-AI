# DocFlow AI — User Manual

DocFlow AI reads invoices and purchase orders (PDF, JPG or PNG), extracts their
data with OCR, checks the numbers, warns about duplicates, compares invoices
with purchase orders and lets your team review, approve and export the
results.

All screenshots were taken from the running application with fictional data
(`tests/e2e/user-manual.screenshots.ts`).

**Roles**

* **Administrator** — creates the company, adds employees and approves documents.
* **Employee** — uploads, reviews, corrects, matches and exports documents.

---

## 1. Register your company

1. Open the application and choose **Create company**.
2. Enter the company name, the administrator's full name, an e-mail address
   and a password (at least 8 characters), and repeat the password.
3. Select **Create company**. You become the company's administrator.

![Registration page](user-manual/images/01-register.png)

## 2. Log in

Enter your e-mail address and password and select **Sign in**.

For security the session is kept only in the open browser tab: reloading the
page or closing the tab signs you out, and a session ends after 8 hours.

![Login page](user-manual/images/02-login.png)

## 3. Upload an invoice or purchase order

1. Select **Upload Document** in the sidebar.
2. Choose the document type (**Invoice** or **Purchase order**).
3. Select **Choose document** and pick a PDF, JPG or PNG file (maximum 10 MB,
   maximum 10 PDF pages).
4. Select **Upload document**.

![Upload page](user-manual/images/03-upload.png)

After the upload, the file is stored and extraction starts automatically.
Select **Track extraction & review** to follow it.

![Upload result](user-manual/images/03b-upload-result.png)

## 4. View processing results

Open **Documents** to see every document of your company with its status:

| Status | Meaning |
|---|---|
| Uploaded / Processing | Extraction is running — the page refreshes automatically |
| Pending review | Data is ready for a person to check |
| Reviewed | A person confirmed the data |
| Approved | Final; can be exported; no further changes |
| Duplicate | Confirmed duplicate; no further changes |

Use the search box (file name, number or supplier) and the filters to find
documents.

![Documents list](user-manual/images/04-documents.png)

## 5. Review extracted information

Open a document and select **Review**. The page shows the original document
next to the extracted fields and line items.

* Each field shows the AI **confidence** (for example *85%*). Low-confidence
  values are highlighted with a warning — check them against the original.
* *Not scored* means the value was entered or confirmed by a person.
* **OCR / extracted text** shows the text the AI read.
* If extraction failed (for example an unreadable scan), the status shows
  **Extraction failed** and you can type the data in manually.

![Review page](user-manual/images/05-review.png)

## 6. Inspect validation warnings

DocFlow AI checks the numbers every time data is extracted or saved:

| Rule | Checks |
|---|---|
| R1 | Subtotal + tax − discount = total |
| R2 | Line totals add up to the subtotal |
| R3 | Quantity × unit price = line total |
| R4 | Required fields are filled in |
| R5 | Amounts are valid numbers |
| R6 | Warning: the AI was not confident about a value |

Errors (R1–R5) must be corrected, or acknowledged with a note explaining why
the document is still correct, before approval.

![Validation issues](user-manual/images/06-validation-issues.png)

## 7. Resolve duplicate warnings

If an invoice has the same supplier and invoice number as another invoice, or
is the identical file, a **Potential duplicate** card appears.

1. Select **View matched document** to compare both documents.
2. Write a **Decision note** (required).
3. Select **Dismiss** if it is not a duplicate, or **Confirm duplicate** if it
   is. A confirmed duplicate becomes read-only and is never exported.

![Duplicate warning](user-manual/images/07-duplicate.png)

## 8. Compare an invoice with a purchase order

1. On an invoice's review page, go to **Compare with a purchase order**.
2. Choose a purchase order from the same supplier.
3. Select **Compare documents**.

Differences are highlighted. In the example the purchase order agreed
50.00 EGP per unit and the invoice charges 55.00 EGP, so the unit-price
difference is 5.00 and the total difference is 500.00. If either document is
changed later, run the comparison again before approval.

![Invoice and purchase order comparison](user-manual/images/08-po-matching.png)

## 9. Correct extracted information

1. Change any field or line item (use **+ Add line item** or **Remove** for
   lines).
2. Describe what you checked or corrected in **Manual verification note**.
3. Select **Save verified data**. The checks run again immediately.

![Corrected document](user-manual/images/09-corrected.png)

## 10. Approve a document

1. Select **Mark reviewed**.
2. An administrator selects **Approve document** and confirms.

Approval is refused — with the reason shown — if required fields are missing,
an error is not fixed or acknowledged, a duplicate is unresolved, or a saved
purchase-order comparison is out of date. Approved documents can no longer be
changed.

![Approved document](user-manual/images/10-approved.png)

## 11. Export results

1. On the dashboard select **Export documents** (or **Export CSV / Excel** under Quick actions).
2. Choose **CSV** or **Excel** and, if needed, a date range, supplier or
   document type.
3. Select **Download CSV** or **Download XLSX**. Only approved documents are
   exported, one row per line item. If nothing matches, the file contains the
   headers only.

![Export page](user-manual/images/11-export.png)

## 12. Use the dashboard

The dashboard shows six counters for your company: total uploaded, processed,
awaiting review, approved, potential duplicates and documents with validation
warnings. Select **View documents** on a counter to open the matching list.

![Dashboard](user-manual/images/12-dashboard.png)

## Administrator: manage your team

Administrators open **Team Management** to see all users and add employee
accounts.

![Team management](user-manual/images/13-users.png)

## Troubleshooting

| Problem | What to do |
|---|---|
| "Session expired" | Sign in again (sessions last 8 hours and end when the page is reloaded). |
| "Unsupported file type" | Use PDF, JPG or PNG; the file content must match its extension. |
| "Document changed. Refresh before continuing." | Someone else changed the document; select **Refresh** and repeat your change. |
| Extraction failed | Enter the data manually on the review page, or select **Reprocess document**. |
| Approve button disabled | Mark the document as reviewed first; only administrators can approve. |
