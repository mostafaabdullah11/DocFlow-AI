# SYNTHETIC DEMO ACCOUNTS — NEVER production

Generate demo data:

```
python database/seeds/demo/build_demo.py --seed 2026
```

The generated SQL requires migrations through 136 and an isolated demo database.
It includes accounts at `demo-{company}-{role}@example.invalid` with company
index 0 or 1 and roles 0=OWNER, 1=ADMIN, 2=MANAGER, 3=EMPLOYEE.
All eight accounts share the **demo-only** test password `DocFlowDemo!2026`
(`argon2id` hash included in generator). Do not reuse demo accounts, IDs, emails,
password or data in production; reset/delete the demonstration DB afterward.

Company 0 = Nile Valley Trading. Company 1 = Delta Office Supplies.
All documents are fictitious; mock Gmail and ETA sources are marked **MOCK**.
Do not label any synthetic external record as connected to a live provider.
