from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from pathlib import Path

import pymupdf as fitz  # PyMuPDF


@dataclass
class IngestResult:
    text: str
    source_type: str  # "text" | "pdf_digital" | "pdf_scanned" | "image"
    ocr_confidence: float
    page_count: int


def _ocr_with_paddle(image_bytes: bytes) -> tuple[str, float]:
    import io
    import numpy as np
    from PIL import Image
    from paddleocr import PaddleOCR

    ocr = PaddleOCR(use_angle_cls=True, lang="en", show_log=False)
    img = np.array(Image.open(io.BytesIO(image_bytes)).convert("RGB"))
    result = ocr.ocr(img, cls=True)

    lines: list[str] = []
    confs: list[float] = []
    if result and result[0]:
        for line in result[0]:
            text, conf = line[1]
            lines.append(text)
            confs.append(float(conf))

    avg_conf = sum(confs) / len(confs) if confs else 0.0
    return "\n".join(lines), avg_conf


def _ocr_with_easyocr(image_bytes: bytes) -> tuple[str, float]:
    import io
    import numpy as np
    from PIL import Image
    import warnings
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", category=DeprecationWarning)
        warnings.filterwarnings("ignore", category=UserWarning)
        import easyocr

        reader = easyocr.Reader(["en"], gpu=False, verbose=False)
        img = np.array(Image.open(io.BytesIO(image_bytes)).convert("RGB"))
        results = reader.readtext(img)

    lines: list[str] = []
    confs: list[float] = []
    for _, text, conf in results:
        lines.append(text)
        confs.append(float(conf))

    avg_conf = sum(confs) / len(confs) if confs else 0.0
    return "\n".join(lines), avg_conf


def _run_ocr_on_image_bytes(image_bytes: bytes) -> tuple[str, float]:
    backend = os.getenv("OCR_BACKEND", "auto").lower()

    if backend in ("auto", "paddle"):
        try:
            return _ocr_with_paddle(image_bytes)
        except ImportError:
            if backend == "paddle":
                raise RuntimeError(
                    "OCR_BACKEND=paddle requested, but paddleocr is not installed."
                )

    if backend in ("auto", "easyocr"):
        try:
            return _ocr_with_easyocr(image_bytes)
        except ImportError:
            if backend == "easyocr":
                raise RuntimeError(
                    "OCR_BACKEND=easyocr requested, but easyocr is not installed."
                )

    raise RuntimeError(
        "Scanned PDF/image detected, but neither paddleocr nor easyocr is installed. "
        "Run `make install-ocr` to enable OCR."
    )


def _estimate_text_quality(text: str) -> float:
    """Detect pasted OCR dumps with garbled characters and scale base input quality."""
    stripped = text.strip()
    if not stripped:
        return 0.0
    weird = sum(1 for ch in stripped if ch in "~`|§¤□")
    ratio = weird / max(len(stripped), 1)
    if ratio > 0.02:
        return max(0.55, 1.0 - ratio * 5.0)
    return 1.0


def ingest_document(file_path: str) -> IngestResult:
    if file_path == "-":
        raw = sys.stdin.read()
        return IngestResult(
            text=raw,
            source_type="text",
            ocr_confidence=_estimate_text_quality(raw),
            page_count=1,
        )

    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"Input file not found: {file_path}")

    suffix = path.suffix.lower()
    if suffix in {".txt", ".md", ".csv", ".log"}:
        raw = path.read_text(encoding="utf-8", errors="replace")
        return IngestResult(
            text=raw,
            source_type="text",
            ocr_confidence=_estimate_text_quality(raw),
            page_count=1,
        )

    if suffix in {".png", ".jpg", ".jpeg", ".tiff", ".bmp"}:
        text, conf = _run_ocr_on_image_bytes(path.read_bytes())
        return IngestResult(
            text=text,
            source_type="image",
            ocr_confidence=conf,
            page_count=1,
        )

    if suffix == ".pdf":
        doc = fitz.open(path)
        page_texts = [page.get_text("text") for page in doc]
        joined = "\n".join(page_texts).strip()
        alnum_count = sum(1 for c in joined if c.isalnum())

        # Digital PDF threshold
        if alnum_count >= 40:
            return IngestResult(
                text=joined,
                source_type="pdf_digital",
                ocr_confidence=_estimate_text_quality(joined),
                page_count=len(doc),
            )

        # Scanned PDF: render each page at 250 DPI and OCR
        ocr_pages: list[str] = []
        confs: list[float] = []
        for page in doc:
            pix = page.get_pixmap(dpi=250)
            t, c = _run_ocr_on_image_bytes(pix.tobytes("png"))
            ocr_pages.append(t)
            confs.append(c)

        avg_conf = sum(confs) / len(confs) if confs else 0.0
        return IngestResult(
            text="\n".join(ocr_pages),
            source_type="pdf_scanned",
            ocr_confidence=avg_conf,
            page_count=len(doc),
        )

    raise ValueError(f"Unsupported file type: {suffix}")