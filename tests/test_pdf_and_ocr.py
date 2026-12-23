from __future__ import annotations
import importlib.util
import pymupdf as fitz
import pytest

from change_order.cli import process_file
from change_order.ingest import ingest_document
from change_order.validator import validate_and_flag


def test_digital_pdf_uses_native_text_without_ocr(tmp_path):
    pdf_path = tmp_path / "clean_digital.pdf"
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text(
        (50, 60),
        (
            "CHANGE ORDER\n"
            "Project Name: Harbor Bridge Repair\n"
            "Contract Number: HB-2026-11\n"
            "Change Order Number: CO-003\n"
            "Date: 2026-01-20\n"
            "Requested By: Pacific Steel Inc.\n"
            "Description: Add structural gusset plates at Pier 4.\n"
            "Change Order Amount: $9,400.00\n"
            "Schedule Impact: 3 calendar days\n"
            "Status: Approved\n"
        ),
        fontsize=11,
    )
    doc.save(pdf_path)

    ingested = ingest_document(str(pdf_path))
    assert ingested.source_type == "pdf_digital"
    assert ingested.ocr_confidence == 1.0

    result = process_file(str(pdf_path))
    assert result["project_name"]["value"] == "Harbor Bridge Repair"
    assert result["amount"]["value"] == 9400.0
    assert result["schedule_impact_days"]["value"] == 3
    assert result["needs_review"] is False


def test_scanned_pdf_runs_ocr_and_flags_review():
    if not (
        importlib.util.find_spec("easyocr") or importlib.util.find_spec("paddleocr")
    ):
        pytest.skip("Optional OCR backend (easyocr/paddleocr) not installed")
    ingested = ingest_document("samples/co_04_scanned_sample.pdf")
    assert ingested.source_type == "pdf_scanned"
    assert 0.0 < ingested.ocr_confidence < 0.85

    result = process_file("samples/co_04_scanned_sample.pdf")
    assert result["change_order_number"]["value"] == "CO-019"
    assert result["date"]["value"] == "2026-03-14"
    assert result["schedule_impact_days"]["value"] == 7
    # Low OCR quality (0.81 < 0.85) must trigger review so OCR numeric misreads are caught
    assert result["needs_review"] is True


def test_id_swap_and_schedule_conflict_trigger_review():
    scored = {
        "project_name": {"value": "Metro Line", "confidence": 0.95},
        "contract_number": {"value": "CO-55", "confidence": 0.95},
        "change_order_number": {"value": "CO-55", "confidence": 0.95},  # Same as contract!
        "date": {"value": "1975-01-01", "confidence": 0.95},  # Out of range!
        "requested_by": {"value": "Owner", "confidence": 0.95},
        "description": {"value": "Paint lobby; no schedule impact.", "confidence": 0.95},
        "amount": {"value": 1200.0, "confidence": 0.95},
        "schedule_impact_days": {"value": 12, "confidence": 0.95},  # Contradicts description!
        "approval_status": {"value": "approved", "confidence": 0.95},
    }
    out, reasons = validate_and_flag(scored, raw_text="Paint lobby", ocr_confidence=1.0)
    assert out["needs_review"] is True
    assert any("identical" in r for r in reasons)
    assert any("range" in r for r in reasons)
    assert any("schedule impact" in r for r in reasons)