import unittest

from core.knowledge.facts import attach_fact_identifiers, build_standardized_facts
from db.mysql_client import MySQLClient


class RecordingCursor:
    def __init__(self):
        self.calls = []
        self.fetchone_result = None

    def execute(self, sql, params=None):
        self.calls.append((sql, params))

    def fetchone(self):
        return self.fetchone_result

    def fetchall(self):
        return []


class V5FactsTests(unittest.TestCase):
    def test_bp_duplicates_require_same_value_time_and_similar_source(self):
        # 事实表只收报表范围内的动态血压值，所以这里用全天血压平均值。
        raw = {
            "blood_pressure_records": [
                {
                    "date_time": "2026-05-21 08:30:00",
                    "time_precision": "minute",
                    "time_source": "动态血压",
                    "event_type": "progress_note",
                    "measurement_type": "全天血压平均值",
                    "blood_pressure": {"systolic": "140", "diastolic": "90", "raw": "BP140/90mmHg"},
                    "source_text": "动态血压：BP140/90mmHg",
                    "context": "2026-05-21 08:30 24小时动态血压平均值140/90mmHg",
                    "source_start": 25,
                    "confidence": 0.96,
                },
                {
                    "date_time": "2026-05-21 12:00:00",
                    "time_precision": "minute",
                    "time_source": "动态血压",
                    "event_type": "progress_note",
                    "measurement_type": "全天血压平均值",
                    "blood_pressure": {"systolic": "140", "diastolic": "90", "raw": "BP140/90mmHg"},
                    "source_text": "动态血压：BP140/90mmHg",
                    "context": "2026-05-21 12:00 24小时动态血压平均值140/90mmHg",
                    "source_start": 80,
                    "confidence": 0.96,
                },
                {
                    "date_time": "2026-05-21 08:30:00",
                    "time_precision": "minute",
                    "time_source": "动态血压",
                    "event_type": "progress_note",
                    "measurement_type": "全天血压平均值",
                    "blood_pressure": {"systolic": "140", "diastolic": "90", "raw": "BP140/90mmHg"},
                    "source_text": "动态血压：BP140/90mmHg",
                    "context": "历史记录：2026-05-21 08:30 24小时动态血压平均值140/90mmHg",
                    "source_start": 140,
                    "confidence": 0.90,
                },
            ],
            "diagnoses": [],
        }
        text = (
            "2026-05-21 08:30 病程记录 24小时动态血压平均值140/90mmHg\n"
            "2026-05-21 12:00 病程记录 24小时动态血压平均值140/90mmHg\n"
            "历史记录：2026-05-21 08:30 24小时动态血压平均值140/90mmHg"
        )
        facts = build_standardized_facts(text, raw, pdf_path="case.pdf")
        duplicate_flags = [item["is_duplicate"] for item in facts["blood_pressures"]]

        self.assertEqual(len(facts["blood_pressures"]), 3)
        self.assertEqual(duplicate_flags.count(True), 1)
        self.assertEqual(duplicate_flags.count(False), 2)

    def test_systolic_only_bp_candidate_is_not_preserved_as_fact(self):
        raw = {
            "blood_pressure_records": [{
                "date_time": "2023",
                "time_precision": "year",
                "time_source": "relative_time_in_history",
                "record_time": "2026-04-27 17:12:03",
                "event_type": "history",
                "measurement_type": "收缩压单值/病史血压",
                "review_status": "单值待复核",
                "blood_pressure": {"systolic": "130", "diastolic": "", "raw": "SBP130mmHg"},
                "source_text": "既往3年前发现血压升高，收缩压约130mmHg左右",
                "context": "申请时间：2026-04-27 17:12:03。既往3年前发现血压升高，收缩压约130mmHg左右。",
                "source_start": 20,
                "confidence": 0.68,
            }],
            "diagnoses": [],
        }

        facts = build_standardized_facts("既往3年前发现血压升高，收缩压约130mmHg左右", raw, pdf_path="case.pdf")
        bp_facts = facts["blood_pressures"]

        self.assertEqual(bp_facts, [])

    def test_diagnosis_status_and_type_are_preserved(self):
        raw = {
            "blood_pressure_records": [],
            "diagnoses": [
                {
                    "type": "病情及诊疗情况",
                    "content": "目前考虑高血压",
                    "certainty": "suspected",
                    "event_type": "consultation_request",
                    "date_time": "2026-05-21 13:01:11",
                    "department": "心内科",
                    "evidence": "患儿目前考虑高血压，行高血压眼底筛查。",
                },
                {
                    "type": "出院诊断",
                    "content": "原发性高血压",
                    "date_time": "2026-05-22",
                    "department": "心内科",
                },
                {
                    "type": "既往史",
                    "content": "高血压病史3年",
                    "department": "心内科",
                },
            ],
        }
        facts = build_standardized_facts("2026-05-21 13:01 申请会诊", raw, pdf_path="case.pdf")
        by_name = {item["normalized_diagnosis"]: item for item in facts["diagnosis_facts"]}

        self.assertEqual(by_name["高血压"]["diagnosis_status"], "suspected")
        self.assertEqual(by_name["高血压"]["diagnosis_type"], "pre_consultation_diagnosis")
        self.assertEqual(by_name["原发性高血压"]["diagnosis_status"], "confirmed")
        self.assertEqual(by_name["原发性高血压"]["diagnosis_type"], "discharge_diagnosis")
        self.assertEqual(by_name["高血压病史3年"]["diagnosis_status"], "history")

    def test_mysql_writes_v5_fact_tables(self):
        client = MySQLClient.__new__(MySQLClient)
        client.cursor = RecordingCursor()
        client.conn = type("DummyConn", (), {"commit": lambda self: None})()

        raw = {
            "gender": "男",
            "age": "10岁",
            "masked_name": "张*",
            "masked_identifier": "12****78",
            "visit_internal_id": "V-TEST",
            "source_documents": [{
                "source_document_id": "SRC-TEST",
                "file_name": "case.pdf",
                "pdf_path": "case.pdf",
                "document_type": "pdf",
                "raw_text_hash": "abc",
            }],
            "medical_events": [{
                "event_id": "E-TEST",
                "event_type": "progress_note",
                "event_title": "病程记录",
                "event_start_time": "2026-05-21 08:30:00",
                "time_precision": "minute",
                "source_document_id": "SRC-TEST",
                "raw_text": "BP140/90mmHg",
                "confidence": 0.9,
            }],
            "blood_pressures": [{
                "bp_id": "BP-TEST",
                "event_id": "E-TEST",
                "systolic": "140",
                "diastolic": "90",
                "measurement_time": "2026-05-21 08:30:00",
                "time_precision": "minute",
                "source_document_id": "SRC-TEST",
                "source_text": "BP140/90mmHg",
                "confidence": 0.96,
            }],
            "diagnosis_facts": [{
                "diagnosis_id": "DX-TEST",
                "event_id": "E-TEST",
                "raw_diagnosis": "考虑高血压",
                "normalized_diagnosis": "高血压",
                "diagnosis_status": "suspected",
                "diagnosis_type": "pre_consultation_diagnosis",
                "diagnosis_time": "2026-05-21 08:30:00",
                "evidence_text": "考虑高血压",
                "confidence": 0.9,
            }],
            "normalized_terms": [],
        }
        attach_fact_identifiers(raw, "P-TEST", "V-TEST")
        client._replace_v5_fact_tables("P-TEST", raw, {"file_name": "case.pdf"})

        sql_text = "\n".join(sql for sql, _ in client.cursor.calls)
        self.assertIn("INSERT INTO source_document", sql_text)
        self.assertIn("INSERT INTO medical_event", sql_text)
        self.assertIn("INSERT INTO blood_pressure", sql_text)
        self.assertIn("INSERT INTO `diagnosis`", sql_text)

    def test_mysql_v5_fact_writes_are_idempotent_for_duplicate_ids(self):
        client = MySQLClient.__new__(MySQLClient)
        client.cursor = RecordingCursor()
        client.conn = type("DummyConn", (), {"commit": lambda self: None})()

        raw = {
            "visit_internal_id": "V-DUP",
            "source_documents": [{
                "source_document_id": "SRC-DUP",
                "file_name": "dup.pdf",
                "document_type": "pdf",
            }],
            "medical_events": [
                {
                    "event_id": "E-DUP",
                    "event_type": "progress_note",
                    "event_title": "病程记录",
                    "source_document_id": "SRC-DUP",
                },
                {
                    "event_id": "E-DUP",
                    "event_type": "progress_note",
                    "event_title": "病程记录复制",
                    "source_document_id": "SRC-DUP",
                },
            ],
            "blood_pressures": [{
                "bp_id": "BP-DUP",
                "event_id": "E-DUP",
                "systolic": "140",
                "diastolic": "90",
            }],
            "diagnosis_facts": [{
                "diagnosis_id": "DX-DUP",
                "event_id": "E-DUP",
                "normalized_diagnosis": "高血压",
            }],
        }

        client._replace_v5_fact_tables("P-DUP", raw, {"file_name": "dup.pdf"})
        sql_text = "\n".join(sql for sql, _ in client.cursor.calls)

        self.assertGreaterEqual(sql_text.count("INSERT INTO medical_event"), 2)
        self.assertIn("ON DUPLICATE KEY UPDATE", sql_text)


if __name__ == "__main__":
    unittest.main()
