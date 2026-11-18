import unittest

from core.manual_overlay import apply_manual_changes, bp_fingerprint
from core.reporting.bp_rows import result_to_bp_rows
from core.reporting.diagnosis_rows import result_to_diagnosis_rows
from core.reporting.lab_rows import result_to_lab_rows
from core.reporting.source_keys import report_source_key


def base_raw():
    return {
        "patient_internal_id": "P-TEST",
        "visit_internal_id": "V-TEST",
        "source_documents": [{"source_document_id": "SRC-TEST"}],
        "blood_pressure_records": [],
        "blood_pressures": [],
        "diagnoses": [],
        "diagnosis_facts": [],
        "lab_results": [],
        "lab_result_facts": [],
        "medical_events": [],
        "normalized_terms": [],
    }


def bp_pair():
    record = {
        "bp_id": "BP-TEST",
        "blood_pressure": {
            "systolic": "160",
            "diastolic": "82",
            "raw": "160/82mmHg",
        },
        "date_time": "2026-05-25",
        "measurement_type": "全天血压平均值",
        "time_source": "dynamic_bp_progress_note_time",
        "review_status": "待复核",
        "event_type": "progress_note",
        "department": "心内科",
        "source_start": 10,
        "source_text": "160/82mmHg",
        "context": "160/82mmHg",
        "confidence": 0.6,
    }
    fact = {
        "bp_id": "BP-TEST",
        "event_id": None,
        "systolic": "160",
        "diastolic": "82",
        "unit": "mmHg",
        "measurement_time": "2026-05-25",
        "measurement_type": "全天血压平均值",
        "time_source": "dynamic_bp_progress_note_time",
        "time_precision": "day",
        "review_status": "待复核",
        "event_type": "progress_note",
        "department": "心内科",
        "source_document_id": "SRC-TEST",
        "source_start": 10,
        "source_text": "160/82mmHg",
        "confidence": 0.6,
    }
    return record, fact


def diagnosis_pair():
    record = {
        "diagnosis_id": "DX-TEST",
        "content": "高血压",
        "normalized_name": "高血压",
        "department": "心内科",
        "type": "入院诊断",
        "event_type": "admission_record",
        "date_time": "2026-05-01",
        "evidence": "高血压",
        "certainty": "confirmed",
    }
    fact = {
        "diagnosis_id": "DX-TEST",
        "event_id": None,
        "raw_diagnosis": "高血压",
        "normalized_diagnosis": "高血压",
        "diagnosis_status": "confirmed",
        "diagnosis_type": "admission_diagnosis",
        "diagnosis_time": "2026-05-01",
        "time_precision": "day",
        "department": "心内科",
        "event_type": "admission_record",
        "evidence_text": "高血压",
        "confidence": 0.9,
        "is_noise": 0,
    }
    return record, fact


def lab_pair():
    record = {
        "lab_id": "LAB-TEST",
        "name": "葡萄糖",
        "value": "5.6",
        "raw_value": "5.6",
        "unit": "mmol/L",
        "date_time": "2026-05-01",
        "time_source": "medical_event_time",
        "source_start": 20,
        "source_text": "葡萄糖 5.6 mmol/L",
        "confidence": 0.9,
    }
    fact = {
        "lab_id": "LAB-TEST",
        "event_id": None,
        "name": "葡萄糖",
        "raw_value": "5.6",
        "value": "5.6",
        "unit": "mmol/L",
        "measurement_time": "2026-05-01",
        "time_precision": "day",
        "time_source": "medical_event_time",
        "source_document_id": "SRC-TEST",
        "source_start": 20,
        "source_text": "葡萄糖 5.6 mmol/L",
        "confidence": 0.9,
    }
    return record, fact


def report(result):
    return {
        "file_name": "test.pdf",
        "raw": result,
    }


