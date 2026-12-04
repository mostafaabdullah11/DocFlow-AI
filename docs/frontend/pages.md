# DocFlow AI — Frontend Pages

Pages used in `live` mode (the production mode). Screenshots of each page are
in [`docs/user-manual/images/`](../user-manual/images/).

| Route | Component | Purpose | Main API calls |
|---|---|---|---|
| `/register` | `RegisterPage` | Create a company and its administrator. Client-side checks for required fields and matching passwords; duplicate e-mail error from the backend is shown. | `POST /auth/register-company` |
| `/login` | `LoginPage` | Sign in. Normalises the e-mail, disables the button while loading, shows a generic error on failure. | `POST /auth/login`, `GET /auth/me` |
| `/dashboard` | `LocalDashboardPage` | Six counters (uploaded, processed, awaiting review, approved, potential duplicates, validation warnings), each linking to the filtered document list; quick actions. | `GET /dashboard` |
| `/upload` | `LocalUploadPage` + `LiveDocumentUpload` | Choose INVOICE or PO, select a PDF/JPG/PNG (type and 10 MB checked before sending), upload, then follow the "Track extraction & review" link. | `POST /documents` |
| `/documents` | `LocalDocumentsPage` | Paginated list with search (file name, number, supplier), type/status/date filters and dashboard buckets. | `GET /documents` |
| `/documents/:id` | `LocalDocumentDetailsPage` | Read-only document summary, original file download and link to the review page. | `GET /documents/{id}`, `GET /documents/{id}/file` |
| `/documents/:id/review` | `DocumentReviewPage` | Main workflow page (see below). | many — see below |
| `/export` | `LocalExportPage` | Choose CSV or Excel and optional filters; downloads approved documents only. | `POST /exports` |
| `/admin/users` | `UsersPage` | ADMIN only: list company users and create employees. | `GET /users`, `POST /users` |

## Review page sections (`/documents/:id/review`)

1. **Processing status** — status badge, extraction outcome (Success /
   Partial / Extraction failed), method (PDF text / OCR); *Refresh* and
   *Reprocess document*; automatic polling while processing.
2. **Document preview** — `DocumentViewer` renders the original PDF/image with
   page navigation, zoom and *Download original*.
3. **OCR / extracted text** — read-only source text.
4. **Review and correct fields** — header fields with a confidence badge per
   field (percentage, or *Not scored*; low values highlighted with an R6
   warning), editable line items (*+ Add line item*, *Remove*), mandatory
   *Manual verification note*, *Save verified data*.
5. **Validation issues and duplicate decisions** — R1–R6 issues with severity,
   *Acknowledge* (with *Decision note*), potential duplicates with matched
   number/supplier, *View matched document*, *Dismiss* or *Confirm duplicate*
   (confirmation dialog; a note is required).
6. **Compare with a purchase order** — select a PO from the same supplier,
   *Compare documents*, comparison table with differences highlighted, stale
   indicator, *Open purchase order*, *Remove comparison*.
7. **Review and approval** — *Mark reviewed*; *Approve document* (ADMIN, with a
   confirmation dialog). Blocking reasons from the backend are shown.
   Approved and duplicate documents become read-only.

## Feedback and accessibility

* Loading indicators on every data load; errors shown in `role="alert"`
  regions with the backend message.
* Form fields have visible labels (`<label>` / `aria-label`), so they are
  reachable by screen readers and by the automated tests.
* Unsaved edits trigger a leave-page warning (`useUnsavedChanges`).
* Responsive CSS breakpoints at 1120 px, 840 px and 570 px (`styles/aries.css`)
  adapt the layout; a manual check on real mobile devices is still open
  (see `docs/testing/uat-results.md`).
