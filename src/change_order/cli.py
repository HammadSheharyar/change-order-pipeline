from __future__ import annotations

import argparse
import json
import sys

from change_order.confidence import score_fields
from change_order.extractor import run_extraction
from change_order.ingest import ingest_document
from change_order.validator import validate_and_flag


def process_file(file_path: str, verbose: bool = False) -> dict:
    ingested = ingest_document(file_path)
    primary_vals, rule_vals, evidence, mode = run_extraction(ingested.text)
    scored = score_fields(
        primary_values=primary_vals,
        rule_values=rule_vals,
        evidence=evidence,
        raw_text=ingested.text,
        ocr_confidence=ingested.ocr_confidence,
        mode=mode,
    )
    output, reasons = validate_and_flag(
        scored_fields=scored,
        raw_text=ingested.text,
        ocr_confidence=ingested.ocr_confidence,
    )

    if verbose:
        print(
            f"[info] source={ingested.source_type} mode={mode} "
            f"ocr_conf={ingested.ocr_confidence:.2f} review_reasons={reasons}",
            file=sys.stderr,
        )

    return output


def main() -> None:
    parser = argparse.ArgumentParser(description="Extract validated JSON from a change order.")
    parser.add_argument("file", help="Path to PDF, image, text file, or '-' for stdin.")
    parser.add_argument("--verbose", action="store_true", help="Log diagnostics to stderr.")
    args = parser.parse_args()

    result = process_file(args.file, verbose=args.verbose)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()