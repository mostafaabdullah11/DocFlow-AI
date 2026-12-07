"""Offline guarantee of the M2 AI modules (AI-02 testing requirement):
every intelligence entry point runs with outbound connections refused and
records 0 attempts; models are local JSON files (no pickle, no download)."""

import json
import socket
from pathlib import Path

import conftest

MODELS = Path(__file__).resolve().parents[1] / "models"


def test_intelligence_entry_points_make_no_connection(monkeypatch):
    attempts = []
    real = socket.socket.connect

    def spy(self, address):
        attempts.append(address)
        return real(self, address)

    monkeypatch.setattr(socket.socket, "connect", spy)
    monkeypatch.delenv("DOCFLOW_EMBEDDING_MODEL_DIR", raising=False)

    from ai.intelligence import anomalies, duplicates, forecasting, hybrid_matching, matching, semantic
    from ai.intelligence.copilot import answers, nlu
    from ai.intelligence.mail import classifier

    invoice = {"id": "i", "supplier_name": "ABC", "number": "INV-1", "date": "2026-11-01", "total_amount": "100.00",
               "po_reference": "PO-1", "items": [{"description": "كرسي مكتب", "quantity": "1", "unit_price": "100"}]}
    po = {"id": "p", "number": "PO-1", "supplier_name": "ABC", "date": "2026-10-01", "total_amount": "100.00",
          "items": [{"description": "office chair", "quantity": "1", "unit_price": "100"}]}
    anomalies.detect(invoice, {"today": "2026-11-30"})
    duplicates.find_duplicates(invoice, [dict(invoice, id="j")])
    matching.suggest(invoice, [po])
    hybrid_matching.decide(hybrid_matching.rank(invoice, [po]))
    forecasting.forecast([float(i) for i in range(1, 13)], start="2025-12")
    classifier.classify("Subject: Invoice\n\nour invoice")
    answers.render(nlu.parse("How much did we spend last month?").intent, "en", {"amount": 1, "count": 1})
    assert semantic.embedder_status()["embedder"].startswith("bilingual-concepts")
    assert attempts == []
    assert conftest.BLOCKED_CONNECTIONS == []


def test_models_are_json_with_provenance():
    names = {p.name for p in MODELS.iterdir() if p.is_file()}
    assert {"ranker_v1.json", "calibration_v1.json", "copilot_intents_v1.json", "mail_classifier_v1.json",
            "matching_calibration_v1.json"} <= names
    assert not any(n.endswith((".pkl", ".pickle", ".joblib", ".pt")) for n in names)
    copilot = json.loads((MODELS / "copilot_intents_v1.json").read_text(encoding="utf-8"))
    assert copilot["model"]["meta"]["trained_on"] == "D8 train" and "decision" in copilot
    mail = json.loads((MODELS / "mail_classifier_v1.json").read_text(encoding="utf-8"))
    assert mail["temperature_fitted_on"] == "D9 dev"
    platt = json.loads((MODELS / "matching_calibration_v1.json").read_text(encoding="utf-8"))
    assert platt["fitted_on"] == "D10 dev" and platt["method"] == "platt"
