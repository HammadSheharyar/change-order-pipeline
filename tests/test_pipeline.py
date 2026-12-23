import json
from pathlib import Path

import jsonschema

from change_order.cli import process_file
from change_order.confidence import score_fields
from change_order.validator import SCHEMA_PATH, validate_and_flag


def test_clean_addition_extracts_and_validates():
    result = process_file("samples/co_01_clean_addition.txt")
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    jsonschema.validate(instance=result, schema=schema)

    assert result["project_name"]["value"] == "Riverside Elementary Modernization"
    assert result["contract_number"]["value"] == "CON-2025-041"
    assert result["change_order_number"]["value"] == "CO-012"
    assert result["date"]["value"] == "2026-04-02"
    assert result["amount"]["value"] == 14250.0
    assert result["schedule_impact_days"]["value"] == 5
    assert result["approval_status"]["value"] == "approved"
    assert result["needs_review"] is False


def test_messy_deduct_handles_negative_amount_and_zero_days():
    result = process_file("samples/co_02_messy_deduct_ocr.txt")
    assert result["amount"]["value"] == -6800.50
    assert result["schedule_impact_days"]["value"] == 0
    assert result["approval_status"]["value"] == "pending"


def test_missing_fields_are_null_never_guessed():
    result = process_file("samples/co_03_missing_fields.txt")
    assert result["contract_number"]["value"] is None
    assert result["change_order_number"]["value"] is None
    assert result["date"]["value"] is None
    assert result["schedule_impact_days"]["value"] is None
    assert result["amount"]["value"] == 3120.0
    assert result["approval_status"]["value"] == "draft"


def test_hallucinated_value_is_rejected_and_flagged():
    raw_text = "Project Name: North Bridge\nChange Order Amount: $5,000.00\n"
    primary = {
        "project_name": "North Bridge",
        "contract_number": "FAKE-999999",  # Not in text!
        "change_order_number": None,
        "date": None,
        "requested_by": None,
        "description": None,
        "amount": 5000.0,
        "schedule_impact_days": None,
        "approval_status": None,
    }
    rule = {k: None for k in primary}
    rule["project_name"] = "North Bridge"
    rule["amount"] = 5000.0

    scored = score_fields(primary, rule, {}, raw_text, ocr_confidence=1.0, mode="hybrid")
    out, reasons = validate_and_flag(scored, raw_text, ocr_confidence=1.0)

    assert out["contract_number"]["value"] is None
    assert out["contract_number"]["confidence"] < 0.70
    assert out["needs_review"] is True
    assert any("contract_number" in r for r in reasons)


def test_sign_mismatch_triggers_needs_review():
    raw_text = "DEDUCT from contract price. Credit Amount: $2,500.00\n"
    scored = {
        "project_name": {"value": None, "confidence": 0.9},
        "contract_number": {"value": None, "confidence": 0.9},
        "change_order_number": {"value": "CO-1", "confidence": 0.9},
        "date": {"value": None, "confidence": 0.9},
        "requested_by": {"value": None, "confidence": 0.9},
        "description": {"value": "Credit work", "confidence": 0.9},
        "amount": {"value": 2500.0, "confidence": 0.9},  # Wrong sign!
        "schedule_impact_days": {"value": None, "confidence": 0.9},
        "approval_status": {"value": None, "confidence": 0.9},
    }
    out, reasons = validate_and_flag(scored, raw_text, ocr_confidence=1.0)
    assert out["needs_review"] is True
    assert out["amount"]["confidence"] < 0.70
    assert any("Sign mismatch" in r for r in reasons)