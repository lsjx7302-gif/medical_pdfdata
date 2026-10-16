"""Manually reviewed records that supplement what extraction found.

The records live in ``config/*.json`` and were confirmed by hand, so the fact
layer and the report layer must read the same file. If only one of them did, the
CSV/DB report rows and the fact table would disagree about which values exist.
"""

import json
from pathlib import Path


_CONFIG_DIR = Path(__file__).resolve().parents[2] / "config"


_BP_ADDITIONS_PATH = _CONFIG_DIR / "blood_pressure_additions.json"


def load_bp_additions(file_name):
    """Return the manually confirmed BP records belonging to a PDF file name."""
    if not _BP_ADDITIONS_PATH.exists():
        return []
    try:
        additions = json.loads(_BP_ADDITIONS_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return additions.get(file_name, additions.get(f"{Path(file_name).stem}.pdf", []))
