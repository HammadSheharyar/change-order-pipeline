from pathlib import Path
import pymupdf as fitz

OUT = Path("samples/co_04_scanned_sample.pdf")
OUT.parent.mkdir(parents=True, exist_ok=True)

doc = fitz.open()
page = doc.new_page()
text = """CHANGE ORDER FORM
Project Name: Westside Transit Hub Expansion
Contract Number: CT-2025-884
Change Order Number: CO-019
Date: March 14, 2026
Requested By: Apex Civil Engineering
Description: Furnish and install 140 LF of 8-inch storm drain piping at North Plaza due to utility conflict.
Change Order Amount: +$18,450.00
Schedule Impact: 7 calendar days
Status: APPROVED
"""
page.insert_text((50, 60), text, fontsize=11)

# Convert vector page to raster image PDF to simulate a scanned PDF
pix = page.get_pixmap(dpi=180)
scanned_doc = fitz.open()
img_page = scanned_doc.new_page(width=page.rect.width, height=page.rect.height)
img_page.insert_image(img_page.rect, stream=pix.tobytes("png"))
scanned_doc.save(OUT)