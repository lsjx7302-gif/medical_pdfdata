"""Processing and query helpers shared by the FastAPI routes."""

import threading
from pathlib import Path

import pymysql

import main as cli
from core.knowledge.icd_api import ICDAPIClient
from core.pipeline import run
from db.mysql_client import MySQLClient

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
    safe = cli.json_safe_result(result)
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
    save_db=True,
    include_raw=False,
    bp_llm=None,
    mode=None,
    learned_terms=None,
    icd_client=None,
):
    """Run the normal extraction pipeline and return an API response."""
    if learned_terms is None:
        learned_terms = cli.load_learned_terminology() if save_db else []
    icd_client = icd_client or ICDAPIClient()
    with _PROCESS_LOCK:
        result = run(pdf_path, mode=mode, learned_terms=learned_terms, bp_llm=bp_llm)
    cli.prepare_result_for_outputs(result, pdf_path, icd_client=icd_client)
    if save_db:
        cli.save_to_mysql(result, pdf_path, icd_client=icd_client)
    else:
        result["db_status"] = "skipped"
    return _response(result, pdf_path, include_raw)


def process_batch(
    pdf_paths,
    save_db=True,
    include_raw=False,
    bp_llm=None,
    mode=None,
):
    learned_terms = cli.load_learned_terminology() if save_db else []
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


def _dict_cursor(client):
    return client.conn.cursor(pymysql.cursors.DictCursor)


def _rows(cursor, sql, params):
    cursor.execute(sql, params)
    return cursor.fetchall()


def list_patients(limit=50, offset=0):
    client = MySQLClient(initialize=False)
    try:
        cursor = _dict_cursor(client)
        total = _rows(cursor, "SELECT COUNT(*) AS total FROM patient_info", ())[0]["total"]
        items = _rows(
            cursor,
            """SELECT patient_id, masked_name, masked_identifier, gender, age,
                      created_at, updated_at
               FROM patient_info
               ORDER BY created_at DESC, patient_id
               LIMIT %s OFFSET %s""",
            (limit, offset),
        )
        cursor.close()
        return {"total": total, "items": items}
    finally:
        client.close()


def get_patient(patient_id):
    client = MySQLClient(initialize=False)
    try:
        cursor = _dict_cursor(client)
        patient = _rows(
            cursor,
            """SELECT patient_id, masked_name, masked_identifier, gender, age,
                      created_at, updated_at
               FROM patient_info WHERE patient_id=%s""",
            (patient_id,),
        )
        if not patient:
            return None
        patient = patient[0]
        visits = _rows(
            cursor,
            """SELECT v.visit_id, v.created_at
               FROM visit v
               WHERE v.visit_id IN (
                   SELECT visit_id FROM medical_event WHERE patient_id=%s
                   UNION SELECT visit_id FROM blood_pressure WHERE patient_id=%s
                   UNION SELECT visit_id FROM diagnosis WHERE patient_id=%s
               )
               ORDER BY v.created_at DESC, v.visit_id""",
            (patient_id, patient_id, patient_id),
        )
        blood_pressure = _rows(
            cursor,
            "SELECT * FROM clinical_indicator WHERE patient_id=%s ORDER BY detection_time",
            (patient_id,),
        )
        diagnosis = _rows(
            cursor,
            "SELECT * FROM diagnosis_info WHERE patient_id=%s ORDER BY diagnosis_time",
            (patient_id,),
        )
        lab = _rows(
            cursor,
            "SELECT * FROM lab_info WHERE patient_id=%s ORDER BY measurement_time",
            (patient_id,),
        )
        cursor.close()
        return {
            "patient_id": patient_id,
            "patient": patient,
            "visits": visits,
            "report_rows": {
                "blood_pressure": blood_pressure,
                "diagnosis": diagnosis,
                "lab_result": lab,
            },
            "counts": {
                "visits": len(visits),
                "blood_pressure": len(blood_pressure),
                "diagnosis": len(diagnosis),
                "lab_result": len(lab),
            },
        }
    finally:
        client.close()


def get_visit(visit_id):
    client = MySQLClient(initialize=False)
    try:
        cursor = _dict_cursor(client)
        visit = _rows(
            cursor,
            "SELECT visit_id, created_at FROM visit WHERE visit_id=%s",
            (visit_id,),
        )
        if not visit:
            return None
        patient_rows = _rows(
            cursor,
            "SELECT patient_id FROM medical_event WHERE visit_id=%s LIMIT 1",
            (visit_id,),
        )
        patient_id = patient_rows[0]["patient_id"] if patient_rows else None
        patient = {}
        if patient_id:
            found = _rows(
                cursor,
                """SELECT patient_id, masked_name, masked_identifier, gender, age
                   FROM patient_info WHERE patient_id=%s""",
                (patient_id,),
            )
            patient = found[0] if found else {}
        events = _rows(
            cursor,
            """SELECT event_id, event_type, event_title, event_start_time,
                      event_end_time, time_precision, department, doctor,
                      page_start, page_end, source_start, source_end, confidence
               FROM medical_event WHERE visit_id=%s ORDER BY source_start""",
            (visit_id,),
        )
        blood_pressure = _rows(
            cursor,
            """SELECT * FROM blood_pressure
               WHERE visit_id=%s ORDER BY measurement_time""",
            (visit_id,),
        )
        diagnosis = _rows(
            cursor,
            """SELECT * FROM diagnosis
               WHERE visit_id=%s ORDER BY diagnosis_time""",
            (visit_id,),
        )
        report_rows = {}
        if patient_id:
            report_rows = {
                "blood_pressure": _rows(
                    cursor,
                    """SELECT * FROM clinical_indicator
                       WHERE patient_id=%s ORDER BY detection_time""",
                    (patient_id,),
                ),
                "diagnosis": _rows(
                    cursor,
                    """SELECT * FROM diagnosis_info
                       WHERE patient_id=%s ORDER BY diagnosis_time""",
                    (patient_id,),
                ),
                "lab_result": _rows(
                    cursor,
                    """SELECT * FROM lab_info
                       WHERE patient_id=%s ORDER BY measurement_time""",
                    (patient_id,),
                ),
            }
        cursor.close()
        return {
            "visit_id": visit_id,
            "patient": patient,
            "events": events,
            "blood_pressure": blood_pressure,
            "diagnosis": diagnosis,
            "report_rows": report_rows,
            "counts": {
                "events": len(events),
                "blood_pressure": len(blood_pressure),
                "diagnosis": len(diagnosis),
                "lab_result": len(report_rows.get("lab_result", [])),
            },
        }
    finally:
        client.close()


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
