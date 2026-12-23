from pathlib import Path
import pymupdf as fitz

OUT = Path("samples/co_05_scanned_deduct.pdf")
OUT.parent.mkdir(parents=True, exist_ok=True)

doc = fitz.open()
page = doc.new_page()
text = """CONSTRUCTION CHANGE ORDER (SCANNED COPY)
Project Name: Lakeside Medical Center Wing B
Contract Number: MED-2025-309
Change Order Number: CO-024
Date Issued: April 10, 2026

Scope of Work:
CREDIT / DEDUCTION - Omit terrazzo flooring in Corridor 2B and replace with sealed concrete per Value Engineering Proposal #4.

Net Cost Change: DEDUCT $7,500.00
Schedule Impact: No time extension (0 days)
Approval Status: Pending Owner Signature
"""
page.insert_text((50, 60), text, fontsize=12)

# Rasterize to image-only PDF to simulate a scanned document
pix = page.get_pixmap(dpi=200)
scanned_doc = fitz.open()
img_page = scanned_doc.new_page(width=page.rect.width, height=page.rect.height)
img_page.insert_image(img_page.rect, stream=pix.tobytes("png"))
scanned_doc.save(OUT)
print(f"Created {OUT}")