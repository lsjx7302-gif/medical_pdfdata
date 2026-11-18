"""Manually reviewed blood-pressure corrections shared by both layers."""

import json
from pathlib import Path

from config.settings import MANUAL_CONFIG_DIR

CORRECTION_SOURCE = "config/manual/blood_pressure_corrections.json"
_CORRECTIONS_PATH = MANUAL_CONFIG_DIR / "blood_pressure_corrections.json"


def load_bp_corrections():
    """Load reviewed BP corrections without changing the raw OCR result."""
    if not _CORRECTIONS_PATH.exists():
        return {}
    try:
        return json.loads(_CORRECTIONS_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def bp_value_text(bp):
    if not isinstance(bp, dict):
        return ""
    systolic = bp.get("systolic", "")
    diastolic = bp.get("diastolic", "")
    if not systolic or not diastolic:
        return ""
    return f"{systolic}/{diastolic}mmHg"


def bp_correction_for(file_name, value, corrections=None):
    corrections = corrections if corrections is not None else load_bp_corrections()
    correction_set = corrections.get(file_name, {})
    if not correction_set:
        correction_set = corrections.get(f"{Path(file_name).stem}.pdf", {})
    return correction_set.get(value, {})
