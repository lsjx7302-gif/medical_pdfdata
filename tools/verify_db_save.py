import json
from pathlib import Path

from db.mysql_client import MySQLClient
from core.extraction.identity import make_patient_internal_id, make_visit_internal_id


def verify(json_dir="output/json"):
    client = MySQLClient()
    results = []
    try:
        for path in sorted(Path(json_dir).glob("test*.json")):
            data = json.loads(path.read_text(encoding="utf-8"))
            payload = {
                "file_name": path.name,
                "raw": data.get("raw", {}),
                "report_rows": data.get("report_rows", {}),
            }
            raw = payload["raw"]
            patient_id = raw.get("patient_internal_id") or make_patient_internal_id(path.name)
            visit_id = raw.get("visit_internal_id") or make_visit_internal_id(patient_id, path.name)
            try:
                # Do not re-archive here: the JSON snapshot intentionally has no
                # full text, so insert_record would replace the real archive
                # with an empty string. This tool only re-verifies structured
                # tables; inserting them calls ensure_visit_exists() itself.
                client.insert_structured_tables(patient_id, "", payload)
                client.cursor.execute(
                    "SELECT COUNT(*) FROM diagnosis_info WHERE patient_id=%s",
                    (patient_id,)
                )
                diagnosis_count = client.cursor.fetchone()[0]
                client.cursor.execute(
                    "SELECT COUNT(*) FROM clinical_indicator WHERE patient_id=%s",
                    (patient_id,)
                )
                indicator_count = client.cursor.fetchone()[0]
                client.cursor.execute(
                    """SELECT COUNT(*) FROM clinical_indicator
                       WHERE patient_id=%s
                         AND COALESCE(time_precision, '') NOT IN ('period', 'unknown')
                         AND (detection_time IS NULL OR trend_timestamp IS NULL)""",
                    (patient_id,)
                )
                unresolved_required_time_count = client.cursor.fetchone()[0]
                client.cursor.execute(
                    """SELECT COUNT(*) FROM clinical_indicator
                       WHERE patient_id=%s AND related_diagnosis <> ''
                         AND related_diagnosis NOT LIKE %s""",
                    (patient_id, "%高血压%")
                )
                unrelated_diagnosis_count = client.cursor.fetchone()[0]
                client.cursor.execute(
                    """SELECT COUNT(*) FROM terminology_review r
                       JOIN terminology_mapping m ON m.mapping_id=r.mapping_id
                       WHERE m.patient_id=%s AND r.status='pending'""",
                    (patient_id,)
                )
                pending_review_count = client.cursor.fetchone()[0]
                results.append({
                    "file": path.name,
                    "patient_internal_id": patient_id,
                    "visit_internal_id": visit_id,
                    "db_status": "success",
                    "diagnosis_rows": diagnosis_count,
                    "indicator_rows": indicator_count,
                    "unresolved_required_times": unresolved_required_time_count,
                    "unrelated_bp_diagnoses": unrelated_diagnosis_count,
                    "pending_review_rows": pending_review_count
                })
            except Exception as exc:
                client.conn.rollback()
                results.append({
                    "file": path.name,
                    "db_status": "error",
                    "error": str(exc)
                })
    finally:
        client.close()
    return results


if __name__ == "__main__":
    print(json.dumps(verify(), ensure_ascii=False, indent=2))
