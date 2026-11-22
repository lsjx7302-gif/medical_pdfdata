"""Legacy single-process MySQL writer.

The Java management backend is the sole writer of clinical tables in the
deployed architecture. This module is kept for the standalone CLI pipeline and
must not be called from the stateless HTTP path (``/internal/v1``).
"""

from pathlib import Path

from config.settings import archive_retention_days
from core.extraction.identity import deidentify_medical_text
from core.orchestration import prepare_result_for_outputs
from db.mysql_client import MySQLClient


def save_to_mysql(result, pdf_path, icd_client=None):
    if result.get("status") != "success":
        result["db_status"] = "skipped"
        result["db_error"] = "extract_failed"
        return result

    prepare_result_for_outputs(result, pdf_path, icd_client=icd_client)
    visit_id = result["visit_id"]
    patient_id = result["patient_internal_id"]
    raw_text, _ = deidentify_medical_text(result.get("raw_text", ""))
    structured_json = {
        "file_name": Path(pdf_path).name,
        "pdf_path": str(pdf_path),
        "chunks": result.get("chunks"),
        "raw": result.get("raw", {}),
        "report_rows": result.get("report_rows", {}),
    }

    retention_days = archive_retention_days()
    if retention_days is None:
        print(
            "[WARN] MEDICAL_ARCHIVE_RETENTION_DAYS 不是整数，"
            "本次永久保留全文存档（请检查 .env）"
        )

    client = None
    try:
        client = MySQLClient()
        archived = client.insert_record(
            visit_id, raw_text, structured_json, retention_days=retention_days
        )
        result["archive_status"] = "saved" if archived else "skipped"
        client.insert_structured_tables(patient_id, raw_text, structured_json)
        result["db_status"] = "success"
    except Exception as e:
        result["db_status"] = "error"
        result["db_error"] = str(e)
    finally:
        if client:
            client.close()

    return result


def load_learned_terminology():
    """Load persisted review outcomes once per run; failures must not block extraction."""
    client = None
    try:
        client = MySQLClient()
        return client.list_learned_terminology()
    except Exception as exc:
        print(f"[WARN] 无法读取已沉淀的术语审核结果，本次不套用：{exc}")
        return []
    finally:
        if client:
            client.close()
