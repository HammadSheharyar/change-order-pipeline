from __future__ import annotations

import sys
import tempfile
from pathlib import Path

import pymupdf as fitz

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from change_order import FIELDS
from change_order.cli import process_file


def _make_digital_pdf(path: Path) -> None:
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
    doc.save(path)


def _field_matches(field: str, pred, truth) -> bool:
    if truth is None:
        return pred is None
    if pred is None:
        return False
    if field == "amount":
        return abs(float(pred) - float(truth)) < 0.01
    if field == "description":
        # Check key words overlap for descriptions
        t_words = {w for w in str(truth).lower().split() if len(w) > 3}
        p_words = {w for w in str(pred).lower().split() if len(w) > 3}
        return len(t_words & p_words) >= max(1, len(t_words) // 2)
    return str(pred).strip().lower() == str(truth).strip().lower()


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        digital_pdf = tmp_dir / "digital.pdf"
        _make_digital_pdf(digital_pdf)

        noisy_txt = tmp_dir / "noisy_ocr.txt"
        noisy_txt.write_text(
            "~~~ GARBLED FAX ||| §§§ ~~~\n"
            "Project Name: Valley Clinic\n"
            "Change Order No: CO-088\n"
            "Amount: DEDUCT $1,200.00\n"
            "Status: Rejected\n",
            encoding="utf-8",
        )

        cases = [
            (
                "samples/co_01_clean_addition.txt",
                {
                    "project_name": "Riverside Elementary Modernization",
                    "contract_number": "CON-2025-041",
                    "change_order_number": "CO-012",
                    "date": "2026-04-02",
                    "requested_by": "Summit Mechanical LLC",
                    "description": "rooftop HVAC isolation dampers BMS controls",
                    "amount": 14250.0,
                    "schedule_impact_days": 5,
                    "approval_status": "approved",
                },
            ),
            (
                "samples/co_02_messy_deduct_ocr.txt",
                {
                    "project_name": "Oakridge Water Treatment Plant",
                    "contract_number": "WTR-9081",
                    "change_order_number": "CO-007-REV2",
                    "date": "2026-02-18",
                    "requested_by": "Owner (City Utilities Dept.)",
                    "description": "deleting standby generator enclosure acoustic louvers",
                    "amount": -6800.50,
                    "schedule_impact_days": 0,
                    "approval_status": "pending",
                },
            ),
            (
                "samples/co_03_missing_fields.txt",
                {
                    "project_name": None,
                    "contract_number": None,
                    "change_order_number": None,
                    "date": None,
                    "requested_by": "Marcus Vance",
                    "description": "recessed fixtures East Wing corridor wet-rated LED",
                    "amount": 3120.0,
                    "schedule_impact_days": None,
                    "approval_status": "draft",
                },
            ),
            (
                "samples/co_04_scanned_sample.pdf",
                {
                    "project_name": "Westside Transit Hub Expansion",
                    "contract_number": "CT-2025-884",
                    "change_order_number": "CO-019",
                    "date": "2026-03-14",
                    "requested_by": "Apex Civil Engineering",
                    "description": "storm drain piping North Plaza utility conflict",
                    "amount": 18450.0,
                    "schedule_impact_days": 7,
                    "approval_status": "approved",
                },
            ),
            (
                str(digital_pdf),
                {
                    "project_name": "Harbor Bridge Repair",
                    "contract_number": "HB-2026-11",
                    "change_order_number": "CO-003",
                    "date": "2026-01-20",
                    "requested_by": "Pacific Steel Inc.",
                    "description": "structural gusset plates Pier",
                    "amount": 9400.0,
                    "schedule_impact_days": 3,
                    "approval_status": "approved",
                },
            ),
            (
                str(noisy_txt),
                {
                    "project_name": "Valley Clinic",
                    "contract_number": None,
                    "change_order_number": "CO-088",
                    "date": None,
                    "requested_by": None,
                    "description": None,
                    "amount": -1200.0,
                    "schedule_impact_days": None,
                    "approval_status": "rejected",
                },
            ),
        ]

        buckets = {"high (>=0.85)": [], "mid (0.70-0.85)": [], "low (<0.70)": []}
        docs_with_errors = 0
        errors_flagged = 0

        for path, truth in cases:
            out = process_file(path)
            doc_err = False
            for f in FIELDS:
                pred = out[f]["value"]
                conf = out[f]["confidence"]
                ok = _field_matches(f, pred, truth[f])
                if not ok:
                    doc_err = True
                if conf >= 0.85:
                    buckets["high (>=0.85)"].append(ok)
                elif conf >= 0.70:
                    buckets["mid (0.70-0.85)"].append(ok)
                else:
                    buckets["low (<0.70)"].append(ok)

            if doc_err:
                docs_with_errors += 1
                if out["needs_review"]:
                    errors_flagged += 1

        print("\n=== Confidence Calibration Report ===")
        for name, items in buckets.items():
            if items:
                acc = sum(items) / len(items) * 100
                print(f"{name:16s}: {sum(items):2d}/{len(items):2d} correct ({acc:.1f}%)")
            else:
                print(f"{name:16s}:  0/ 0")
        print(f"Docs with errors caught by needs_review: {errors_flagged}/{docs_with_errors}")


if __name__ == "__main__":
    main()