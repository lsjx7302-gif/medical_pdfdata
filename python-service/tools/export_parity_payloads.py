"""Export existing output JSON files as stateless extraction payloads.

The Java parity harness consumes these fixtures. They intentionally contain the
current raw facts and report rows; source keys are empty for legacy JSON files
and will be populated by the stateless Python endpoint in normal operation.
"""

import argparse
import json
import sys
from copy import deepcopy
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from core.knowledge.terminology_payload import persistable_terms  # noqa: E402


def fact_ids(raw):
    return {
        "source_document": [
            item.get("source_document_id")
            for item in raw.get("source_documents", []) or []
            if isinstance(item, dict) and item.get("source_document_id")
        ],
        "medical_event": [
            item.get("event_id")
            for item in raw.get("medical_events", []) or []
            if isinstance(item, dict) and item.get("event_id")
        ],
        "blood_pressure": [
            item.get("bp_id")
            for item in raw.get("blood_pressures", []) or []
            if isinstance(item, dict) and item.get("bp_id")
        ],
        "diagnosis": [
            item.get("diagnosis_id")
            for item in raw.get("diagnosis_facts", []) or []
            if isinstance(item, dict) and item.get("diagnosis_id")
        ],
        "lab_result": [
            item.get("lab_id")
            for item in raw.get("lab_result_facts", []) or []
            if isinstance(item, dict) and item.get("lab_id")
        ],
    }


def build_payload(path):
    data = json.loads(path.read_text(encoding="utf-8"))
    raw = data.get("raw") or {}
    patient_id = data.get("patient_internal_id") or raw.get("patient_internal_id")
    visit_id = data.get("visit_id") or raw.get("visit_internal_id")
    return {
        "contract_version": 1,
        "status": "success",
        "file_name": data.get("file_name") or path.name,
        "pdf_path": data.get("pdf_path") or "",
        "chunks": data.get("chunks", 0),
        "patient": {
            "patient_id": patient_id,
            "gender": raw.get("gender", ""),
            "age": raw.get("age", ""),
            "masked_name": raw.get("masked_name") or raw.get("name", ""),
            "masked_identifier": raw.get("masked_identifier", ""),
        },
        "patient_id": patient_id,
        "visit_id": visit_id,
        "raw": raw,
        "raw_original": deepcopy(raw),
        "raw_text": "",
        "report_rows": data.get("report_rows") or {},
        "fact_ids": fact_ids(raw),
        "terminology_terms": persistable_terms(raw),
        "overlay": {
            "applied_change_ids": [],
            "orphan_change_ids": [],
            "revision": 0,
        },
        "warnings": [],
        "error": "",
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--json-dir", default="output/json")
    parser.add_argument(
        "--output-dir",
        default="../java-backend/src/test/resources/parity",
    )
    args = parser.parse_args()

    json_dir = Path(args.json_dir)
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    files = sorted(json_dir.glob("*.json"))
    if not files:
        raise SystemExit(f"no JSON files found in {json_dir}")

    for path in files:
        payload = build_payload(path)
        target = output_dir / path.name
        target.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        print(
            f"{path.name}: events={len(payload['raw'].get('medical_events', []))} "
            f"bp={len(payload['raw'].get('blood_pressures', []))} "
            f"dx={len(payload['raw'].get('diagnosis_facts', []))} "
            f"lab={len(payload['raw'].get('lab_result_facts', []))} "
            f"report_bp={len(payload['report_rows'].get('blood_pressure', []))} "
            f"report_dx={len(payload['report_rows'].get('diagnosis', []))} "
            f"report_lab={len(payload['report_rows'].get('lab_result', []))}"
        )


if __name__ == "__main__":
    main()
