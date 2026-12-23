# Change-Order Extraction Pipeline

# Change-Order Extraction Pipeline

A resilient document extraction pipeline that turns messy construction change orders (digital PDFs, scanned PDFs, images, or raw text) into **schema-validated JSON** with **grounded per-field confidence scores** and automated **`needs_review`** flagging.

---

## Project Structure

```text
change-order-pipeline/
├── Makefile
├── pytest.ini
├── requirements.txt
├── README.md
├── ARCHITECTURE.md
├── schema/
│   └── change_order.schema.json     # Published JSON Schema (Draft 2020-12)
├── src/change_order/
│   ├── __init__.py
│   ├── ingest.py                    # Native text / digital PDF / OCR fallback
│   ├── extractor.py                 # OpenAI-compatible LLM + regex hybrid extractor
│   ├── confidence.py                # Grounded multi-signal confidence scorer
│   ├── validator.py                 # JSON Schema + domain & cross-field rules
│   └── cli.py                       # CLI entrypoint (`make extract FILE=...`)
├── scripts/
│   ├── generate_sample_pdf.py       # Generates rasterized scanned PDF test sample
│   ├── run_samples.py               # Runs pipeline on all samples into samples/outputs/
│   └── evaluate_calibration.py      # Measures confidence calibration & review recall
├── samples/                         # Sample inputs & committed JSON outputs
└── tests/
    ├── test_pipeline.py
    └── test_pdf_and_ocr.py