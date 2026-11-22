"""Read-only clinical queries used by the deprecated public API.

The Java management backend owns these endpoints going forward. Keeping the
SQL here (instead of in ``api/service.py``) preserves the layering: HTTP code
never talks to the database directly.
"""

import pymysql

from db.mysql_client import MySQLClient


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
