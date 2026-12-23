from __future__ import annotations

import json
from pathlib import Path

from change_order.cli import process_file

SAMPLES_DIR = Path("samples")
OUT_DIR = SAMPLES_DIR / "outputs"
OUT_DIR.mkdir(parents=True, exist_ok=True)

for path in sorted(SAMPLES_DIR.glob("co_*")):
    if path.is_file():
        result = process_file(str(path), verbose=True)
        out_file = OUT_DIR / f"{path.stem}.json"
        out_file.write_text(json.dumps(result, indent=2), encoding="utf-8")
        print(f"Wrote {out_file}")