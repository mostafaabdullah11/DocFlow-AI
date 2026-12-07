"""Unit tests: anomalies A1-A8, matching, forecasting, hybrid matching, PO events,
lifecycle signals and the offline semantic embedder (AI-02-G/H/I/P/Q/R)."""

import json
import math

import pytest

from ai.intelligence import anomalies, forecasting, hybrid_matching as hm, lifecycle, matching, po_events, semantic

TODAY = "2026-11-30"


def codes(result):
    return {s["code"] for s in result["signals"]}


# --------------------------------------------------------------------------- anomalies

def test_a1_amount_outlier_and_constant_history_floor():
    ctx = {"supplier_totals": [1000, 1100, 950, 1050, 1000, 980], "today": TODAY}
    assert "A1" in codes(anomalies.detect({"total_amount": "9000"}, ctx))
    assert "A1" not in codes(anomalies.detect({"total_amount": "1020"}, ctx))
    flat = {"supplier_totals": [8000] * 8, "today": TODAY}
    assert "A1" not in codes(anomalies.detect({"total_amount": "6022.14"}, flat))   # 25% off a flat history
    assert "A1" in codes(anomalies.detect({"total_amount": "40000"}, flat))
    few = {"supplier_totals": [1000] * 4, "today": TODAY}
    assert "A1" not in codes(anomalies.detect({"total_amount": "90000"}, few))      # < 5 prior totals


def test_robust_z_edge_cases():
    assert anomalies.robust_z(5, []) is None
    assert anomalies.robust_z(0, [0, 0, 0]) == 0.0
    assert anomalies.robust_z(1, [0, 0, 0]) == math.inf


def test_a2_price_increase_against_history_or_po():
    doc = {"items": [{"description": "Office Chair", "unit_price": "130"},
                     {"description": "Desk", "unit_price": "100", "item_code": "D1"},
                     {"description": "Lamp", "unit_price": None}]}
    ctx = {"last_prices": {"desc:office chair": "100"}, "po_prices": {"code:D1": "70"}, "today": TODAY}
    signals = [s for s in anomalies.detect(doc, ctx)["signals"] if s["code"] == "A2"]
    assert len(signals) == 2
    assert {s["values"]["reference"] for s in signals} == {"last approved price", "matched PO price"}


def test_a3_split_invoice():
    doc = {"id": "n", "supplier_name": "ABC Co", "date": "2026-11-10", "total_amount": "9000"}
    ctx = {"approver_limit": "10000", "today": TODAY,
           "recent_invoices": [{"id": "o", "supplier_name": "ABC", "date": "2026-11-07", "total_amount": "8000"},
                               {"id": "far", "supplier_name": "ABC", "date": "2026-10-01", "total_amount": "8000"}]}
    sig = [s for s in anomalies.detect(doc, ctx)["signals"] if s["code"] == "A3"][0]
    assert sig["values"]["invoices"] == ["n", "o"]
    ctx["recent_invoices"] = ctx["recent_invoices"][1:]
    assert "A3" not in codes(anomalies.detect(doc, ctx))


def test_a4_a5_a6_a7_a8():
    ctx = {"today": TODAY}
    assert "A4" in codes(anomalies.detect({"total_amount": "5000"}, ctx))
    assert "A4" not in codes(anomalies.detect({"total_amount": "5000", "items": [{"description": "x"}]}, ctx))
    assert "A5" in codes(anomalies.detect({"date": "2027-01-05"}, ctx))
    assert "A5" in codes(anomalies.detect({"date": "2024-01-05"}, ctx))
    assert "A5" in codes(anomalies.detect({"date": "2026-11-01", "po_date": "2026-11-05"}, ctx))
    assert "A5" not in codes(anomalies.detect({"date": "2026-11-01"}, ctx))
    new_supplier = {"today": TODAY, "supplier_document_count": 0, "company_totals": [100, 200, 300, 400, 500, 600]}
    assert "A6" in codes(anomalies.detect({"total_amount": "5000.5"}, new_supplier))
    assert "A6" not in codes(anomalies.detect({"total_amount": "150"}, new_supplier))
    tax = {"today": TODAY, "supplier_tax_rates": [0.14, 0.14, 0.14]}
    assert "A7" in codes(anomalies.detect({"subtotal": "1000", "tax_amount": "50"}, tax))
    assert "A7" not in codes(anomalies.detect({"subtotal": "1000", "tax_amount": "140"}, tax))
    corrections = [{"field": "total_amount", "old_value": "1", "new_value": "2", "confidence": 0.97, "has_evidence": True},
                   {"field": "date", "old_value": "1", "new_value": "2", "confidence": 0.5, "has_evidence": True}]
    result = anomalies.detect({"corrections": corrections}, ctx)
    assert [s["code"] for s in result["signals"]] == ["A8"]


