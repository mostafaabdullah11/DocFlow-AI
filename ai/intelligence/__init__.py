"""DocFlow AI intelligence library (AI-02).

Pure, deterministic, offline functions: they take plain Python inputs, never
touch the database or the network, and return plain data. The Backend (M3)
supplies histories and candidates and persists the results.

Modules
-------
normalize    Arabic/English text, digit, amount, date and key normalization
suppliers    supplier keys and resolution (F-08)
duplicates   duplicate detection v2 (F-06)
anomalies    explainable anomaly signals A1-A8 and risk score (F-05)
matching     invoice <-> PO candidate scoring and line alignment (F-08)
semantic     bilingual concept embedder used by hybrid matching (F-36)
hybrid_matching  rules + semantic MatchingCandidate and allocation proposals (F-36/F-37)
forecasting  spend forecasting and spending analysis (F-07)
po_events    PO new/duplicate/revision/cancellation and credit-note interpretation (F-39)
lifecycle    delivery/payment *signals* (never confirmed facts) (F-38)
copilot      bilingual question understanding and answer templates (F-04)
mail         email/thread classification (F-33)
"""
