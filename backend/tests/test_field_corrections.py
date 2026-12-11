from app.repositories.field_corrections_repository import correction_rows


def raw_run():
    return {"extraction_history": [{"data": {"number": "INV-1", "total_amount": "100.00"},
                                    "confidences": {"total_amount": 0.8}}]}


def test_correction_preserves_ai_value_and_score():
    rows = correction_rows(raw_run(), {"number": "INV-1", "total_amount": "120"}, "INVOICE")
    assert rows == [{"field_name": "total_amount", "ai_value": "100.00",
                     "ai_confidence": 0.8, "human_value": "120"}]


def test_numeric_format_is_not_correction():
    assert correction_rows(raw_run(), {"number": "INV-1", "total_amount": "100"}, "INVOICE") == []


def test_repeat_save_does_not_duplicate():
    raw = raw_run()
    raw["last_human_data"] = {"number": "INV-1", "total_amount": "120"}
    assert correction_rows(raw, raw["last_human_data"], "INVOICE") == []


def test_second_correction_uses_original_ai_value():
    raw = raw_run()
    raw["last_human_data"] = {"number": "INV-1", "total_amount": "120"}
    rows = correction_rows(raw, {"number": "INV-1", "total_amount": "130"}, "INVOICE")
    assert rows[0]["ai_value"] == "100.00"
    assert rows[0]["human_value"] == "130"


def test_legacy_without_snapshot_does_not_invent_ai_values():
    assert correction_rows({}, {"number": "INV-1"}, "INVOICE") == []