def test_risk_score_levels_and_resolved_signals():
    high = anomalies._signal("A1", "x")
    assert anomalies.risk([high, high]) == (80, "HIGH")
    assert anomalies.risk([anomalies._signal("A2", "x")]) == (20, "LOW")
    assert anomalies.risk([anomalies._signal("A2", "x"), anomalies._signal("A4", "x")]) == (30, "MEDIUM")
    assert anomalies.risk([{"severity": "HIGH", "resolved": True}]) == (0, "LOW")
    assert anomalies.risk([high] * 5)[0] == 100


def test_recent_window_and_item_key():
    from datetime import date
    docs = [{"date": "2026-11-01"}, {"date": "2026-01-01"}, {"date": None}]
    assert anomalies.recent_window(docs, date(2026, 11, 30), 60) == [docs[0]]
    assert anomalies.item_key({"item_code": "A1"}) == "code:A1"
    assert anomalies.item_key({"description": "Office  Chair"}) == "desc:office chair"


# --------------------------------------------------------------------------- matching (rules)

INV = {"id": "i1", "po_reference": "PO-2026-001", "supplier_name": "ABC Supplies", "total_amount": "3420.00",
       "date": "2026-11-10", "currency": "EGP",
       "items": [{"description": "Laptop", "quantity": "2", "unit_price": "1500"},
                 {"description": "Mouse", "quantity": "3", "unit_price": "100"}]}
PO_GOOD = {"id": "p1", "number": "PO 2026/001", "supplier_name": "ABC Supplies LLC", "total_amount": "3420.00",
           "date": "2026-11-01", "currency": "EGP",
           "items": [{"description": "Mouse", "quantity": "3", "unit_price": "100"},
                     {"description": "Laptop computer", "quantity": "2", "unit_price": "1500"}]}
PO_OTHER = {"id": "p2", "number": "PO-2026-777", "supplier_name": "Delta Office", "total_amount": "900.00",
            "date": "2026-06-01", "items": [{"description": "Paper", "quantity": "10", "unit_price": "90"}]}


def test_rule_matching_suggest_strong():
    out = matching.suggest(INV, [PO_OTHER, PO_GOOD])
    assert out[0]["po_id"] == "p1" and out[0]["strong"]
    assert out[0]["lines"]["aligned"][0] == {"invoice_line": 0, "po_line": 1, "score": out[0]["lines"]["aligned"][0]["score"]}
    assert not out[1]["strong"]
    assert matching.suggest(INV, []) == []


def test_align_lines_unmatched_and_empty():
    result = matching.align_lines([{"description": "Cement"}], [{"description": "Laptop"}])
    assert result["aligned"] == [] and result["unmatched_invoice_lines"] == [0]
    assert matching.align_lines([], [])["share"] == 0.0
    assert matching.description_similarity(None, "x") == 0.0


def test_price_changes():
    rows = matching.price_changes([{"description": "Chair", "unit_price": "125"},
                                   {"description": "Desk", "unit_price": "70"},
                                   {"description": "Lamp", "unit_price": "10"}],
                                  {"desc:chair": "100", "desc:desk": "100", "desc:lamp": "10"})
    assert [(r["item"], r["direction"]) for r in rows] == [("Chair", "UP"), ("Desk", "DOWN")]


# --------------------------------------------------------------------------- forecasting

def test_forecast_insufficient_data():
    out = forecasting.forecast([("2026-01", 1.0)] * 5)
    assert out["status"] == "INSUFFICIENT_DATA" and out["forecast"] == []


def test_forecast_selects_method_and_months():
    series = [(f"2026-{m:02d}", 1000.0 + 100 * m) for m in range(1, 11)]
    out = forecasting.forecast(series)
    assert out["status"] == "OK" and out["method"] in forecasting.METHODS
    assert [p["month"] for p in out["forecast"]] == ["2026-11", "2026-12", "2027-01"]
    for p in out["forecast"]:
        assert p["lower_80"] <= p["forecast"] <= p["upper_80"] or p["lower_80"] == 0.0
    plain = forecasting.forecast([5.0] * 8, start="2025-11")
    assert plain["forecast"][0]["month"] == "2026-07"
    assert forecasting.forecast([5.0] * 8)["forecast"][0]["month"] == "+1"
    assert forecasting.forecast(series) == out                      # deterministic