class ManualOverlayTests(unittest.TestCase):
    def test_bp_upsert_updates_raw_record_and_fact(self):
        raw = base_raw()
        record, fact = bp_pair()
        raw["blood_pressure_records"].append(record)
        raw["blood_pressures"].append(fact)

        result = {"file_name": "test.pdf", "raw": raw}
        overlay = apply_manual_changes(
            result,
            [{
                "id": 101,
                "entity_type": "BP",
                "entity_key": "BP-TEST",
                "operation": "UPSERT",
                "payload": {
                    "measurement_time": "2026-05-10",
                    "review_status": "人工确认",
                    "keep_in_report": True,
                },
                "revision": 3,
            }],
        )

        self.assertEqual(overlay["applied_change_ids"], [101])
        self.assertEqual(overlay["orphan_change_ids"], [])
        self.assertEqual(overlay["revision"], 3)
        self.assertEqual(record["date_time"], "2026-05-10")
        self.assertEqual(record["review_status"], "人工确认")
        self.assertEqual(fact["measurement_time"], "2026-05-10")
        self.assertEqual(fact["review_status"], "人工确认")
        self.assertEqual(fact["manual_change_id"], 101)

        rows = result_to_bp_rows(report(raw))
        self.assertEqual(len(rows), 1)
        self.assertTrue(rows[0]["具体日期时间"].startswith("2026-05-10"))
        self.assertEqual(rows[0]["复核状态"], "人工确认")
        self.assertEqual(rows[0]["source_fact_id"], "BP-TEST")
        self.assertEqual(
            rows[0]["source_key"],
            report_source_key("V-TEST", "BP-TEST"),
        )

    def test_bp_delete_suppresses_fact_and_report_row(self):
        raw = base_raw()
        record, fact = bp_pair()
        raw["blood_pressure_records"].append(record)
        raw["blood_pressures"].append(fact)

        overlay = apply_manual_changes(
            {"raw": raw},
            [{
                "id": 102,
                "entity_type": "BP",
                "entity_key": "BP-TEST",
                "operation": "DELETE",
            }],
        )
        self.assertEqual(overlay["applied_change_ids"], [102])
        self.assertTrue(record["_manual_suppressed"])
        self.assertTrue(fact["_manual_suppressed"])
        self.assertEqual(result_to_bp_rows(report(raw)), [])

    def test_bp_append_creates_manual_record_and_report_row(self):
        raw = base_raw()
        overlay = apply_manual_changes(
            {"raw": raw, "file_name": "test.pdf"},
            [{
                "id": 103,
                "entity_type": "BP",
                "entity_key": "",
                "operation": "APPEND",
                "payload": {
                    "systolic": "125",
                    "diastolic": "78",
                    "measurement_time": "2026-05-09",
                    "measurement_type": "全天血压平均值",
                    "review_status": "人工确认",
                },
            }],
        )
        self.assertEqual(overlay["applied_change_ids"], [103])
        self.assertEqual(len(raw["blood_pressure_records"]), 1)
        self.assertEqual(len(raw["blood_pressures"]), 1)
        self.assertTrue(raw["blood_pressures"][0]["bp_id"].startswith("MANUAL-BP-"))
        rows = result_to_bp_rows(report(raw))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["复核状态"], "人工确认")
        self.assertTrue(rows[0]["source_fact_id"].startswith("MANUAL-BP-"))

    def test_fallback_fingerprint_matches_renamed_source(self):
        raw = base_raw()
        record, fact = bp_pair()
        raw["blood_pressure_records"].append(record)
        raw["blood_pressures"].append(fact)
        fingerprint = bp_fingerprint(
            "test.pdf", "160", "82", "2026-05-25", "全天血压平均值",
            10, "160/82mmHg",
        )
        overlay = apply_manual_changes(
            {"raw": raw, "file_name": "test.pdf"},
            [{
                "id": 104,
                "entity_type": "BP",
                "entity_key": "BP-NOT-FOUND",
                "fallback_key": fingerprint,
                "operation": "UPSERT",
                "payload": {"review_status": "人工确认"},
            }],
        )
        self.assertEqual(overlay["applied_change_ids"], [104])
        self.assertEqual(fact["review_status"], "人工确认")

    def test_unmatched_change_is_reported_as_orphan(self):
        overlay = apply_manual_changes(
            {"raw": base_raw()},
            [{
                "id": 105,
                "entity_type": "BP",
                "entity_key": "BP-MISSING",
                "fallback_key": "missing",
                "operation": "UPSERT",
                "payload": {"review_status": "人工确认"},
            }],
        )
        self.assertEqual(overlay["applied_change_ids"], [])
        self.assertEqual(overlay["orphan_change_ids"], [105])

    def test_diagnosis_icd_override_reaches_report_row(self):
        raw = base_raw()
        record, fact = diagnosis_pair()
        raw["diagnoses"].append(record)
        raw["diagnosis_facts"].append(fact)

        overlay = apply_manual_changes(
            {"raw": raw, "file_name": "test.pdf"},
            [{
                "id": 106,
                "entity_type": "DIAGNOSIS",
                "entity_key": "DX-TEST",
                "operation": "UPSERT",
                "payload": {
                    "icd11_code": "BA00",
                    "icd11_title": "原发性高血压",
                },
            }],
        )
        self.assertEqual(overlay["applied_change_ids"], [106])
        rows = result_to_diagnosis_rows(report(raw))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["ICD-11编码"], "BA00")
        self.assertEqual(rows[0]["ICD-11名称"], "原发性高血压")
        self.assertEqual(rows[0]["source_fact_id"], "DX-TEST")

    def test_lab_upsert_updates_report_row_and_source_key(self):
        raw = base_raw()
        record, fact = lab_pair()
        raw["lab_results"].append(record)
        raw["lab_result_facts"].append(fact)

        overlay = apply_manual_changes(
            {"raw": raw, "file_name": "test.pdf"},
            [{
                "id": 107,
                "entity_type": "LAB",
                "entity_key": "LAB-TEST",
                "operation": "UPSERT",
                "payload": {
                    "unit": "mg/dL",
                    "measurement_time": "2026-05-02",
                },
            }],
        )
        self.assertEqual(overlay["applied_change_ids"], [107])
        rows = result_to_lab_rows(report(raw))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["单位"], "mg/dL")
        self.assertTrue(rows[0]["检测时间"].startswith("2026-05-02"))
        self.assertEqual(rows[0]["source_fact_id"], "LAB-TEST")
        self.assertTrue(rows[0]["source_key"].startswith("REPORT-"))

    def test_lab_delete_removes_report_row(self):
        raw = base_raw()
        record, fact = lab_pair()
        raw["lab_results"].append(record)
        raw["lab_result_facts"].append(fact)

        apply_manual_changes(
            {"raw": raw},
            [{
                "id": 108,
                "entity_type": "LAB",
                "entity_key": "LAB-TEST",
                "operation": "DELETE",
            }],
        )
        self.assertEqual(result_to_lab_rows(report(raw)), [])


if __name__ == "__main__":
    unittest.main()
