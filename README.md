# Change Order Extraction Pipeline

An intelligent document-processing pipeline that extracts structured information from construction change orders (COs) in PDF, scanned PDF, image, and TXT formats.

The system combines **OCR, deterministic regex extraction, and LLM-based information extraction** to produce validated JSON with field-level confidence scores. It supports cloud LLM providers, local open-source models, and fully offline deterministic extraction.

## Features

- **Multi-format ingestion:** Supports PDF, scanned PDF, images, and TXT files.
- **OCR:** Uses PaddleOCR or EasyOCR for scanned documents.
- **Hybrid extraction:** Combines LLM extraction with independent regex-based extraction.
- **Provider flexibility:** Supports OpenAI-compatible APIs, including OpenAI, Groq, OpenRouter, Together, and Ollama.
- **Offline mode:** Falls back to deterministic regex/heuristic extraction without an API key.
- **Confidence scoring:** Computes confidence using OCR quality, source grounding, and cross-method agreement.
- **Validation:** Applies schema and domain-specific checks to detect inconsistent or unreliable results.
- **Human review:** Flags uncertain documents using `needs_review`.

## Architecture

```text
PDF / Image / TXT
       |
       v
   Document Ingestion
       |
       +---- Digital PDF / TXT
       |         |
       |      PyMuPDF
       |
       +---- Scanned PDF / Image
                 |
              PaddleOCR /
              EasyOCR
       |
       v
   Extracted Raw Text
       |
       +----------------------+
       |                      |
       v                      v
 Deterministic             LLM Extractor
 Regex / Keywords          OpenAI SDK
       |                      |
       +----------+-----------+
                  |
                  v
          Confidence Scoring
                  |
                  v
             Validation
                  |
                  v
           Structured JSON
                  |
                  v
            needs_review
```

## Installation

**Requirements:** Python 3.10–3.12 (tested with Python 3.11).

```bash
## 1. Environment & Installation


### Option A: Using Conda
```bash
conda create -n change-order python=3.11 -y
conda activate change-order
make install

make install
```
Option B: Using Python venv
```bash
python3 -m venv .venv
source .venv/bin/activate        # Windows CMD: .venv\Scripts\activate
make install

```
Alternatively:

```bash
pip install -r requirements.txt
```

## LLM Configuration

The pipeline uses the standard OpenAI Python SDK and environment variables. No provider or API credentials are hardcoded.

### Option A: OpenAI

```bash
export LLM_API_KEY="sk-your-openai-key"
export LLM_BASE_URL="https://api.openai.com/v1"
export LLM_MODEL="gpt-4o-mini"
```

### Option B: Groq / OpenRouter / Together

Example using Groq:

```bash
export LLM_API_KEY="your-provider-key"
export LLM_BASE_URL="https://api.groq.com/openai/v1"
export LLM_MODEL="openai/gpt-oss-120b"
```

### Option C: Local LLM with Ollama

```bash
ollama pull qwen2.5:7b

