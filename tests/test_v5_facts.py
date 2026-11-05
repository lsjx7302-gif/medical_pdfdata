import unittest

from core.knowledge.facts import (
    attach_fact_identifiers,
    build_blood_pressure_facts,
    build_lab_result_facts,
    build_standardized_facts,
)
from core.reporting.bp_rows import result_to_bp_rows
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


class ManualBpCorrectionFactTests(unittest.TestCase):
    def _raw(self):
        return {
            "blood_pressure_records": [{
                "date_time": "2026-05-25",
                "time_precision": "day",
                "time_source": "dynamic_bp_record_header_time",
                "event_type": "progress_note",
                "measurement_type": "全天血压平均值",
                "blood_pressure": {
                    "systolic": "163", "diastolic": "80",
                    "raw": "163/80mmHg",
                },
                "source_text": "24小时动态血压：全天平均163/80mmHg",
                "source_start": 10,
                "confidence": 0.9,
            }]
        }

    def test_correction_is_applied_to_fact_and_original_is_kept(self):
        facts = build_blood_pressure_facts(self._raw(), [], file_name="test.pdf")
        self.assertEqual(len(facts), 1)
        fact = facts[0]
        self.assertEqual(fact["measurement_time"], "2026-05-10")
        self.assertEqual(fact["original_measurement_time"], "2026-05-25")
        self.assertEqual(fact["original_value"], "163/80mmHg")
        self.assertEqual(fact["is_manually_corrected"], 1)
        self.assertTrue(fact["correction_source"].endswith("blood_pressure_corrections.json"))

    def test_uncorrected_fact_keeps_original_columns_empty(self):
        raw = self._raw()
        raw["blood_pressure_records"][0]["blood_pressure"]["systolic"] = "164"
        facts = build_blood_pressure_facts(raw, [], file_name="test.pdf")
        self.assertEqual(facts[0]["is_manually_corrected"], 0)
        self.assertEqual(facts[0]["original_value"], "")
        self.assertIsNone(facts[0]["original_measurement_time"])


class LabFactTimeFallbackTests(unittest.TestCase):
    def _raw(self, text, name="肌酐"):
        return {
            "lab_results": [{
                "name": name,
                "value": "169",
                "unit": "μmol/L",
                "source_start": text.index(name),
                "source_text": f"{name} 169μmol/L",
                "confidence": 0.9,
            }]
        }

    def _event(self, text, title="入院诊断", event_type="admission_record",
               start=None):
        start = text.index(title) if start is None else start
        return [{
            "event_id": "E-TEST",
            "event_type": event_type,
            "event_title": title,
            "event_start_time": "",
            "source_start": start,
            "source_end": len(text),
            "raw_text": text[start:],
            "department": "",
            "page_start": None,
        }]

    def test_lab_time_falls_back_to_labeled_admission_date(self):
        text = "入院时间：2026-05-20\n入院诊断：\n肌酐 169μmol/L"
        facts = build_lab_result_facts(
            self._raw(text), self._event(text), text=text
        )
        self.assertEqual(facts[0]["measurement_time"], "2026-05-20")
        self.assertEqual(facts[0]["time_source"], "医疗事件抬头日期（推定）")

    def test_lab_time_falls_back_to_date_inside_event_text(self):
        text = "2026-05-10 外院\n入院诊断：肌酐 169μmol/L"
        facts = build_lab_result_facts(
            self._raw(text),
            self._event(text, start=0),
            text=text,
        )
        self.assertEqual(facts[0]["measurement_time"], "2026-05-10")
        self.assertEqual(facts[0]["time_source"], "医疗事件内日期")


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

    def _copied_dynamic_bp_raw(self, include_original=True):
        records = []
        if include_original:
            records.append({
                "date_time": "2026-05-04 08:00:00",
                "time_precision": "minute",
                "time_source": "dynamic_bp_explicit_nearby_time",
                "event_type": "progress_note",
                "measurement_type": "全天血压平均值",
                "section": "动态血压",
                "stage": "动态血压",
                "blood_pressure": {"systolic": "141", "diastolic": "77", "raw": "141/77mmHg"},
                "source_text": "全天血压平均值141/77mmHg",
                "context": "动态血压报告：全天血压平均值141/77mmHg",
                "source_start": 10,
                "confidence": 0.95,
            })
        records.append({
            "date_time": "2026-05-05 09:00:00",
            "time_precision": "minute",
            "time_source": "dynamic_bp_progress_note_time",
            "event_type": "progress_note",
            "measurement_type": "全天血压平均值",
            "section": "出院诊断",
            "stage": "",
            "blood_pressure": {"systolic": "141", "diastolic": "77", "raw": "141/77mmHg"},
            "source_text": "全天血压平均值141/77mmHg",
            "context": "出院诊断：动态血压提示全天血压平均值141/77mmHg",
            "source_start": 300,
            "confidence": 0.90,
        })
        return {"blood_pressure_records": records, "diagnoses": []}

    def test_copied_dynamic_bp_is_marked_but_kept_in_facts(self):
        """复述副本：事实层保留并标记，报表层丢弃。两层用同一判据。"""
        raw = self._copied_dynamic_bp_raw()
        facts = build_standardized_facts(
            "动态血压报告 出院诊断", raw, pdf_path="case.pdf"
        )
        bp_facts = facts["blood_pressures"]

        self.assertEqual(len(bp_facts), 2)
        self.assertEqual([item["is_duplicate"] for item in bp_facts], [False, True])
        self.assertTrue(bp_facts[0]["duplicate_group_id"])
        self.assertEqual(
            bp_facts[0]["duplicate_group_id"], bp_facts[1]["duplicate_group_id"]
        )
        # 副本行本身和它的时间都还在，方便追溯。
        self.assertEqual(bp_facts[1]["measurement_time"], "2026-05-05 09:00:00")

        rows = result_to_bp_rows({"file_name": "case.pdf", "raw": raw})
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["血压值"], "141/77mmHg")

    def test_copied_dynamic_bp_without_original_is_not_duplicate(self):
        """只有复述、没有非复述正本时，报表和事实层都保留它。"""
        raw = self._copied_dynamic_bp_raw(include_original=False)
        facts = build_standardized_facts("出院诊断", raw, pdf_path="case.pdf")
        bp_facts = facts["blood_pressures"]

        self.assertEqual(len(bp_facts), 1)
        self.assertFalse(bp_facts[0]["is_duplicate"])
        self.assertEqual(bp_facts[0]["duplicate_group_id"], "")

        rows = result_to_bp_rows({"file_name": "case.pdf", "raw": raw})
        self.assertEqual(len(rows), 1)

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
