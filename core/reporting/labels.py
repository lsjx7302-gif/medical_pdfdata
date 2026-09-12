"""Display helpers: treatment stage, department and masked identifiers."""

import re
from core.extraction.identity import make_patient_internal_id, make_visit_internal_id
from pathlib import Path


def _treatment_stage(item):
    text = f"{item.get('stage', '')} {item.get('section', '')} {item.get('context', '')}"
    if re.search(r"治疗前|用药前|入院时|入院情况|入院查体", text):
        return "治疗前"
    if re.search(r"治疗后|经治疗|用药后|出院时|出院情况|出院前", text):
        return "治疗后"
    if re.search(r"治疗中|入院后|病程中|目前情况|动态血压|24小时动态", text):
        return "治疗中"
    return "阶段待确认"


def _record_datetime(item):
    return (
        item.get("date_time")
        or item.get("date", "")
    )


def _normalize_department(value):
    value = str(value or "").strip()
    aliases = {
        "血液肿瘪科": "血液肿瘤科",
        "耳鼻咽喉": "耳鼻咽喉科",
    }
    return aliases.get(value, value)


def _display_identifiers(result, raw):
    file_name = result.get("file_name", Path(result.get("pdf_path", "")).name)
    patient_id = raw.get("patient_internal_id")
    if not patient_id or patient_id == "未提及":
        masked = raw.get("masked_identifier") or raw.get("name", "")
        # Only a two-digits/four-stars/two-digits value is reliable enough to
        # link multiple files. Otherwise use the file as an isolated patient
        # key so two people sharing a surname are never merged accidentally.
        identity_source = masked if re.fullmatch(r"\d{1,2}\*{4}\d{1,2}", str(masked)) else file_name
        patient_id = make_patient_internal_id(identity_source)
    visit_id = raw.get("visit_internal_id") or result.get("visit_id")
    if not visit_id:
        visit_id = make_visit_internal_id(patient_id, file_name)
    return patient_id, visit_id