def test_forecast_helpers():
    assert forecasting.smape([0, 0], [0, 0]) == 0.0
    assert forecasting.smape([100], [50]) == pytest.approx(66.6667, rel=1e-3)
    assert forecasting.last_value([1, 2, 3], 2) == [3.0, 3.0]
    assert forecasting.moving_average_3([1, 2, 3, 6], 1) == [pytest.approx(11 / 3)]
    assert forecasting.holt([1], 2) == [1.0, 1.0]
    assert forecasting.backtest([1, 2], "last_value")[0] == math.inf
    docs = [{"date": "2026-01-15", "total_amount": "100"}, {"date": "2026-03-02", "total_amount": 50},
            {"date": None, "total_amount": 9}]
    series = forecasting.monthly_totals(docs)
    assert series == [("2026-01", 100.0), ("2026-02", 0.0), ("2026-03", 50.0)]
    assert forecasting.monthly_totals([]) == []
    mom = forecasting.month_over_month(series)
    assert mom[0]["change"] == -100.0 and mom[1]["change_pct"] is None
    shares = forecasting.supplier_shares([{"supplier_name": "A Co", "total_amount": 75},
                                          {"supplier_name": "A", "total_amount": 25},
                                          {"supplier_name": "B", "total_amount": 100}, {"total_amount": None}])
    assert shares["suppliers"][0]["share"] == 0.5 and shares["documents"] == 3
    assert forecasting.current_month(__import__("datetime").date(2026, 2, 3)) == "2026-02"


def test_forecast_combination_is_mean_of_components():
    hist = [10.0, 12.0, 11.0, 15.0, 14.0, 16.0]
    parts = [forecasting.last_value(hist, 2), forecasting.moving_average_3(hist, 2), forecasting.holt(hist, 2, 0.4, 0.1)]
    expect = [sum(p[h] for p in parts) / 3 for h in range(2)]
    assert forecasting.combination(hist, 2) == [pytest.approx(v) for v in expect]


def test_forecast_selection_margin_keeps_baseline_unless_clearly_better():
    # dev-tuned constants (ai-eval/tune_forecasting.py on the D7 dev split, never the test split)
    assert forecasting.SELECTION_MARGIN == 0.30 and forecasting.USE_COMBINATION is True
    noisy = [100, 130, 90, 125, 95, 120, 105, 128, 92, 118, 101, 124]
    loose = forecasting.forecast(noisy, margin=0.0, use_combination=True)
    strict = forecasting.forecast(noisy, margin=0.99, use_combination=True)
    assert strict["method"] == "last_value"                                     # nothing beats it by 99 %
    assert loose["backtest_smape"] <= loose["baseline_smape"]                    # margin 0 = plain argmin
    assert "combination" not in {forecasting.forecast(noisy, use_combination=False)["method"]}
    # whatever is chosen with the shipped rule is never worse than the baseline on the backtest
    for series in (noisy, [5.0] * 10, list(range(1, 13)), [1, 9, 1, 9, 1, 9, 1, 9]):
        out = forecasting.forecast(series)
        assert out["backtest_smape"] <= out["baseline_smape"]
        if out["method"] != "last_value":
            assert out["backtest_smape"] <= out["baseline_smape"] * (1 - forecasting.SELECTION_MARGIN) + 1e-6


# --------------------------------------------------------------------------- semantic + hybrid matching

def test_concept_embedder_is_bilingual_and_deterministic():
    emb = semantic.ConceptEmbedder()
    assert "chair" in emb.concepts_of("كراسي مكتب")
    cross = emb.similarity("كرسي مكتب", "office chair")
    unrelated = emb.similarity("كرسي مكتب", "steel gate installation")
    assert cross > unrelated
    assert emb.similarity("", "x") == 0.0
    assert emb.similarity("office chair", "office chair") == pytest.approx(1.0)
    assert semantic.arabic_stem("والكراسي") != "والكراسي" and semantic.arabic_stem("abc") == "abc"
    status = semantic.embedder_status()
    assert status["embedder"].startswith("bilingual-concepts")
    assert semantic.similarity("chair", "chair") == pytest.approx(1.0)


