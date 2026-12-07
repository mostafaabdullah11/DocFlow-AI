"""Confidence calibration per field family (AI-02-D).

The pipeline's heuristic scores (``ai.confidence``) and ranker probabilities
are ``raw_confidence``. A monotone isotonic map per field family, fitted on
the development split (templates 5-6, never on test templates), turns them
into ``confidence``: the observed fraction of correct values at that score.

Families: money, date, identifier, text, currency, quantity. Curves are
stored in ``ai/models/calibration_v1.json``. Without the file, or for a
family without a curve, the raw score is returned unchanged (and reported
as uncalibrated).

A family curve maps a score, not the evidence against one value. So
``ai.extraction_v2.describe`` keeps contradiction caps after calibration: a
value with a failed amount relation, an unsure OCR read, an open conflict,
or read by OCR on a page whose language model is missing never gets a
calibrated confidence above its raw score.

The v1 ``field_confidence`` map is NOT changed by calibration (backward
compatibility); calibrated values appear in the v2 ``extraction.fields``.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from ai.mlcore import isotonic_apply, load_json

MODEL_PATH = Path(__file__).resolve().parent / "models" / "calibration_v1.json"
CALIBRATION_VERSION = "calibration_v1"

FAMILY = {
    "subtotal": "money", "tax_amount": "money", "discount_amount": "money", "total_amount": "money",
    "unit_price": "money", "line_total": "money",
    "date": "date",
    "number": "identifier", "po_reference": "identifier",
    "supplier_name": "text", "description": "text",
    "currency": "currency",
    "quantity": "quantity",
}


def family_of(field_key: str) -> str:
    """'header.total_amount' / 'items.3.unit_price' / 'po_reference' -> family."""

    return FAMILY.get(field_key.rsplit(".", 1)[-1], "text")


@lru_cache(maxsize=4)
def load_curves(path: str | None = None) -> dict:
    source = Path(path) if path else MODEL_PATH
    if not source.is_file():
        return {}
    return load_json(source).get("families", {})


def calibrate(field_key: str, raw: float, curves: dict | None = None) -> tuple[float, bool]:
    """(calibrated confidence, whether a curve was applied)."""

    curves = load_curves() if curves is None else curves
    curve = curves.get(family_of(field_key))
    if not curve:
        return round(float(raw), 4), False
    return round(min(1.0, max(0.0, isotonic_apply(curve, float(raw)))), 4), True
