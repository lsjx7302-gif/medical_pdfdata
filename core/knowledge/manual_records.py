"""Manually reviewed records that supplement what extraction found.

The records live in ``config/*.json`` and were confirmed by hand, so the fact
layer and the report layer must read the same file. If only one of them did, the
CSV/DB report rows and the fact table would disagree about which values exist.
"""

import json
from pathlib import Path


_CONFIG_DIR = Path(__file__).resolve().parents[2] / "config"


_BP_ADDITIONS_PATH = _CONFIG_DIR / "blood_pressure_additions.json"


# 人工补录记录的复核状态；抽取层不会产出这个值。
MANUAL_REVIEW_STATUS = "人工确认"


def manual_bp_keys(records):
    """Return the (systolic, diastolic, measurement_type) triples confirmed by hand.

    When extraction starts recognising a value that used to need a manual
    addition, both records would land in the fact table and the report. The
    reviewed one wins: it carries the date a person checked, and the extracted
    twin is a second copy of the same measurement, not a separate one.
    """
    keys = set()
    for record in records:
        bp = record.get("blood_pressure", {}) or {}
        keys.add((
            str(bp.get("systolic", "")),
            str(bp.get("diastolic", "")),
            str(record.get("measurement_type", "")),
        ))
    return keys


def load_bp_additions(file_name):
    """Return the manually confirmed BP records belonging to a PDF file name."""
    if not _BP_ADDITIONS_PATH.exists():
        return []
    try:
        additions = json.loads(_BP_ADDITIONS_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return additions.get(file_name, additions.get(f"{Path(file_name).stem}.pdf", []))
