"""Manually reviewed corrections, BP additions and duplicate-record aliases."""

import json
from pathlib import Path


_BP_CORRECTIONS_PATH = Path(__file__).resolve().parents[2] / "config" / "blood_pressure_corrections.json"


_BP_ADDITIONS_PATH = Path(__file__).resolve().parents[2] / "config" / "blood_pressure_additions.json"


_DUPLICATE_RECORDS_PATH = Path(__file__).resolve().parents[2] / "config" / "duplicate_medical_records.json"


def _resolve_duplicate_result(result):
    if result.get("_duplicate_resolved") or not _DUPLICATE_RECORDS_PATH.exists():
        return result
    try:
        aliases = json.loads(_DUPLICATE_RECORDS_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return result
    original_name = result.get("file_name", Path(result.get("pdf_path", "")).name)
    canonical_name = aliases.get(original_name) or aliases.get(f"{Path(original_name).stem}.pdf")
    if not canonical_name:
        return result
    canonical_json = Path(__file__).resolve().parents[2] / "output" / "json" / f"{Path(canonical_name).stem}.json"
    if not canonical_json.exists():
        return result
    try:
        canonical_data = json.loads(canonical_json.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return result
    resolved = dict(result)
    resolved["raw"] = canonical_data.get("raw", {})
    resolved["_canonical_file_name"] = canonical_name
    resolved["_duplicate_resolved"] = True
    return resolved


def _load_bp_corrections():
    """Load manually reviewed BP/time bindings without changing OCR source data."""
    if not _BP_CORRECTIONS_PATH.exists():
        return {}
    try:
        return json.loads(_BP_CORRECTIONS_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _load_bp_additions(file_name):
    if not _BP_ADDITIONS_PATH.exists():
        return []
    try:
        additions = json.loads(_BP_ADDITIONS_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return additions.get(file_name, additions.get(f"{Path(file_name).stem}.pdf", []))


def _apply_bp_correction(row, file_name, corrections):
    correction_set = corrections.get(file_name, {})
    if not correction_set:
        correction_set = corrections.get(f"{Path(file_name).stem}.pdf", {})
    correction = correction_set.get(row.get("血压值", ""), {})
    if correction:
        for field in (
            "具体日期时间", "时间来源", "时间精度", "原始时间表达", "时间开始", "时间结束",
            "事件类型", "事件时间", "相对时间", "测量类型", "第几次入院", "血压值", "收缩压",
            "舒张压", "治疗阶段", "复核状态"
        ):
            if field in correction:
                row[field] = correction[field]
    return row