def test_hybrid_rank_decide_auto_and_review():
    ranked = hm.rank(INV, [PO_OTHER, PO_GOOD])
    best = ranked[0]
    assert best.po_id == "p1" and "PO_REFERENCE" in best.anchors and best.conflicts == []
    assert best.matching_model_version == hm.MODEL_VERSION
    decision = hm.decide(ranked)
    assert decision["decision"] == "AUTO_ASSOCIATE", decision
    cancelled = dict(PO_GOOD, status="CANCELLED")
    d2 = hm.decide(hm.rank(INV, [cancelled]))
    assert d2["decision"] != "AUTO_ASSOCIATE"
    assert hm.decide([]) == {"decision": "UNMATCHED", "po_id": None, "why": ["NO_CANDIDATES"]}
    low = hm.decide(hm.rank({"id": "x", "supplier_name": "Nobody"}, [PO_OTHER]))
    assert low["decision"] == "UNMATCHED"


def test_hard_conflicts():
    po = dict(PO_GOOD, currency="USD", supplier_tax_id="111", date="2026-12-01", remaining_amount="100")
    inv = dict(INV, supplier_tax_id="222")
    assert set(hm.hard_conflicts(inv, po)) == {"CURRENCY_MISMATCH", "SUPPLIER_TAX_ID_MISMATCH", "INVOICE_BEFORE_PO",
                                               "EXCEEDS_PO_REMAINING"}
    assert hm.hard_conflicts(INV, PO_GOOD) == []


def test_split_line_proposal():
    links = hm.propose_line_links([{"description": "Laptop", "quantity": "5", "unit_price": "1500"}],
                                  [{"description": "Laptop", "quantity": "3", "unit_price": "1500"},
                                   {"description": "Laptop computer", "quantity": "4", "unit_price": "1500"}],
                                  semantic.ConceptEmbedder().similarity)
    assert links[0]["split"] and links[0]["unallocated_quantity"] == "0"
    assert sum(int(a["quantity"]) for a in links[0]["allocations"]) == 5


def test_calibrate_identity_and_platt():
    assert hm.calibrate(0.42, {"method": "identity"}) == 0.42
    assert hm.calibrate(1.0, {"method": "platt", "a": 10, "b": -5}) == pytest.approx(1 / (1 + math.exp(-5)), abs=1e-4)
    assert hm.calibrate(100, {"method": "platt", "a": 10, "b": 0}) == 1.0


def test_feedback_log_roundtrip(tmp_path):
    log = hm.FeedbackLog(tmp_path / "fb" / "log.jsonl")
    assert log.read() == []
    cand = hm.rank(INV, [PO_GOOD])[0]
    log.record("i1", "p1", "CONFIRMED", "reviewer-1", cand)
    log.record("i1", "p2", "REASSIGNED", "reviewer-1", note="wrong PO")
    rows = log.read()
    assert [r["decision"] for r in rows] == ["CONFIRMED", "REASSIGNED"]
    assert rows[0]["calibrated_confidence"] == cand.calibrated_confidence
    with pytest.raises(ValueError):
        log.record("i1", "p1", "APPROVE_AND_PAY", "x")
    assert json.loads((tmp_path / "fb" / "log.jsonl").read_text(encoding="utf-8").splitlines()[0])["po_id"] == "p1"


# --------------------------------------------------------------------------- PO events / credit notes

EXISTING = [{"id": 7, "number": "PO-2026-010", "supplier_name": "ABC Supplies", "total_amount": "100.00",
             "items": [{"line_no": 1, "description": "Chair", "quantity": "2"}]}]


def test_po_events():
    same = dict(EXISTING[0])
    same.pop("id")
    assert po_events.classify_po_event(same, EXISTING)["event"] == "FORWARDED_DUPLICATE"
    changed = dict(same, total_amount="150.00", items=[{"line_no": 1, "description": "Chair", "quantity": "3"},
                                                       {"line_no": 2, "description": "Desk"}])
    ev = po_events.classify_po_event(changed, EXISTING)
    assert ev["event"] == "REVISED"
    assert {c["field"] for c in ev["changes"]} == {"total_amount", "items.1.quantity", "items.2"}
    assert po_events.classify_po_event(dict(same, title="Purchase Order Rev 2"), EXISTING)["event"] == "REVISED"
    assert po_events.classify_po_event(same, EXISTING, text="This order is cancelled")["event"] == "CANCELLED"
    assert po_events.classify_po_event(same, EXISTING, mail_class="PO_CANCELLATION")["po_id"] == 7
    new = po_events.classify_po_event({"number": "PO-2026-999", "supplier_name": "ABC"}, EXISTING)
    assert new["event"] == "NEW" and not new["requires_review"]
    removed = po_events.diff({"items": [{"description": "a"}]}, {"items": []})
    assert removed == [{"field": "items.1", "old": "REMOVED", "new": None}]


