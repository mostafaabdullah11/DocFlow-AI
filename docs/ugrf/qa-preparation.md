# UGRF Q&A preparation (QA-02-J)

Thirty likely questions with the agreed short answers. Numbers come from
`evidence-pack.md`. *Owner* is who answers on the day.

| # | Question | Agreed answer | Owner |
|---|---|---|---|
| 1 | Why synthetic data? | Real invoices contain personal and business data we are not allowed to collect. Synthetic sets let us control the splits and publish the ground truth. The cost is optimism, and we say so in the limitations. | M2 |
| 2 | How do you know the test set wasn't tuned on? | The splits are by template or thread, and the manifests are hashed and frozen. The copilot gate set was written independently and hashed before it was evaluated. | M6 |
| 3 | Why is Arabic scan accuracy low? | The runtime image lacks the Tesseract Arabic pack, so scans fall back. Text PDFs reach 98.9 %. Installing the pack is the fix, and we report the number as it is. | M2/M5 |
| 4 | What does "calibrated" mean here? | When the system says 0.9, it is right about 90 % of the time. ECE is 0.035, and none of the 260 values at ≥ 0.80 confidence were wrong. | M2 |
| 5 | Why not use a large language model? | Privacy and cost: documents stay on the server and processing works offline. An optional LLM path exists but is disabled by default. | M2 |
| 6 | Can the AI approve or pay something? | No. AI only proposes. Postings need a human preview and confirmation, and the database rejects AI-created decisions (tested). | M3 |
| 7 | What if two POs look equally good? | The matcher abstains and shows the candidates. In 37 of 37 no-answer cases it did not associate. | M2 |
| 8 | How do you prevent one company seeing another's data? | PostgreSQL row-level security with FORCE on every tenant table, plus API checks. Isolation suites pass at both the database and API level. | M1 |
| 9 | Is the audit log tamper-proof? | Tamper-evident. It is a hash chain the application cannot update or delete, and verification reports the first broken row. A superuser could still alter it, and the chain would show that. | M3 |
| 10 | How is 2FA implemented? | TOTP with single-use recovery codes. It is required for privileged roles. Replayed steps are refused, and the challenge is burned after 5 wrong codes. | M3 |
| 11 | Is it connected to Gmail / ETA? | No. Both connectors are implemented read-only and tested against simulators. Live access needs authorisation we don't have. | M3 |
| 12 | Can the ETA connector change tax records? | No. It has no write path, and tests fail if any non-GET call is attempted. | M3/M6 |
| 13 | What stops a malicious e-mail? | Mail text is data, never instructions. Attachments are type-checked, macros are refused, formulas are not evaluated, and size limits apply. | M5 |
| 14 | How do you handle partial invoices? | An append-only ledger: each allocation is an event, and balances are views. For example, 500k PO + 150k + 200k gives 350k invoiced and 70 %. | M3 |
| 15 | How do you know balances are right? | Property tests over random invoice and credit sequences compare the views with an independent recomputation from raw events, with 0 failures. | M6 |
| 16 | What happens if the same e-mail arrives twice? | It is deduplicated by provider id and content hash. A full replay of 1,000 messages created no new documents. | M3/M6 |
| 17 | Separation of duties? | The uploader and the reviewer cannot approve. High amounts need a second, different approver. Foreign currency needs an Admin. | M3 |
| 18 | How fast is it? | Local p95 is 36–75 ms for main reads. Production load tests are still planned. | M5 |
| 19 | Is it deployed? | Containers, HTTPS config, monitoring and backups are prepared. Production VM evidence is listed as pending in our release readiness. | M5 |
| 20 | How do you back up? | Encrypted (age) backups with checksums and a freshness metric that alerts. A restore drill was done locally. | M5 |
| 21 | What did users think? | The study is planned (≥ 6 participants, SUS, evidence on/off). We will not quote results before it runs. | M6 |
| 22 | Why should evidence highlighting help? | It shortens the search for the source value. Measuring that is RQ3's user part, which is planned. | M6 |
| 23 | How does the copilot avoid hallucinating numbers? | Answers are filled from fixed SQL query results, and tests assert that no invented numbers appear. | M2/M3 |
| 24 | Arabic dialects in the copilot? | The independent set mixes MSA and Egyptian colloquial, with Arabic accuracy 0.94. | M2 |
| 25 | What is the biggest limitation? | Synthetic data and simulated connectors. The next step is a pilot with real, consented documents. | M6 |
| 26 | Cost to run? | One small VM, open-source components and no paid AI API by default. | M5 |
| 27 | Accessibility? | Keyboard paths, RTL and dark mode are implemented. The automated axe audit is planned on staging. | M4 |
| 28 | How was the work split? | Six members: DB, AI, backend, frontend, DevOps, QA, each owning features F-01…F-45. | All |
| 29 | Is it legally compliant (e.g. data protection, e-invoicing)? | We make no compliance claim. We designed for minimisation and read-only access. | M6 |
| 30 | What would you do with more time? | Real-document pilot, the Arabic OCR pack, live sandbox access, a latency histogram and the user study. | M6 |
