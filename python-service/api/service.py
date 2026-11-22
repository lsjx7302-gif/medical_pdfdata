"""Processing and query helpers shared by the FastAPI routes."""

import threading
from pathlib import Path

from config.settings import stateless_mode
from core.knowledge.icd_api import ICDAPIClient
from core.orchestration import json_safe_result, prepare_result_for_outputs
from core.pipeline import run
from db.legacy_writer import load_learned_terminology, save_to_mysql
from db.mysql_client import MySQLClient
from db.query_repository import (  # noqa: F401  (re-exported for api.main)
    get_patient,
    get_visit,
    list_patients,
)

# The pipeline has process-wide caches (page maps, LLM/ICD caches); serialize
# extraction so concurrent HTTP requests cannot race them.
_PROCESS_LOCK = threading.Lock()


def counts(result):
    raw = result.get("raw", {}) or {}
    rows = result.get("report_rows", {}) or {}
    return {
        "blood_pressure_facts": len(raw.get("blood_pressures", []) or []),
        "diagnosis_facts": len(raw.get("diagnosis_facts", []) or []),
        "lab_result_facts": len(raw.get("lab_result_facts", []) or []),
        "blood_pressure_report_rows": len(rows.get("blood_pressure", []) or []),
        "diagnosis_report_rows": len(rows.get("diagnosis", []) or []),
        "lab_report_rows": len(rows.get("lab_result", []) or []),
    }


def _response(result, pdf_path, include_raw):
    safe = json_safe_result(result)
    rows = safe.get("report_rows", {}) or {}
    summary_rows = rows.get("summary", []) or []
    response = {
        "status": safe.get("status") or ("error" if safe.get("error") else "success"),
        "file_name": Path(pdf_path).name,
        "patient_internal_id": safe.get("patient_internal_id"),
        "visit_internal_id": safe.get("visit_id"),
        "summary": summary_rows[0] if summary_rows else {},
        "report_rows": rows,
        "counts": counts(safe),
        "db_status": safe.get("db_status", ""),
        "db_error": safe.get("db_error", ""),
        "archive_status": safe.get("archive_status", ""),
        "error": safe.get("error", ""),
    }
    if include_raw:
        response["raw"] = safe.get("raw", {})
    return response


def process_pdf(
    pdf_path,
    save_db=False,
    include_raw=False,
    bp_llm=None,
    mode=None,
    learned_terms=None,
    icd_client=None,
):
    """Run the normal extraction pipeline and return an API response."""
    if save_db and stateless_mode():
        raise RuntimeError(
            "stateless 模式禁止写库（MEDICAL_STATELESS=1）。"
            "临床表由 Java 管理后端写入；仅旧单体模式需设置 MEDICAL_STATELESS=0。"
        )
    if learned_terms is None:
        learned_terms = load_learned_terminology() if save_db else []
    icd_client = icd_client or ICDAPIClient()
    with _PROCESS_LOCK:
        result = run(pdf_path, mode=mode, learned_terms=learned_terms, bp_llm=bp_llm)
    prepare_result_for_outputs(result, pdf_path, icd_client=icd_client)
    if save_db:
        save_to_mysql(result, pdf_path, icd_client=icd_client)
    else:
        result["db_status"] = "skipped"
    return _response(result, pdf_path, include_raw)


def process_batch(
    pdf_paths,
    save_db=False,
    include_raw=False,
    bp_llm=None,
    mode=None,
):
    if save_db and stateless_mode():
        raise RuntimeError(
            "stateless 模式禁止写库（MEDICAL_STATELESS=1）。"
            "临床表由 Java 管理后端写入；仅旧单体模式需设置 MEDICAL_STATELESS=0。"
        )
    learned_terms = load_learned_terminology() if save_db else []
    icd_client = ICDAPIClient()
    results = []
    for pdf_path in pdf_paths:
        try:
            results.append(
                process_pdf(
                    pdf_path,
                    save_db=save_db,
                    include_raw=include_raw,
                    bp_llm=bp_llm,
                    mode=mode,
                    learned_terms=learned_terms,
                    icd_client=icd_client,
                )
            )
        except Exception as exc:
            results.append({
                "status": "error",
                "file_name": Path(pdf_path).name,
                "summary": {},
                "report_rows": {},
                "counts": {},
                "db_status": "skipped" if not save_db else "error",
                "error": str(exc),
            })
    success = sum(1 for item in results if item.get("status") == "success")
    return {
        "total": len(results),
        "success": success,
        "failed": len(results) - success,
        "results": results,
    }


def check_ready():
    result = {"status": "ok", "database": "ok", "icd_api": "unknown", "error": ""}
    try:
        client = MySQLClient(initialize=False)
        try:
            cursor = client.conn.cursor()
            cursor.execute("SELECT 1")
            cursor.fetchone()
            cursor.close()
        finally:
            client.close()
    except Exception as exc:
        result["status"] = "degraded"
        result["database"] = "unavailable"
        result["error"] = str(exc)
    try:
        icd = ICDAPIClient()
        probe = icd.search_diagnosis("高血压")
        result["icd_api"] = probe.get("status", "unknown")
    except Exception as exc:
        result["icd_api"] = "unavailable"
        if not result["error"]:
            result["error"] = str(exc)
    return result
