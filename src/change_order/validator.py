from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any

import jsonschema

SCHEMA_PATH = Path(__file__).resolve().parents[2] / "schema" / "change_order.schema.json"
CONFIDENCE_THRESHOLD = 0.70
OCR_THRESHOLD = 0.75


def validate_and_flag(
    scored_fields: dict[str, dict[str, Any]],
    raw_text: str,
    ocr_confidence: float,
) -> tuple[dict[str, Any], list[str]]:
    """
    Validate extracted output against JSON Schema + domain ranges + cross-field rules.
    Penalizes confidence on failed checks and computes `needs_review`.
    """
    reasons: list[str] = []
    low_text = raw_text.lower()

    def penalize(field: str, amount: float = 0.35) -> None:
        old = scored_fields[field]["confidence"]
        scored_fields[field]["confidence"] = round(max(0.0, old - amount), 3)

    # 1. Input OCR quality check
    if ocr_confidence < OCR_THRESHOLD:
        reasons.append(f"Low input/OCR quality ({ocr_confidence:.2f} < {OCR_THRESHOLD})")

    # 2. Date range check
    date_val = scored_fields["date"]["value"]
    if date_val is not None:
        try:
            dt = datetime.strptime(date_val, "%Y-%m-%d")
            max_year = datetime.now().year + 2
            if not (1995 <= dt.year <= max_year):
                reasons.append(f"Date year out of expected range: {date_val}")
                penalize("date")
        except ValueError:
            reasons.append(f"Invalid calendar date: {date_val}")
            scored_fields["date"]["value"] = None
            penalize("date", 0.50)

    # 3. Amount range & sign consistency check
    amt_val = scored_fields["amount"]["value"]
    if amt_val is not None:
        if abs(amt_val) > 100_000_000:
            reasons.append(f"Amount exceeds plausible bound ($100M): {amt_val}")
            penalize("amount")

        # Check sign vs explicit deduction/credit wording near dollar signs
        deduct_cue = bool(re.search(r"\b(deduct|deduction|credit|decrease|reduction)\b", low_text))
        add_cue = bool(re.search(r"\b(add|addition|increase|extra)\b", low_text))
        if deduct_cue and not add_cue and amt_val > 0:
            reasons.append("Sign mismatch: text indicates credit/deduction but amount is positive")
            penalize("amount")

    # 4. Schedule impact range & cross-field description check
    days_val = scored_fields["schedule_impact_days"]["value"]
    desc_val = (scored_fields["description"]["value"] or "").lower()
    if days_val is not None:
        if not (-3650 <= days_val <= 3650):
            reasons.append(f"schedule_impact_days out of bounds: {days_val}")
            penalize("schedule_impact_days")
        if re.search(r"\bno\s+(?:schedule|time)\s+(?:impact|extension)\b", desc_val) and days_val != 0:
            reasons.append("Conflict: description states no schedule impact, but days != 0")
            penalize("schedule_impact_days")

    # 5. Cross-field identifier collision check
    c_num = scored_fields["contract_number"]["value"]
    co_num = scored_fields["change_order_number"]["value"]
    if c_num and co_num and c_num.strip().lower() == co_num.strip().lower():
        reasons.append("contract_number and change_order_number are identical (possible field swap)")
        penalize("contract_number")
        penalize("change_order_number")

    # 6. Approval status consistency checks
    status_val = scored_fields["approval_status"]["value"]
    if status_val == "approved" and date_val is None:
        reasons.append("Approved change order is missing a date")
    if status_val == "approved" and re.search(r"\b(not\s+approved|void|draft)\b", low_text):
        reasons.append("Approval conflict: status is 'approved' but document contains void/draft/not approved")
        penalize("approval_status")

    # 7. Minimum document completeness check
    non_null_core = sum(
        1 for f in ("change_order_number", "amount", "description")
        if scored_fields[f]["value"] is not None
    )
    if non_null_core == 0:
        reasons.append("No core change-order fields extracted (change_order_number, amount, description)")

    # 8. Low-confidence check across all fields
    for field, obj in scored_fields.items():
        if obj["confidence"] < CONFIDENCE_THRESHOLD:
            reasons.append(f"Low confidence on '{field}' ({obj['confidence']:.2f})")

    output: dict[str, Any] = {**scored_fields, "needs_review": len(reasons) > 0}

    # 9. Formal JSON Schema validation
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    try:
        jsonschema.validate(instance=output, schema=schema)
    except jsonschema.ValidationError as exc:
        output["needs_review"] = True
        reasons.append(f"JSON Schema validation failed: {exc.message}")

    return output, reasons