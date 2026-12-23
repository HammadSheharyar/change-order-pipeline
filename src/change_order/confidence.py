from __future__ import annotations

import re
from typing import Any

from change_order import FIELDS


def _normalize_str(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower())


def _is_value_grounded(field: str, value: Any, raw_text: str, evidence: str | None) -> float:
    """
    Verify that the extracted value is anchored in the source document.
    Returns a grounding score in [0.15, 1.0].
    """
    if value is None:
        return 1.0

    low_text = raw_text.lower()

    if field == "amount":
        abs_val = abs(float(value))
        candidates = {
            f"{abs_val:,.2f}",
            f"{abs_val:.2f}",
            f"{int(abs_val):,}" if abs_val.is_integer() else "",
            f"{int(abs_val)}" if abs_val.is_integer() else "",
        }
        if any(c and c in raw_text for c in candidates):
            return 1.0
        return 0.20

    if field == "schedule_impact_days":
        days = int(value)
        if days == 0 and re.search(r"\b(no\s+(?:schedule|time)|zero|0)\b", low_text):
            return 0.95
        if str(abs(days)) in raw_text:
            return 1.0
        return 0.25

    if field == "date":
        # Check YYYY-MM-DD or individual numeric parts (year + day)
        parts = str(value).split("-")
        if len(parts) == 3 and parts[0] in raw_text and str(int(parts[2])) in raw_text:
            return 1.0
        if evidence and _normalize_str(evidence) in _normalize_str(raw_text):
            return 0.95
        return 0.25

    if field == "approval_status":
        synonyms = {
            "approved": ["approved", "executed", "accepted", "signed"],
            "pending": ["pending", "awaiting", "review", "submitted", "unapproved"],
            "rejected": ["rejected", "declined", "denied", "void", "not approved"],
            "draft": ["draft", "preliminary"],
        }
        words = synonyms.get(str(value), [])
        if any(w in low_text for w in words):
            return 0.95
        return 0.25

    # String fields
    val_str = str(value).strip()
    if not val_str:
        return 0.20
    if _normalize_str(val_str) in _normalize_str(raw_text):
        return 1.0

    # Token overlap check for paraphrased descriptions or OCR minor typos
    tokens = [t for t in re.findall(r"[a-z0-9]{3,}", val_str.lower())]
    if not tokens:
        return 0.40
    hits = sum(1 for t in tokens if t in low_text)
    ratio = hits / len(tokens)
    if ratio >= 0.75:
        return 0.90
    if ratio >= 0.45:
        return 0.70
    return 0.25


def _values_match(field: str, a: Any, b: Any) -> bool:
    if a is None or b is None:
        return False
    if field == "amount":
        return abs(float(a) - float(b)) < 0.01
    if field == "schedule_impact_days":
        return int(a) == int(b)
    if isinstance(a, str) and isinstance(b, str):
        return _normalize_str(a) == _normalize_str(b)
    return a == b


def score_fields(
    primary_values: dict[str, Any],
    rule_values: dict[str, Any],
    evidence: dict[str, str | None],
    raw_text: str,
    ocr_confidence: float,
    mode: str,
) -> dict[str, dict[str, Any]]:
    """Compute calibrated confidence in [0.0, 1.0] for each field."""
    scored: dict[str, dict[str, Any]] = {}

    for field in FIELDS:
        val = primary_values.get(field)
        rule_val = rule_values.get(field)

        if val is None:
            # If LLM returned null, but deterministic regex found a value -> conflict!
            if mode == "hybrid" and rule_val is not None:
                conf = 0.35 * ocr_confidence
            else:
                # High confidence in legitimate absence on clean text; scales down on blurry OCR
                conf = 0.90 * ocr_confidence
            scored[field] = {"value": None, "confidence": round(max(0.0, min(1.0, conf)), 3)}
            continue

        grounding = _is_value_grounded(field, val, raw_text, evidence.get(field))

        if mode == "deterministic":
            base = 0.84 if field in {"contract_number", "change_order_number", "date", "amount", "schedule_impact_days"} else 0.78
            conf = base * grounding * ocr_confidence
        else:
            if rule_val is not None:
                if _values_match(field, val, rule_val):
                    base = 0.97  # Strong cross-method agreement
                else:
                    base = 0.55  # Disagreement between LLM and regex
            else:
                base = 0.88  # LLM-only extraction (common for unstructured text)
            conf = base * grounding * ocr_confidence

        # Hard anti-hallucination guard: if ungrounded in source text, drop to null
        if grounding <= 0.25 and mode == "hybrid":
            scored[field] = {"value": None, "confidence": round(0.30 * ocr_confidence, 3)}
        else:
            scored[field] = {
                "value": val,
                "confidence": round(max(0.0, min(0.99, conf)), 3),
            }

    return scored