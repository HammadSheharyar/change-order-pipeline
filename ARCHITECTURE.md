

```markdown
# System Architecture & Confidence Design

## 1. End-to-End Pipeline Flow

```text
  Input (.txt / stdin / .pdf / image)
         │
         ▼
  ┌──────────────────────────┐
  │ 1. Ingestion (ingest.py) │──► Plain text / Digital PDF (PyMuPDF) -> ocr_conf = 1.0
  └──────────────────────────┘    Scanned PDF / Image (EasyOCR/PaddleOCR) -> mean OCR conf
         │
         ▼
  ┌────────────────────────────┐
  │ 2. Extraction              │──► Deterministic Regex Parser (always runs)
  │    (extractor.py)          │──► OpenAI-compatible LLM (runs if key/URL set)
  └────────────────────────────┘
         │
         ▼
  ┌────────────────────────────┐
  │ 3. Confidence & Grounding  │──► Source grounding check (blocks hallucinations)
  │    (confidence.py)         │──► Cross-method agreement (LLM vs. Regex)
  └────────────────────────────┘    Scaled by input/OCR quality
         │
         ▼
  ┌────────────────────────────┐
  │ 4. Validation (validator.py)──► JSON Schema check (change_order.schema.json)
  └────────────────────────────┘──► Domain bounds & cross-field rules -> needs_review
         │
         ▼
  JSON printed to stdout (cli.py)