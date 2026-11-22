"""Shared post-extraction orchestration.

These helpers attach stable record identifiers and build ``report_rows``. They
are used by both the CLI (``main.py``) and the HTTP layer, so they must not
depend on either. Keep database access out of this module: the legacy write
path lives in ``db/legacy_writer.py``.
"""

import re
from pathlib import Path

from core.extraction.identity import (
    make_patient_internal_id,
    make_visit_internal_id,
)
from core.knowledge.facts import attach_fact_identifiers
from core.reporting.bp_rows import result_to_bp_rows
from core.reporting.diagnosis_rows import result_to_diagnosis_rows
from core.reporting.lab_rows import result_to_lab_rows
from core.reporting.report import result_to_summary_row


def json_safe_result(result):
    if not isinstance(result, dict):
        return result
    data = dict(result)
    data.pop("raw_text", None)
    return data


def attach_record_identifiers(result, pdf_path):
    if result.get("status") != "success":
        return result
    raw = result.setdefault("raw", {})
    patient_id = raw.get("patient_internal_id")
    if not patient_id or patient_id == "未提及":
        masked = raw.get("masked_identifier") or raw.get("name", "")
        identity_source = (
            masked
            if re.fullmatch(r"\d{1,2}\*{4}\d{1,2}", str(masked))
            else Path(pdf_path).name
        )
        patient_id = make_patient_internal_id(identity_source)
    visit_id = make_visit_internal_id(patient_id, Path(pdf_path).name)
    raw["patient_internal_id"] = patient_id
    raw["visit_internal_id"] = visit_id
    attach_fact_identifiers(raw, patient_id, visit_id)
    result["patient_internal_id"] = patient_id
    result["visit_id"] = visit_id
    return result


def attach_report_rows(result, icd_client=None):
    if result.get("status") != "success":
        return result
    result["report_rows"] = {
        "summary": [result_to_summary_row(result)],
        "blood_pressure": result_to_bp_rows(result),
        "diagnosis": result_to_diagnosis_rows(result, icd_client=icd_client),
        "lab_result": result_to_lab_rows(result),
    }
    return result


def prepare_result_for_outputs(result, pdf_path, icd_client=None):
    attach_record_identifiers(result, pdf_path)
    attach_report_rows(result, icd_client=icd_client)
    return result