export LLM_API_KEY="ollama"
export LLM_BASE_URL="http://localhost:11434/v1"
export LLM_MODEL="qwen2.5:7b"
```

### Option D: Offline Mode

Simply leave `LLM_API_KEY` and `LLM_BASE_URL` unset.

The pipeline automatically switches to deterministic regex/heuristic extraction:

```text
mode = deterministic
```

**Windows CMD:** Use `set VAR=value` instead of `export VAR=value`.

## Usage

### Extract a PDF or TXT document

```bash
make extract FILE=samples/co_01_clean_addition.txt
```

### Extract from standard input

```bash
cat your_change_order.txt | make extract FILE=-
```

### Run with diagnostic output

```bash
PYTHONPATH=src python -m change_order.cli samples/co_01_clean_addition.txt --verbose
```

The pipeline prints the extracted JSON to stdout. Diagnostic information is written to stderr.

## Testing and Evaluation

Run automated unit, PDF, and OCR tests:

```bash
make test
```

Evaluate confidence calibration:

```bash
python scripts/evaluate_calibration.py
```

Regenerate sample outputs:

```bash
make samples
```

## Output Schema

Each document produces one JSON object conforming to:

`schema/change_order.schema.json`

### Extracted Fields

| Field | Description |
|---|---|
| `project_name` | Construction project name |
| `contract_number` | Contract identifier |
| `change_order_number` | Change order identifier |
| `date` | Document date (YYYY-MM-DD) |
| `requested_by` | Person requesting the change |
| `description` | Description of the requested work |
| `amount` | Monetary impact; positive for additions, negative for credits/deductions |
| `schedule_impact_days` | Schedule impact in days |
| `approval_status` | approved, pending, rejected, or draft |

Each field contains:

- `value`: Extracted value or `null`.
- `confidence`: Confidence score between 0.0 and 1.0.

The top-level `needs_review` flag indicates whether manual verification is recommended.

Missing information is represented as `null`, never guessed.

### Example Output

```json
{
  "project_name": {
    "value": "Office Building Renovation",
    "confidence": 0.97
  },
  "contract_number": {
    "value": "CON-2025-014",
    "confidence": 0.97
  },
  "change_order_number": {
    "value": "CO-003",
    "confidence": 0.97
  },
  "date": {
    "value": "2025-06-15",
    "confidence": 0.97
  },
  "requested_by": {
    "value": "John Smith",
    "confidence": 0.88
  },
  "description": {
    "value": "Additional electrical installation work",
    "confidence": 0.85
  },
  "amount": {
    "value": 18450.0,
    "confidence": 0.97
  },
  "schedule_impact_days": {
    "value": 5,
    "confidence": 0.88
  },
  "approval_status": {
    "value": "approved",
    "confidence": 0.97
  },
  "needs_review": false
}
```

*Illustrative output showing the expected structure.*

## Architecture and Module Responsibilities

| Module | Responsibility |
|---|---|
| `ingest.py` | Extracts digital PDF text using PyMuPDF and processes scanned documents/images using PaddleOCR or EasyOCR. |
| `extractor.py` | Runs deterministic regex/keyword extraction and LLM-based structured extraction. |
| `confidence.py` | Calculates field-level confidence using grounding, OCR quality, and extraction agreement. |
| `validator.py` | Enforces JSON schema and domain-specific validation rules. |

### 1. Document Ingestion

- Digital PDFs use PyMuPDF to extract native text when sufficient text is available (at least 40 alphanumeric characters).
- Scanned PDFs and images are rendered at 250 DPI and processed using PaddleOCR or EasyOCR.
- OCR confidence is calculated using mean line-level confidence.
- Garbled text is detected using character-ratio checks.

OCR backend selection:

```bash
OCR_BACKEND=auto
# auto | paddle | easyocr
```

### 2. Extraction

Two independent extraction methods are used:

- **Deterministic:** Regex patterns and keyword context windows identify identifiers, dates, monetary amounts, schedule impacts, and approval statuses.
- **LLM:** Uses the OpenAI SDK with configurable API credentials, temperature 0.0, strict JSON output, and anti-hallucination instructions.

The LLM is instructed to return `null` for information absent from the source document.

### 3. Confidence Scoring

LLM-generated self-reported confidence is not trusted. Instead, confidence is calculated using independently verifiable signals.

For non-null fields:

\[
Confidence = Base \times Grounding \times OCRConfidence
\]

| Signal | Description |
|---|---|
| Base | Agreement between LLM and regex extraction |
| Grounding | Whether the extracted value is supported by source text |
| OCR confidence | Reliability of the recognized document text |

**Base confidence:**

| Condition | Base |
|---|---:|
| LLM and regex agree | 0.97 |
| LLM only | 0.88 |
| LLM and regex disagree | 0.55 |
| Deterministic-only mode | 0.78–0.84 |

Grounding is 1.0 for directly supported values. Paraphrased descriptions use token-overlap scoring (0.70–0.90).

Ungrounded LLM values are rejected and converted to `null` in hybrid mode.

Null fields receive lower confidence when regex detects a value that the LLM missed, helping identify potentially missed information.

### 4. Validation

The validator enforces the JSON schema and domain-specific rules.

It checks:

1. OCR confidence below 0.85.
2. Invalid dates or dates outside the permitted year range.
3. Monetary amounts exceeding $100 million.
4. Positive amounts conflicting with deduction/credit language.
5. Invalid schedule impacts or contradictions.
6. Contract and change order identifier collisions.
7. Approval status conflicts, including VOID and NOT APPROVED indicators.
8. Missing core information.
9. Any field confidence below 0.70.

Failed validation checks reduce affected confidence scores by 0.35 and trigger `needs_review`.

## Evaluation Results

Evaluated using six labeled documents covering clean text, deductive credits, missing fields, digital PDFs, scanned OCR PDFs, and garbled fax text.

| Confidence Level | Correct Fields | Accuracy |
|---|---:|---:|
| High (≥ 0.85) | 35/35 | 100% |
| Medium (0.70–0.85) | 7/9 | 77.8% |
| Low (< 0.70) | 10/10 | 100% |

**Additional result:**
- Errors caught by `needs_review`: 1/1 (100%).

These are preliminary results from a small six-document evaluation set, not a guarantee of production accuracy.

## Known Limitations

1. **OCR symbol substitution:** EasyOCR misread `+$18,450.00` as `818450.0` in a scanned sample. The OCR threshold flagged the document for review.
2. **Complex itemized tables:** Offline regex extraction can struggle with multiple subtotals and non-standard net-total labels.
3. **Handwritten annotations:** Handwritten VOID marks, crossed-out prices, and margin overrides may not be reliably recognized.

Documents with poor OCR quality or conflicting extraction results should be manually reviewed.

## Project Structure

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
```

## Design Principles

- **Grounded extraction:** Extracted information must be supported by the original document.
- **No hallucinated values:** Missing information remains `null`.
- **Provider independence:** Supports multiple OpenAI-compatible LLM providers.
- **Graceful degradation:** Continues working without an LLM through deterministic extraction.
- **Transparent confidence:** Confidence is based on measurable signals rather than LLM self-assessment.
- **Human-in-the-loop:** Uncertain or inconsistent results are flagged for manual verification.

## License

Add your preferred license here (e.g., MIT).