def test_credit_notes():
    neg = po_events.is_credit_note({"total_amount": "-50"})
    assert not neg["is_credit_note"] and neg["flags"] == ["NEGATIVE_AMOUNT_NOT_CREDIT_NOTE"]
    assert po_events.is_credit_note({"total_amount": "x"}, text="CREDIT NOTE CN-1")["is_credit_note"]
    assert po_events.is_credit_note({}, mail_class="CREDIT_NOTE")["is_credit_note"]
    assert po_events.is_credit_note({"document_type": "credit_note"})["is_credit_note"]
    refs = po_events.credit_note_references("Credit against invoice no: INV-2026-105 and فاتورة رقم INV-7",
                                            [{"id": 1, "number": "inv 2026 105"}, {"id": 2, "number": "INV-7"},
                                             {"id": 3, "number": "INV-8"}])
    assert [r["invoice_id"] for r in refs] == [1, 2]


# --------------------------------------------------------------------------- lifecycle

def test_lifecycle_signals_require_verification():
    sig = lifecycle.signals_from_text("Goods received today. Payment sent: 1,250.00 EGP", source_id="m1")
    assert {s["signal"] for s in sig} == {"DELIVERY_REPORTED", "PAYMENT_REPORTED"}
    assert all(s["requires_human_verification"] for s in sig)
    assert [s for s in sig if s["signal"] == "PAYMENT_REPORTED"][0]["amounts_mentioned"] == ["1250.00"]
    assert lifecycle.signals_from_text("partial delivery of 3 chairs")[0]["signal"] == "DELIVERY_PARTIAL"
    assert lifecycle.signals_from_text("x", mail_class="DELIVERY_NOTE")[0]["signal"] == "DELIVERY_REPORTED"
    assert lifecycle.signals_from_text("hello") == []


def test_lifecycle_status_helpers():
    po = {"id": "p", "total_amount": "1000"}
    invoices = [{"id": "a", "po_id": "p", "total_amount": "600", "date": "2026-09-01"},
                {"id": "c", "po_id": "p", "total_amount": "100", "is_credit_note": True},
                {"id": "b", "number": "INV-9", "total_amount": "50", "date": "2026-11-20", "paid": False}]
    rem = lifecycle.remaining_to_invoice(po, invoices)
    assert rem["remaining"] == "500" and not rem["over_invoiced"]
    status = lifecycle.order_status(po, invoices, [{"signal": "DELIVERY_REPORTED", "po_id": "p"}])
    assert status["status"] == "PARTIALLY_INVOICED" and len(status["delivery_signals"]) == 1
    assert lifecycle.order_status({"id": "q", "total_amount": "10"}, [])["status"] == "OPEN"
    assert lifecycle.order_status(dict(po, status="cancelled"), invoices)["status"] == "CANCELLED"
    from datetime import date
    overdue = lifecycle.overdue_invoices(invoices, today=date(2026, 11, 30))
    assert [o["invoice_id"] for o in overdue] == ["a"]
    assert lifecycle.unlinked_invoices(invoices) == [{"invoice_id": "b", "number": "INV-9", "po_reference": None}]
    assert lifecycle.missing_documents(po, [{"po_id": "p", "type": "INVOICE"}]) == ["DELIVERY_NOTE"]
    assert lifecycle.missing_documents(dict(po, requires_delivery_note=False), []) == ["INVOICE"]
    events = [{"po_id": "p", "event": "REVISED", "time": "2"}, {"po_id": "p", "event": "NEW", "time": "1"},
              {"po_id": "x", "event": "NEW", "time": "0"}]
    assert [e["event"] for e in lifecycle.amendment_history(events, "p")] == ["NEW", "REVISED"]
    out = lifecycle.payment_outstanding(invoices)
    assert out == {"open_invoices": 2, "outstanding": "550", "unapplied_credits": "100"}
