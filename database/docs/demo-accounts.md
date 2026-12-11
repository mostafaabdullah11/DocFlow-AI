# SYNTHETIC DEMO ACCOUNTS — NEVER production

Generate demo data:

```
python database/seeds/demo/build_demo.py --seed 2026
```

The generated SQL requires migrations through 138 and an isolated demo database.
Reset a disposable demo DB in one step: `make demo-reset DEMO_DATABASE_URL=.../docflow_demo`
(`database/scripts/demo_reset.py`; the name must end in `_demo` or `_test`).
The demo has Arabic and English suppliers, A1–A8 scenarios, a duplicate pair, unmatched
invoices, comments, a partial payment, an AI extraction run and a human correction.
It includes accounts at `demo-{company}-{role}@example.invalid` with company
index 0 or 1 and roles 0=OWNER, 1=ADMIN, 2=MANAGER, 3=EMPLOYEE.
All eight accounts share the **demo-only** test password `DocFlowDemo!2026`
(`argon2id` hash included in generator). Do not reuse demo accounts, IDs, emails,
password or data in production; reset/delete the demonstration DB afterward.

Company 0 = Nile Valley Trading. Company 1 = Delta Office Supplies.
All documents are fictitious; mock Gmail and ETA sources are marked **MOCK**.
Do not label any synthetic external record as connected to a live provider.
