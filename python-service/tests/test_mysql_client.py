import unittest
import json
import os
import tempfile
from pathlib import Path
from unittest.mock import patch

from db.mysql_client import (
    MySQLClient,
    normalize_mysql_datetime,
    pick_related_diagnosis,
)
from config.settings import archive_retention_days
from core.reporting.bp_rows import (
    _bp_measurement_site,
    _recover_bp_records_from_diagnoses,
    result_to_bp_rows,
)
from core.reporting.csv_io import write_csv
from core.reporting.diagnosis_rows import result_to_diagnosis_rows
from core.reporting.report import save_readable_reports
from core.extraction.blood_pressure import (
    extract_blood_pressure_records,
    is_reference_blood_pressure,
)
from core.extraction.diagnosis import (
    extract_diagnoses_by_rules,
)
from core.knowledge.facts import build_diagnosis_facts
from core.extraction.time_binding import (
    extract_datetime,
)


class RecordingCursor:
    def __init__(self):
        self.calls = []
        self.lastrowid = 1
        self.rowcount = 0
        self.fetchone_result = None

    def execute(self, sql, params=None):
        self.calls.append((sql, params))

    def fetchone(self):
        return self.fetchone_result

    def fetchall(self):
        return []


class QueueCursor(RecordingCursor):
    def __init__(self, fetchone_results=None, fetchall_result=None):
        super().__init__()
        self.fetchone_results = list(fetchone_results or [])
        self.fetchall_result = fetchall_result or []

    def fetchone(self):
        if self.fetchone_results:
            return self.fetchone_results.pop(0)
        return None

    def fetchall(self):
        return self.fetchall_result


class MySQLDatetimeTests(unittest.TestCase):
    def test_full_text_progress_header_controls_bp_time(self):
        text = (
            "病程记录 姓名：张三 2026-05-02 11:08 主治医师查房记录。"
            "综合心电监护示：血压123-147/49-65mmHg，血氧饱和度95%以上。"
        )
        records = extract_blood_pressure_records(text)
        self.assertEqual(records[0]["date_time"], "2026-05-02 11:08:00")
        self.assertGreaterEqual(records[0]["source_start"], 0)

    def test_rounding_note_is_classified_as_progress_record(self):
        text = (
            "辅助检查：未见异常。2026-05-12 09:17 主治医师查房记录。"
            "多次测量血压波动于145/85mmHg左右，最高可达155/90mmHg。"
        )
        records = extract_blood_pressure_records(text)
        self.assertEqual(len(records), 2)
        self.assertTrue(all(r["date_time"] == "2026-05-12 09:17:00" for r in records))
        self.assertTrue(all(r["section"] == "病程记录" for r in records))
        self.assertTrue(all(r["stage"] == "病程中" for r in records))
        self.assertTrue(all(r["time_source"] == "主治医师查房记录" for r in records))

    def test_progress_note_bp_uses_progress_header_not_embedded_admission_time(self):
        text = (
            "2026-04-29 11:58 首次病程记录。"
            "患儿因血压升高入院。入院时间：2026年05月03日11时34分。"
            "入院情况：查体BP148/73mmHg，四肢血压：左上141/88mmHg。"
        )
        records = extract_blood_pressure_records(text)
        by_value = {
            f"{r['blood_pressure']['systolic']}/{r['blood_pressure']['diastolic']}": r
            for r in records
        }
        self.assertEqual(by_value["148/73"]["date_time"], "2026-04-29 11:58:00")
        self.assertEqual(by_value["148/73"]["time_source"], "首次病程记录")
        self.assertEqual(by_value["148/73"]["section"], "病程记录")
        self.assertEqual(by_value["141/88"]["date_time"], "2026-04-29 11:58:00")

    def test_ocr_datetime_without_space_before_clock_is_supported(self):
        self.assertEqual(
            extract_datetime("2026-05-0208:21 主治医师查房记录"),
            "2026-05-02 08:21:00",
        )
        records = extract_blood_pressure_records(
            "2026-05-0208:21 主治医师查房记录。"
            "病程记录：综合心电监护示血压116/62mmHg。"
        )
        self.assertEqual(records[0]["date_time"], "2026-05-02 08:21:00")

    def test_progress_note_wins_duplicate_bp_time(self):
        raw = {
            "name": "测试患者",
            "blood_pressure_records": [
                {
                    "stage": "来源待确认", "section": "现病史",
                    "date_time": "2026-05-11 09:35:00", "time_source": "最近时间",
                    "measurement_type": "全天血压平均值", "review_status": "来源待确认",
                    "confidence": 0.75, "blood_pressure": {"systolic": "145", "diastolic": "85"},
                    "context": "现病史血压145/85mmHg",
                },
                {
                    "stage": "病程中", "section": "病程记录",
                    "date_time": "2026-05-12 09:17:00", "time_source": "主治医师查房记录",
                    "measurement_type": "全天血压平均值", "review_status": "已确认",
                    "confidence": 0.95, "blood_pressure": {"systolic": "145", "diastolic": "85"},
                    "context": "主治医师查房记录血压145/85mmHg",
                },
            ],
        }
        rows = result_to_bp_rows({"file_name": "patient.pdf", "raw": raw})
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["具体日期时间"], "2026-05-12 09:17:00")
        self.assertEqual(rows[0]["时间来源"], "主治医师查房记录")

    def test_progress_note_wins_even_when_admission_copy_has_newer_time(self):
        raw = {
            "name": "测试患者",
            "blood_pressure_records": [
                {
                    "stage": "入院时", "section": "入院情况",
                    "date_time": "2026-05-03 11:34:00", "time_source": "入院时间",
                    "measurement_type": "全天血压平均值", "review_status": "来源待确认",
                    "confidence": 0.70, "blood_pressure": {"systolic": "148", "diastolic": "73"},
                    "context": "入院情况BP148/73mmHg",
                },
                {
                    "stage": "病程中", "section": "病程记录",
                    "date_time": "2026-04-29 11:58:00", "time_source": "首次病程记录",
                    "measurement_type": "全天血压平均值", "review_status": "已确认",
                    "confidence": 0.95, "blood_pressure": {"systolic": "148", "diastolic": "73"},
                    "context": "首次病程记录BP148/73mmHg",
                },
                {
                    "stage": "病程中", "section": "病程记录",
                    "date_time": "2026-05-03 11:34:00", "time_source": "主治医师查房记录",
                    "measurement_type": "全天血压平均值", "review_status": "来源待确认",
                    "confidence": 0.70, "blood_pressure": {"systolic": "148", "diastolic": "73"},
                    "context": "主治医师查房记录中复制既往病史：入院时间2026年05月03日11时34分，入院情况BP148/73mmHg",
                },
            ],
        }
        rows = result_to_bp_rows({"file_name": "patient.pdf", "raw": raw})
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["具体日期时间"], "2026-04-29 11:58:00")
        self.assertEqual(rows[0]["时间来源"], "首次病程记录")

    def test_narrative_monitoring_range_is_not_reported(self):
        """病程里"波动于"的范围值不属于报表范围。

        范围值现在根本不会进入报表层，时段不借章节时间的行为由抽取层保证，
        见 test_extractor_keeps_narrative_monitoring_range_time_unknown。
        """
        raw = {
            "name": "测试患者",
            "blood_pressure_records": [{
                "stage": "治疗中",
                "section": "辅助检查",
                "date_time": "2026-05-21 11:20:00",
                "time_source": "章节标签/血压前最近时间",
                "measurement_type": "血压范围",
                "review_status": "待复核",
                "confidence": 0.70,
                "blood_pressure": {"systolic": "125-151", "diastolic": "60-80"},
                "context": "入院后监测血压波动于125-151/60-80mmHg。请我科会诊后补充诊断。",
            }],
        }
        rows = result_to_bp_rows({"file_name": "patient.pdf", "raw": raw})
        self.assertEqual(rows, [])

    def test_extractor_keeps_narrative_monitoring_range_time_unknown(self):
        records = extract_blood_pressure_records(
            "2026-05-21 11:20 诊疗经过："
            "入院后监测血压波动于125-151/60-80mmHg。请我科会诊后补充诊断。"
        )
        target = next(
            item for item in records
            if item["blood_pressure"]["systolic"] == "125-151"
        )
        self.assertEqual(target["date_time"], "")
        self.assertEqual(target["time_source"], "relative_time_expression")
        self.assertEqual(target["time_precision"], "period")
        self.assertEqual(target["relative_time"], "入院后")

    def test_full_text_admission_section_ignores_discharge_time(self):
        text = (
            "入院时间：2026年05月01日17时19分\n"
            "出院时间：2026年05月05日10时00分\n"
            "入院情况：查体BP141/80mmHg。"
        )
        records = extract_blood_pressure_records(text)
        self.assertEqual(records[0]["stage"], "入院时")
        self.assertEqual(records[0]["date_time"], "2026-05-01 17:19:00")
        self.assertEqual(records[0]["section"], "入院情况")

    def test_previous_note_advice_does_not_remove_next_note_measurement(self):
        text = (
            "继续监测血压变化。\n"
            "2026-05-02 11:08\n患儿情况稳定，综合心电监护示："
            "血压123-147/49-65mmHg，血氧饱和度95%以上。"
        )
        records = extract_blood_pressure_records(text)
        pairs = [
            (r["blood_pressure"]["systolic"], r["blood_pressure"]["diastolic"])
            for r in records
        ]
        self.assertIn(("123-147", "49-65"), pairs)

    def test_new_clock_after_old_progress_heading_starts_new_note(self):
        text = (
            "2026-05-01 10:40 主任医师查房记录。上一条病程内容。"
            "继续监测血压变化。\n2026-05-02 11:08\n"
            "综合心电监护示血压123-147/49-65mmHg。"
        )
        records = extract_blood_pressure_records(text)
        row = next(
            r for r in records
            if r["blood_pressure"]["systolic"] == "123-147"
        )
        self.assertEqual(row["date_time"], "2026-05-02 11:08:00")
        self.assertEqual(row["section"], "病程记录")

    def test_separate_dynamic_values_are_rebuilt_from_full_text(self):
        text = (
            "2024-05-09 病程记录。24小时动态血压监测："
            "收缩压平均125mmHg，波动于103-168mmHg；"
            "舒张压平均78mmHg，波动于57-113mmHg。"
        )
        records = extract_blood_pressure_records(text)
        pairs = {
            (r["blood_pressure"]["systolic"], r["blood_pressure"]["diastolic"])
            for r in records
        }
        self.assertIn(("125", "78"), pairs)
        self.assertIn(("103-168", "57-113"), pairs)

    def test_recovers_line_break_ocr_loss_in_severe_max_bp(self):
        """诊断叙述里被 OCR 吃掉一位的"血压最高"值仍会被修回来。

        这类"最高值"不在报表范围内（见 test_report_rows_only_keep_dynamic_bp_scope），
        所以这里直接验证修复函数，保证 OCR 修复本身没有被回归掉。
        """
        raw = {
            "blood_pressure_records": [],
            "diagnoses": [{
                "type": "诊断",
                "content": "重度高血压。2023-6-6第4次入院，血压最高170/ 10mmHg",
            }],
        }
        recovered = _recover_bp_records_from_diagnoses(raw)
        self.assertEqual(len(recovered), 1)
        self.assertEqual(recovered[0]["blood_pressure"]["systolic"], "170")
        self.assertEqual(recovered[0]["blood_pressure"]["diastolic"], "110")
        self.assertEqual(recovered[0]["date_time"], "2023-06-06")
        self.assertEqual(recovered[0]["admission_index"], 4)
        self.assertEqual(result_to_bp_rows({"file_name": "patient.pdf", "raw": raw}), [])

    def test_separate_dynamic_systolic_diastolic_values_are_combined(self):
        data = json.loads(
            Path("output/json/test1.json").read_text(encoding="utf-8")
        )
        rows = result_to_bp_rows({"file_name": "test1.pdf", "raw": data["raw"]})
        values = {row["血压值"] for row in rows}
        # 分开写的收缩压/舒张压均值合成后的 125/78 进报表，"波动于"的范围值
        # （抽取层结果）和医院建议值都不进。
        self.assertIn("125/78mmHg", values)
        self.assertNotIn("103-168/57-113mmHg", values)
        self.assertNotIn("140/90mmHg", values)
        dynamic_rows = [row for row in rows if row["血压值"] == "125/78mmHg"]
        self.assertTrue(all(row["具体日期时间"] == "2024-05-09" for row in dynamic_rows))
        self.assertTrue(all(row["第几次入院"] == 6 for row in dynamic_rows))

    def test_out_of_scope_range_correction_is_not_reported(self):
        """test1 里那条 143/84-162 的范围（人工订正成 143-162/84-112）已不在报表范围内。"""
        data = json.loads(
            Path("output/json/test1.json").read_text(encoding="utf-8")
        )
        rows = result_to_bp_rows({"file_name": "test1.pdf", "raw": data["raw"]})
        self.assertNotIn("143-162/84-112mmHg", {row["血压值"] for row in rows})

    def test_test1_historical_admission_bp_uses_historical_dates(self):
        """test1 只保留动态血压均值，历史入院时测得的单次血压不再出现。

        历史入院日期绑定本身由抽取层保证，见
        test_extractor_prefers_historical_admission_date_over_current_admission_time。
        """
        data = json.loads(
            Path("output/json/test1.json").read_text(encoding="utf-8")
        )
        rows = result_to_bp_rows({"file_name": "test1.pdf", "raw": data["raw"]})
        by_value = {row["血压值"]: row for row in rows}

        self.assertEqual(set(by_value), {"125/78mmHg"})
        self.assertEqual(by_value["125/78mmHg"]["具体日期时间"], "2024-05-09")
        self.assertEqual(by_value["125/78mmHg"]["第几次入院"], 6)
        self.assertEqual(by_value["125/78mmHg"]["测量类型"], "全天血压平均值")

    def test_extractor_prefers_historical_admission_date_over_current_admission_time(self):
        text = (
            "入院时间：2026-05-20 10:29:00。"
            "患儿主因腹痛2天于2023-6-6第4次入院，测血压160/120mmHg。"
        )
        records = extract_blood_pressure_records(text)
        self.assertEqual(records[0]["date_time"], "2023-06-06")
        self.assertEqual(records[0]["time_source"], "入院段落日期")

    def test_test3_and_test4_keep_their_own_patient_results(self):
        test3_path = Path("output/json/test3.json")
        test4_path = Path("output/json/test4.json")
        if not test3_path.exists() or not test4_path.exists():
            self.skipTest("sample JSON test3/test4 is not available in this workspace")
        test3 = json.loads(
            test3_path.read_text(encoding="utf-8")
        )
        test4 = json.loads(
            test4_path.read_text(encoding="utf-8")
        )
        rows3 = result_to_bp_rows({"file_name": "test3.pdf", "raw": test3["raw"]})
        rows4 = result_to_bp_rows({"file_name": "test4.pdf", "raw": test4["raw"]})
        self.assertEqual(test3["raw"]["masked_name"], "王*国")
        self.assertEqual(test4["raw"]["masked_name"], "卢*齐")
        self.assertNotEqual(
            {row["血压值"] for row in rows3},
            {row["血压值"] for row in rows4},
        )

    def test_test4_reports_only_the_dynamic_averages(self):
        data = json.loads(
            Path("output/json/test4.json").read_text(encoding="utf-8")
        )
        rows = result_to_bp_rows({"file_name": "test4.pdf", "raw": data["raw"]})
        by_value = {row["血压值"]: row for row in rows}
        self.assertEqual(
            set(by_value),
            {"132/64mmHg", "136/65mmHg", "112/58mmHg"},
        )
        self.assertEqual(by_value["132/64mmHg"]["测量类型"], "全天血压平均值")
        self.assertEqual(by_value["136/65mmHg"]["测量类型"], "日间血压平均值")
        self.assertEqual(by_value["112/58mmHg"]["测量类型"], "夜间血压平均值")

    def test_test5_bp_uses_page_progress_header_time(self):
        """test5 只保留动态血压均值；病程页眉时间绑定在抽取层验证。

        见 test_ocr_datetime_without_space_before_clock_is_supported。
        """
        data = json.loads(
            Path("output/json/test5.json").read_text(encoding="utf-8")
        )
        rows = result_to_bp_rows({"file_name": "test5.pdf", "raw": data["raw"]})
        by_value = {row["血压值"]: row for row in rows}
        self.assertEqual(set(by_value), {"127/64mmHg"})
        self.assertEqual(by_value["127/64mmHg"]["测量类型"], "全天血压平均值")
        self.assertEqual(by_value["127/64mmHg"]["具体日期时间"], "2026-05-03")

    def test_test6_reports_no_bp_rows(self):
        """test6 只有单次查体血压和范围值，按新口径一条都不输出。

        入院查体不借出院时间的行为由抽取层保证，见
        test_full_text_admission_section_ignores_discharge_time。
        """
        data = json.loads(
            Path("output/json/test6.json").read_text(encoding="utf-8")
        )
        rows = result_to_bp_rows({"file_name": "test6.pdf", "raw": data["raw"]})
        self.assertEqual(rows, [])

    def test_four_limb_bp_keeps_site_in_raw_records(self):
        data = json.loads(
            Path("output/json/test4.json").read_text(encoding="utf-8")
        )
        raw = data["raw"]
        labelled = {
            (f"{item['blood_pressure']['systolic']}/{item['blood_pressure']['diastolic']}",
             _bp_measurement_site(item))
            for item in raw["blood_pressure_records"]
        }
        self.assertTrue({
            ("141/88", "左上"),
            ("160/70", "左下"),
            ("148/73", "右上"),
            ("165/85", "右下"),
        } <= labelled)
        rows = result_to_bp_rows({"file_name": "test4.pdf", "raw": raw})
        self.assertFalse(any("四肢血压" in row["测量类型"] for row in rows))

    def test_added_record_outside_scope_is_not_reported(self):
        """人工补充的 123-147/49-65 是范围值，不进报表；补充机制本身仍生效。"""
        data = json.loads(
            Path("output/json/test5.json").read_text(encoding="utf-8")
        )
        rows = result_to_bp_rows({"file_name": "test5.pdf", "raw": data["raw"]})
        self.assertNotIn("123-147/49-65mmHg", {row["血压值"] for row in rows})

    def test_admission_bp_uses_admission_time_before_nearby_date(self):
        raw = {
            "blood_pressure_records": [{
                "stage": "入院时",
                "date_time": "2026-04-25",
                "measurement_type": "全天血压平均值",
                "blood_pressure": {"systolic": "111", "diastolic": "74"},
                "context": "入院情况：BP111/74mmHg",
            }],
            "diagnoses": [{
                "type": "入院诊断",
                "date_time": "2026-04-24 08:54:00",
                "content": "头痛待查",
            }],
        }
        rows = result_to_bp_rows({"file_name": "patient.pdf", "raw": raw})
        self.assertEqual(rows[0]["具体日期时间"], "2026-04-25")

    def test_post_transfer_bp_uses_nearest_transfer_time(self):
        raw = {
            "blood_pressure_records": [{
                "stage": "入院后",
                "measurement_type": "全天血压平均值",
                "blood_pressure": {"systolic": "118", "diastolic": "70"},
                "context": "转入心内科。目前情况：BP118/70mmHg",
            }],
            "diagnoses": [
                {
                    "type": "诊断",
                    "date_time": "2026-05-12 10:39:00",
                    "content": "入院时间2026年05月12日10时39分，转入时间2026年05月13日09时20分",
                },
                {
                    "type": "诊断",
                    "content": "转入心内科，目前情况BP118/70mmHg",
                },
            ],
        }
        rows = result_to_bp_rows({"file_name": "patient.pdf", "raw": raw})
        self.assertEqual(rows[0]["具体日期时间"], "")

    def test_admission_section_overrides_misclassified_discharge_time(self):
        raw = {
            "blood_pressure_records": [{
                "stage": "出院时",
                "section": "入院情况",
                "date_time": "2026-06-03 11:30:00",
                "measurement_type": "全天血压平均值",
                "blood_pressure": {"systolic": "127", "diastolic": "90"},
                "context": "入院情况：BP127/90mmHg",
            }],
            "diagnoses": [{
                "type": "入院诊断",
                "date_time": "2026-05-20 10:29:00",
                "content": "慢性心力衰竭急性发作",
            }],
        }
        rows = result_to_bp_rows({"file_name": "patient.pdf", "raw": raw})
        self.assertEqual(rows[0]["具体日期时间"], "2026-06-03 11:30:00")

    def test_bp_does_not_borrow_unrelated_consultation_time(self):
        raw = {
            "blood_pressure_records": [{
                "blood_pressure": {"systolic": "115", "diastolic": "64"},
                "date_time": "",
                "context": "24小时动态血压均值115/64mmHg",
            }],
            "diagnoses": [
                {
                    "content": "营养科会诊申请",
                    "date_time": "2026-04-28 10:46:38",
                },
                {
                    "content": "动态血压均值115/64mmHg",
                    "date_time": "2026-04-28",
                },
            ],
        }
        rows = result_to_bp_rows({"file_name": "unrelated.pdf", "raw": raw})
        self.assertEqual(rows[0]["具体日期时间"], "")

    def test_all_sample_bp_rows_have_a_resolved_time(self):
        for path in Path("output/json").glob("test*.json"):
            data = json.loads(path.read_text(encoding="utf-8"))
            rows = result_to_bp_rows({
                "file_name": f"{path.stem}.pdf",
                "raw": data["raw"],
            })
            for row in rows:
                with self.subTest(file=path.name, bp=row["血压值"]):
                    if row.get("时间精度") in ("period", "unknown") or row["时间来源"] == "未识别":
                        self.assertEqual(row["具体日期时间"], "")
                    else:
                        self.assertTrue(row["具体日期时间"])

    def test_advice_and_target_blood_pressure_are_filtered(self):
        rejected = [
            "建议继续监测血压，如反复高于122/76mmHg进一步检查",
            "会诊意见：监测血压，反复高于122/76mmHg左右建议转科",
            "建议将血压控制在130/80mmHg以下",
            "理想血压120/80mmHg",
            "每日早中晚3次监测血压、心率并记录120/75mmHg",
            "目标血压124/78mmHg",
            "若血压超过130/80mmHg及时复诊",
        ]
        for text in rejected:
            with self.subTest(text=text):
                self.assertTrue(is_reference_blood_pressure(text))
        self.assertFalse(is_reference_blood_pressure("查体BP 136/76mmHg"))

    def test_reviewed_bp_time_and_admission_bindings(self):
        data = json.loads(
            Path("output/json/test.json").read_text(encoding="utf-8")
        )
        rows = result_to_bp_rows({"file_name": "test.pdf", "raw": data["raw"]})
        bindings = {
            row["血压值"]: (row["具体日期时间"], row["第几次入院"])
            for row in rows
        }
        self.assertEqual(set(bindings), {"163/80mmHg", "160/82mmHg"})
        self.assertEqual(bindings["163/80mmHg"], ("2026-05-10", 3))
        self.assertEqual(bindings["160/82mmHg"], ("2026-05-10", 3))
        # 范围值、单次实测值和医院建议值都不在报表范围内。
        self.assertNotIn("125-151/60-80mmHg", bindings)
        self.assertNotIn("136/76mmHg", bindings)
        self.assertNotIn("120/75mmHg", bindings)

    def test_bp_corrections_are_not_limited_to_one_patient_name(self):
        from core.reporting.corrections import _apply_bp_correction

        row = {"血压值": "120/80mmHg", "具体日期时间": "", "第几次入院": ""}
        corrections = {
            "another_patient.pdf": {
                "120/80mmHg": {"具体日期时间": "2026-01-02", "第几次入院": 2}
            }
        }
        corrected = _apply_bp_correction(
            row, "another_patient.json", corrections
        )
        self.assertEqual(corrected["具体日期时间"], "2026-01-02")
        self.assertEqual(corrected["第几次入院"], 2)

    def test_bp_is_not_linked_to_unrelated_first_diagnosis(self):
        self.assertEqual(
            pick_related_diagnosis([{"disease_name": "肺炎"}]),
            ""
        )
        self.assertEqual(
            pick_related_diagnosis([
                {"disease_name": "肺炎"},
                {"disease_name": "原发性高血压"},
            ]),
            "原发性高血压"
        )

    def test_empty_datetime_becomes_sql_null(self):
        for value in ("", " ", None, "未提及", "not-a-date"):
            with self.subTest(value=value):
                self.assertIsNone(normalize_mysql_datetime(value))

    def test_supported_dates_are_canonical(self):
        self.assertEqual(
            normalize_mysql_datetime("2026-07-20"),
            "2026-07-20 00:00:00"
        )
        self.assertEqual(
            normalize_mysql_datetime("2026-07-20 09:30"),
            "2026-07-20 09:30:00"
        )

    def test_indicator_insert_never_passes_empty_datetime(self):
        client = MySQLClient.__new__(MySQLClient)
        client.cursor = RecordingCursor()
        client.insert_indicator(
            patient_id="test",
            blood_pressure_value="120/80 mmHg",
            detection_time="",
            abnormal_level="正常",
            related_diagnosis="",
            trend_timestamp=" ",
            measurement_type="实测",
            time_source="",
            section_name="入院",
            source_text="血压120/80 mmHg",
            confidence=0.9,
            review_status="已通过"
        )
        params = client.cursor.calls[-1][1]
        self.assertIsNone(params[2])
        self.assertIsNone(params[-1])

    def test_mysql_structured_tables_use_prepared_report_rows(self):
        client = MySQLClient.__new__(MySQLClient)
        client.cursor = RecordingCursor()
        client.conn = type("DummyConn", (), {"commit": lambda self: None})()
        structured_json = {
            "file_name": "case.pdf",
            "raw": {
                "gender": "男",
                "age": "10岁",
                "masked_name": "张*",
                "masked_identifier": "12****78",
                "blood_pressure_records": [{
                    "blood_pressure": {"systolic": "999", "diastolic": "1"},
                    "date_time": "1999-01-01",
                }],
                "diagnoses": [],
                "normalized_terms": [],
            },
            "report_rows": {
                "diagnosis": [{
                    "诊断科室": "心内科",
                    "诊断内容": "高血压",
                    "ICD-11编码": "BA00.Z",
                    "ICD-11名称": "原发性高血压，未特指",
                    "具体日期时间": "2026-05-01 09:30:00",
                    "诊断类型": "suspected",
                    "确定性": "suspected",
                    "时间来源": "申请时间",
                    "来源段落": "病情及诊疗情况",
                    "事件类型": "consultation_request",
                    "诊断依据": "患儿目前考虑高血压",
                }],
                "blood_pressure": [{
                    "具体日期时间": "2026-05-01 09:30:00",
                    "测量类型": "患者实测值",
                    "治疗阶段": "治疗前",
                    "时间来源": "主治医师查房记录",
                    "时间精度": "minute",
                    "原始时间表达": "",
                    "时间开始": "",
                    "时间结束": "",
                    "事件类型": "",
                    "事件时间": "",
                    "相对时间": "",
                    "血压值": "120/80mmHg",
                    "收缩压": "120",
                    "舒张压": "80",
                    "来源原文": "BP120/80mmHg",
                    "置信度": 0.95,
                    "复核状态": "已确认",
                }],
            },
        }
        client._replace_structured_from_reports(
            "P-TEST", structured_json["raw"], structured_json
        )
        indicator_calls = [
            params for sql, params in client.cursor.calls
            if "INSERT INTO clinical_indicator" in sql
        ]
        diagnosis_calls = [
            params for sql, params in client.cursor.calls
            if "INSERT INTO diagnosis_info" in sql
        ]
        self.assertEqual(diagnosis_calls[0][2], "BA00.Z")
        self.assertEqual(diagnosis_calls[0][3], "原发性高血压，未特指")
        self.assertEqual(diagnosis_calls[0][6], "suspected")
        self.assertEqual(diagnosis_calls[0][7], "suspected")
        self.assertEqual(diagnosis_calls[0][8], "申请时间")
        self.assertEqual(len(indicator_calls), 1)
        self.assertEqual(indicator_calls[0][1], "120/80mmHg")
        self.assertEqual(indicator_calls[0][2], "2026-05-01 09:30:00")
        self.assertEqual(indicator_calls[0][7], "主治医师查房记录")
        self.assertEqual(indicator_calls[0][8], "minute")

    def test_mysql_structured_tables_write_lab_rows(self):
        client = MySQLClient.__new__(MySQLClient)
        client.cursor = RecordingCursor()
        client.conn = type("DummyConn", (), {"commit": lambda self: None})()
        structured_json = {
            "file_name": "case.pdf",
            "raw": {
                "gender": "", "age": "", "masked_name": "", "masked_identifier": "",
                "diagnoses": [], "normalized_terms": [],
            },
            "report_rows": {
                "diagnosis": [],
                "blood_pressure": [],
                "lab_result": [{
                    "指标名称": "肌酐",
                    "标准概念ID": "LC-LAB-000006",
                    "标准名称": "肌酐",
                    "LOINC编码": "14682-9",
                    "LOINC名称": "Creatinine [Moles/volume] in Serum or Plasma",
                    "原始值": "1694mol/L",
                    "数值": "169",
                    "单位": "μmol/L",
                    "样本类型": "血清",
                    "检测时间": "2026-05-01",
                    "时间精度": "day",
                    "时间来源": "医疗事件时间",
                    "异常标记": "↑",
                    "参考范围": "44-133",
                    "来源片段": "肌酐 169 μmol/L",
                    "事件类型": "progress_note",
                    "所属章节": "病程记录",
                    "置信度": 0.9,
                }],
            },
        }
        client._replace_structured_from_reports(
            "P-TEST", structured_json["raw"], structured_json
        )
        lab_calls = [
            params for sql, params in client.cursor.calls
            if "INSERT INTO lab_info" in sql
        ]
        self.assertEqual(len(lab_calls), 1)
        self.assertEqual(lab_calls[0][1], "肌酐")
        self.assertEqual(lab_calls[0][2], "LC-LAB-000006")
        self.assertEqual(lab_calls[0][5], "169")
        self.assertEqual(lab_calls[0][6], "μmol/L")
        self.assertEqual(lab_calls[0][8], "2026-05-01 00:00:00")
        self.assertEqual(lab_calls[0][17], "14682-9")
        self.assertEqual(
            lab_calls[0][18], "Creatinine [Moles/volume] in Serum or Plasma"
        )

    def test_mysql_lab_rows_fall_back_to_facts_without_report_rows(self):
        client = MySQLClient.__new__(MySQLClient)
        client.cursor = RecordingCursor()
        client.conn = type("DummyConn", (), {"commit": lambda self: None})()
        raw = {
            "gender": "", "age": "", "masked_name": "", "masked_identifier": "",
            "diagnoses": [], "normalized_terms": [],
            "lab_result_facts": [{
                "name": "肌酐",
                "value": "169",
                "raw_value": "169μmol/L",
                "unit": "μmol/L",
                "measurement_time": "2026-05-01",
                "time_precision": "day",
                "time_source": "医疗事件时间",
                "specimen": "血清",
                "confidence": 0.9,
            }],
        }
        structured_json = {"file_name": "case.pdf", "raw": raw, "report_rows": {}}
        client._replace_structured_from_reports("P-TEST", raw, structured_json)
        lab_calls = [
            params for sql, params in client.cursor.calls
            if "INSERT INTO lab_info" in sql
        ]
        self.assertEqual(len(lab_calls), 1)
        self.assertEqual(lab_calls[0][1], "肌酐")
        self.assertEqual(lab_calls[0][5], "169")

    def test_icd11_diagnosis_mapping_is_written_to_mysql(self):
        client = MySQLClient.__new__(MySQLClient)
        client.cursor = RecordingCursor()
        mapping = {
            "source_field": "diagnoses",
            "raw_term": "冠心病",
            "normalized_term": "冠心病",
            "term_type": "disease",
            "selected_concept": {"local_concept_id": "LC-DIS-000003"},
            "confidence": 0.91,
            "decision": "needs_review",
            "terminology_version": "2026.07.1",
            "icd11_lookup": {
                "release_id": "2026-01",
                "linearization": "mms",
            },
            "icd11_selected": {
                "code": "BA5Z",
                "title": "未特指的慢性缺血性心脏病",
                "linearization_uri": "http://id.who.int/icd/release/11/2026-01/mms/1221742343/unspecified",
                "foundation_uri": "http://id.who.int/icd/entity/1221742343",
                "score": 1.0,
            },
            "icd11_candidates": [],
        }
        client.insert_terminology_mappings("P-TEST", [mapping])
        terminology_params = [
            params for sql, params in client.cursor.calls
            if "INSERT INTO terminology_mapping" in sql
        ][0]
        diagnosis_code_params = [
            params for sql, params in client.cursor.calls
            if "INSERT INTO diagnosis_code_mapping" in sql
        ][0]
        self.assertEqual(terminology_params[10], "BA5Z")
        self.assertEqual(terminology_params[11], "未特指的慢性缺血性心脏病")
        self.assertEqual(diagnosis_code_params[5], "BA5Z")
        self.assertEqual(diagnosis_code_params[9], "2026-01")

    def test_noisy_diagnosis_ocr_is_reduced_to_disease_names(self):
        raw = {
            "masked_name": "尚*",
            "masked_identifier": "8****6",
            "diagnoses": [{
                "department": "心内科",
                "date_time": "2026-05-04",
                "content": "6. 胰岛素抵抗胺肢肝 7. 糖耐量受损 *上红7(丨蛋″『_…乙^熹】薯名=!萝翼′f、束′虽`《')7f】 主孛台医师夕」畜壬名:菩翼′6翼_…i〉《谱『譬】 签名日期",
            }],
        }
        rows = result_to_diagnosis_rows({"file_name": "test9.pdf", "raw": raw})
        self.assertEqual(rows[0]["诊断内容"], "胰岛素抵抗、糖耐量受损")
        self.assertNotIn("签名", rows[0]["诊断内容"])
        self.assertNotIn("7f", rows[0]["诊断内容"])

    def test_diagnosis_rows_align_icd11_codes_with_disease_names(self):
        raw = {
            "masked_name": "张*",
            "diagnoses": [{
                "department": "心内科",
                "type": "出院诊断",
                "content": "1.高血压 2.肥胖症 3.脂肪肝",
            }],
            "normalized_terms": [
                {
                    "term_type": "disease",
                    "raw_term": "高血压",
                    "normalized_term": "高血压",
                    "match_key": "高血压",
                    "icd11_selected": {
                        "code": "BA00.Z",
                        "title": "原发性高血压，未特指",
                        "score": 1.0,
                        "matching_terms": [{"label": "高血压"}],
                    },
                },
                {
                    "term_type": "disease",
                    "raw_term": "肥胖症",
                    "normalized_term": "肥胖症",
                    "match_key": "肥胖症",
                    "icd11_selected": {
                        "code": "5B81.Z",
                        "title": "肥胖症、未特指",
                        "score": 1.0,
                    },
                },
            ],
        }
        rows = result_to_diagnosis_rows({"file_name": "case.pdf", "raw": raw})
        row = rows[0]
        parts = row["诊断内容"].split("、")
        codes = dict(zip(parts, row["ICD-11编码"].split("、")))
        titles = dict(zip(parts, row["ICD-11名称"].split("、")))

        self.assertEqual(codes["高血压"], "BA00.Z")
        self.assertEqual(codes["肥胖症"], "5B81.Z")
        self.assertEqual(codes["脂肪肝"], "未匹配")
        self.assertEqual(titles["高血压"], "原发性高血压，未特指")
        # A comma inside an ICD title must not break positional alignment.
        self.assertEqual(titles["肥胖症"], "肥胖症，未特指")
        self.assertEqual(titles["脂肪肝"], "未匹配")

    def test_diagnosis_rows_do_not_publish_low_score_icd11(self):
        raw = {
            "diagnoses": [{
                "department": "心内科",
                "type": "出院诊断",
                "content": "1.高血压 2.脂肪肝",
            }],
            "normalized_terms": [
                {
                    "term_type": "disease",
                    "raw_term": "高血压",
                    "normalized_term": "高血压",
                    "match_key": "高血压",
                    "icd11_selected": {
                        "code": "BA00.Z",
                        "title": "原发性高血压，未特指",
                        "score": 0.95,
                    },
                },
                {
                    "term_type": "disease",
                    "raw_term": "脂肪肝",
                    "normalized_term": "脂肪肝",
                    "match_key": "脂肪肝",
                    "icd11_selected": {
                        "code": "DB92.Z",
                        "title": "肝的其他疾病",
                        "score": 0.55,
                    },
                },
            ],
        }
        rows = result_to_diagnosis_rows({"file_name": "case.pdf", "raw": raw})
        codes = dict(zip(
            rows[0]["诊断内容"].split("、"),
            rows[0]["ICD-11编码"].split("、"),
        ))
        self.assertEqual(codes["高血压"], "BA00.Z")
        self.assertEqual(codes["脂肪肝"], "未匹配")

    def test_icd11_borrowing_skips_etiological_prefixes(self):
        def codes_for(content, terms):
            raw = {
                "diagnoses": [{
                    "department": "心内科",
                    "type": "出院诊断",
                    "content": content,
                }],
                "normalized_terms": [{
                    "term_type": "disease",
                    "raw_term": name,
                    "normalized_term": name,
                    "match_key": name,
                    "icd11_selected": {
                        "code": code,
                        "title": name,
                        "score": 1.0,
                    },
                } for name, code in terms],
            }
            rows = result_to_diagnosis_rows({"file_name": "case.pdf", "raw": raw})
            row = rows[0]
            return dict(zip(
                row["诊断内容"].split("、"),
                row["ICD-11编码"].split("、"),
            ))

        # Grading does not change the disease identity; etiology does.
        self.assertEqual(
            codes_for("1.高血压 2.肾性高血压", [("肾性高血压", "BA01")]),
            {"高血压": "未匹配", "肾性高血压": "BA01"},
        )
        self.assertEqual(
            codes_for("1.高血压", [("高血压 2 级", "BA00.Z")]),
            {"高血压": "BA00.Z"},
        )

    def test_missing_icd11_code_can_be_filled_by_direct_lookup(self):
        class FakeICDClient:
            enabled = True

            def __init__(self):
                self.calls = []

            def search_diagnosis(self, term, limit=5):
                self.calls.append(term)
                if term == "脂肪肝":
                    return {
                        "selected": {
                            "code": "DB92.Z",
                            "title": "非酒精性脂肪性肝病",
                            "score": 1.0,
                        },
                        "candidates": [],
                    }
                return {"selected": None, "candidates": []}

        raw = {
            "diagnoses": [{
                "department": "心内科",
                "type": "出院诊断",
                "content": "1.高血压 2.脂肪肝",
            }],
            "normalized_terms": [{
                "term_type": "disease",
                "raw_term": "高血压",
                "normalized_term": "高血压",
                "match_key": "高血压",
                "icd11_selected": {
                    "code": "BA00.Z",
                    "title": "原发性高血压，未特指",
                    "score": 1.0,
                },
            }],
        }
        client = FakeICDClient()
        rows = result_to_diagnosis_rows(
            {"file_name": "case.pdf", "raw": raw}, icd_client=client
        )
        codes = dict(zip(
            rows[0]["诊断内容"].split("、"),
            rows[0]["ICD-11编码"].split("、"),
        ))
        self.assertEqual(codes["高血压"], "BA00.Z")
        self.assertEqual(codes["脂肪肝"], "DB92.Z")
        self.assertIn("脂肪肝", client.calls)
        self.assertNotIn("高血压", client.calls)

    def test_report_uses_preferred_name_when_raw_fragment_has_no_icd_hit(self):
        class FakeICDClient:
            enabled = True

            def __init__(self):
                self.calls = []

            def search_diagnosis(self, term, limit=5):
                self.calls.append(term)
                if term == "代谢综合征":
                    return {
                        "selected": {
                            "code": "5A44",
                            "title": "胰岛素抵抗综合征",
                            "score": 1.0,
                        },
                        "candidates": [],
                    }
                return {"selected": None, "candidates": []}

        raw = {
            "diagnoses": [{
                "department": "心内科",
                "type": "出院诊断",
                "content": "1.胰岛素抵抗",
            }],
            "normalized_terms": [],
        }
        client = FakeICDClient()
        rows = result_to_diagnosis_rows(
            {"file_name": "case.pdf", "raw": raw}, icd_client=client
        )
        self.assertEqual(rows[0]["ICD-11编码"], "5A44")
        self.assertIn("代谢综合征", client.calls)

    def test_rerun_upgrades_existing_mapping_and_closes_pending_review(self):
        client = MySQLClient.__new__(MySQLClient)
        client.cursor = QueueCursor(
            fetchone_results=[(7, "needs_review"), None]
        )
        client.conn = type("DummyConn", (), {"commit": lambda self: None})()
        mapping = {
            "source_field": "diagnoses",
            "raw_term": "肥胖症",
            "normalized_term": "肥胖症",
            "term_type": "disease",
            "selected_concept": {"local_concept_id": "LC-DIS-000008"},
            "confidence": 0.95,
            "decision": "auto_approved",
            "terminology_version": "2026.07.1",
            "icd11_lookup": {"release_id": "2026-01"},
            "icd11_selected": {
                "code": "5B81.Z",
                "title": "肥胖症，未特指",
                "score": 1.0,
            },
            "icd11_candidates": [],
            "candidates": [],
            "applied_rules": [],
        }
        client.insert_terminology_mappings("P-TEST", [mapping])

        updates = [
            params for sql, params in client.cursor.calls
            if "UPDATE terminology_mapping" in sql and "source_field" in sql
        ]
        self.assertEqual(len(updates), 1)
        self.assertEqual(updates[0][2], "LC-DIS-000008")
        self.assertEqual(updates[0][4], "auto_approved")

        superseded = [
            params for sql, params in client.cursor.calls
            if "UPDATE terminology_review" in sql
            and "status='superseded'" in sql
            and params
            and "已满足自动通过条件" in params[0]
        ]
        self.assertEqual(len(superseded), 1)

    def test_consultation_exam_text_without_disease_is_not_diagnosis(self):
        raw = {
            "diagnoses": [{
                "department": "眼科",
                "type": "会诊意见",
                "content": "敬阅病史。眼部检查：视力右眼1.0，眼压右眼16mmHg，双眼外眼未见异常。",
            }],
        }
        self.assertEqual(result_to_diagnosis_rows({"file_name": "case.pdf", "raw": raw}), [])

    def test_consent_form_is_not_a_diagnosis_row(self):
        raw = {
            "diagnoses": [{
                "department": "心内科",
                "type": "诊断",
                "content": "居光不正主治医师签名日期:2026年05月08日 使用自费、贵重药品、检查和医用耗材告知同意书",
            }],
        }
        self.assertEqual(result_to_diagnosis_rows({"file_name": "case.pdf", "raw": raw}), [])

    def test_critical_illness_notice_after_diagnosis_keeps_diagnosis(self):
        raw = {
            "diagnoses": [{
                "department": "心内科",
                "type": "诊断",
                "content": "高血压主治医师签名日期:2026年05月25日 病危 / 病重通知书 姓名:某患者",
            }],
        }
        rows = result_to_diagnosis_rows({"file_name": "case.pdf", "raw": raw})
        self.assertEqual(rows[0]["诊断内容"], "高血压")

    def test_diagnosis_fragments_are_not_reported(self):
        # Every fragment here reached the diagnosis table while the fallback
        # path only rejected known junk and never required the text to read
        # like a disease name. Drawn from test9.pdf.
        fragments = [
            "鉴别",
            "标准,可",
            "进一步完善相关",
            "进一步查心脏彩超、血管炎五项协助",
            "血压升高原因尚不明确,进一步完善相关",
        ]
        for index, content in enumerate(fragments):
            raw = {"diagnoses": [{"department": "心内科", "type": "诊断", "content": content}]}
            with self.subTest(content=content):
                rows = result_to_diagnosis_rows({"file_name": f"case{index}.pdf", "raw": raw})
                self.assertEqual(rows, [])

    def test_ocr_damaged_diagnosis_names_are_recovered(self):
        # Both correct spellings are in diagnosis_terms; only the OCR damage
        # kept them out. Correcting before matching puts them back on the
        # normal path instead of the fallback.
        raw = {
            "diagnoses": [{
                "department": "内分泌遗传代谢科",
                "type": "出院诊断",
                "content": "1.低钙血疳2.假性甲状旁腺功能减退疳",
            }],
        }
        rows = result_to_diagnosis_rows({"file_name": "case.pdf", "raw": raw})
        self.assertEqual(rows[0]["诊断内容"], "低钙血症、假性甲状旁腺功能减退症")

    def test_fact_layer_flags_noise_without_dropping_rows(self):
        # The fact layer is the archive: it keeps every row and marks the ones
        # that are not disease names, so a query can exclude them.
        raw = {
            "diagnoses": [
                {"content": "鉴别", "department": "心内科", "type": "诊断"},
                {"content": "高血压", "department": "心内科", "type": "出院诊断"},
            ],
        }
        facts = build_diagnosis_facts(raw, [])
        by_name = {fact["normalized_diagnosis"]: fact for fact in facts}
        self.assertEqual(len(facts), 2)
        self.assertEqual(by_name["鉴别"]["is_noise"], 1)
        self.assertEqual(by_name["高血压"]["is_noise"], 0)

    def test_consultation_diagnoses_use_event_time_anchors(self):
        text = (
            "申请科室：心内科\n"
            "邀请会诊科别：眼科\n"
            "申请时间：2026-05-21 13:01:11\n"
            "病情及诊疗情况：患儿肝功能异常6天，目前考虑高血压。\n"
            "申请会诊的理由和目的：行高血压眼底筛查。\n"
            "应诊时间：2026-05-21 16:21:52\n"
            "会诊意见：眼部检查：右眼15mmHg、左眼16mmHg，视盘边界清，未见明显出血及渗出。"
            "印象：双眼屈光不正。\n"
            "完成时间：2026-05-21 16:23:36\n"
        )
        raw = {"diagnoses": extract_diagnoses_by_rules(text)}
        rows = result_to_diagnosis_rows({"file_name": "consult.pdf", "raw": raw})
        by_name = {row["诊断内容"]: row for row in rows}

        self.assertIn("高血压", by_name)
        self.assertEqual(by_name["高血压"]["诊断类型"], "suspected")
        self.assertEqual(by_name["高血压"]["确定性"], "suspected")
        self.assertEqual(by_name["高血压"]["具体日期时间"], "2026-05-21 13:01:11")
        self.assertEqual(by_name["高血压"]["时间来源"], "申请时间")

        self.assertIn("双眼屈光不正", by_name)
        self.assertEqual(by_name["双眼屈光不正"]["诊断类型"], "consultation_diagnosis")
        self.assertEqual(by_name["双眼屈光不正"]["确定性"], "confirmed")
        self.assertEqual(by_name["双眼屈光不正"]["具体日期时间"], "2026-05-21 16:23:36")
        self.assertEqual(by_name["双眼屈光不正"]["时间来源"], "完成时间")

        self.assertNotIn("肝功能异常", by_name)
        self.assertFalse(any("眼压" in row["诊断内容"] for row in rows))

    def test_diagnosis_csv_contains_icd11_columns(self):
        result = {
            "file_name": "case.pdf",
            "status": "success",
            "patient_internal_id": "P-1",
            "visit_id": "V-1",
            "raw": {"masked_name": "张*", "masked_identifier": "12****78"},
            "report_rows": {
                "summary": [{
                    "文件名": "case.pdf",
                    "患者内部编号": "P-1",
                    "本次住院编号": "V-1",
                    "脱敏住院号": "12****78",
                    "脱敏姓名": "张*",
                }],
                "blood_pressure": [],
                "diagnosis": [{
                    "文件名": "case.pdf",
                    "患者内部编号": "P-1",
                    "本次住院编号": "V-1",
                    "脱敏住院号": "12****78",
                    "脱敏姓名": "张*",
                    "诊断科室": "心内科",
                    "诊断内容": "高血压",
                    "ICD-11编码": "BA00.Z",
                    "ICD-11名称": "原发性高血压，未特指",
                    "诊断类型": "confirmed",
                    "确定性": "confirmed",
                    "具体日期时间": "2026-05-01",
                    "来源段落": "出院诊断",
                    "诊断依据": "高血压",
                }],
            },
        }
        with tempfile.TemporaryDirectory() as scratch:
            paths = save_readable_reports(scratch, [result])
            content = Path(paths["diagnosis"]).read_text(encoding="utf-8-sig")
        self.assertIn("ICD-11编码", content)
        self.assertIn("ICD-11名称", content)
        self.assertIn("BA00.Z", content)
        self.assertIn("原发性高血压，未特指", content)

    def test_csv_display_values_are_chinese(self):
        # Write to a scratch dir so the suite leaves no artefacts in the repo.
        with tempfile.TemporaryDirectory() as scratch:
            path = Path(scratch) / "csv_display_values.csv"
            write_csv(path, [{
                "时间来源": "relative_time_expression",
                "时间精度": "period",
                "事件类型": "consultation_completion",
                "诊断类型": "consultation_diagnosis",
                "确定性": "suspected",
            }], ["时间来源", "时间精度", "事件类型", "诊断类型", "确定性"])
            content = path.read_text(encoding="utf-8-sig")
        self.assertIn("相对时间表达", content)
        self.assertIn("时间段", content)
        self.assertIn("会诊完成事件", content)
        self.assertIn("会诊诊断", content)
        self.assertIn("疑似", content)
        self.assertNotIn("relative_time_expression", content)

    def test_csv_drops_fully_empty_columns(self):
        with tempfile.TemporaryDirectory() as scratch:
            path = Path(scratch) / "csv_drops_empty_columns.csv"
            write_csv(path, [
                {"保留字段": "有内容", "空字段": ""},
                {"保留字段": "还有内容", "空字段": " "},
            ], ["保留字段", "空字段"])
            header = path.read_text(encoding="utf-8-sig").splitlines()[0]
        self.assertIn("保留字段", header)
        self.assertNotIn("空字段", header)


class TerminologyReviewPersistenceTests(unittest.TestCase):
    MAPPING_ROW = (34, "2026.07.1", "disease", "高血压2级", "高血压 2 级", "LC-DIS-000001")

    def review_client(self, fetchone_results):
        client = MySQLClient.__new__(MySQLClient)
        client.cursor = QueueCursor(fetchone_results=fetchone_results)
        client.conn = type("Conn", (), {"commit": lambda self: None})()
        return client

    def learned_insert(self, client):
        return [
            params for sql, params in client.cursor.calls
            if "INSERT INTO terminology_learned" in sql
        ][0]

    def test_correction_is_written_to_learned_terms(self):
        client = self.review_client([self.MAPPING_ROW, ("LC-DIS-000002",)])
        client.review_terminology_mapping(
            12, "doctor_001", "corrected",
            selected_concept_id="LC-DIS-000002",
            comment="合并血糖记录后改判",
        )
        params = self.learned_insert(client)
        self.assertEqual(params[0], "高血压 2 级")
        self.assertEqual(params[1], "高血压2级")
        self.assertEqual(params[2], "高血压2级")
        self.assertEqual(params[3], "disease")
        self.assertEqual(params[4], "LC-DIS-000002")
        self.assertEqual(params[5], "human_corrected")
        self.assertEqual(params[6], "2026.07.1")
        self.assertEqual(params[7], "doctor_001")
        self.assertEqual(params[8], 12)
        self.assertEqual(params[9], 34)

    def test_rejection_is_learned_without_a_concept(self):
        client = self.review_client([self.MAPPING_ROW])
        client.review_terminology_mapping(12, "doctor_001", "rejected", comment="不是诊断")
        params = self.learned_insert(client)
        self.assertIsNone(params[4])
        self.assertEqual(params[5], "human_rejected")

    def test_approval_without_selection_keeps_existing_concept(self):
        client = self.review_client([self.MAPPING_ROW])
        client.review_terminology_mapping(12, "doctor_001", "approved")
        params = self.learned_insert(client)
        self.assertEqual(params[4], "LC-DIS-000001")
        self.assertEqual(params[5], "human_approved")

    def test_corrected_requires_a_concept(self):
        client = self.review_client([self.MAPPING_ROW])
        with self.assertRaises(ValueError):
            client.review_terminology_mapping(12, "doctor_001", "corrected")
        self.assertEqual(client.cursor.calls, [])

    def test_rejected_rejects_a_concept(self):
        client = self.review_client([self.MAPPING_ROW])
        with self.assertRaises(ValueError):
            client.review_terminology_mapping(
                12, "doctor_001", "rejected", selected_concept_id="LC-DIS-000001"
            )

    def test_learned_loader_returns_named_rows(self):
        client = MySQLClient.__new__(MySQLClient)
        client.cursor = QueueCursor(fetchall_result=[(
            "高血压 2 级", "高血压2级", "高血压2级", "disease", "LC-DIS-000001",
            "human_approved", "2026.07.1", "doctor_001", 12, 34, "确认",
        )])
        rows = client.list_learned_terminology()
        self.assertEqual(rows[0]["term_type"], "disease")
        self.assertEqual(rows[0]["concept_id"], "LC-DIS-000001")
        self.assertEqual(rows[0]["decision"], "human_approved")
        self.assertEqual(rows[0]["reviewer"], "doctor_001")

    def test_rerun_supersedes_only_reviews_it_no_longer_produces(self):
        client = MySQLClient.__new__(MySQLClient)
        client.cursor = QueueCursor(
            fetchone_results=[None],
            fetchall_result=[
                (7, "disease", "肥胖疙", "2026.07.1"),
                (8, "disease", "肥胖症", "2026.07.1"),
            ],
        )
        mapping = {
            "source_field": "diagnoses",
            "raw_term": "肥胖疙",
            "normalized_term": "肥胖症",
            "term_type": "disease",
            "selected_concept": {},
            "confidence": 0.0,
            "decision": "unmapped",
            "terminology_version": "2026.07.1",
        }

        client.insert_terminology_mappings("P-TEST", [mapping])

        updates = [
            (sql, params) for sql, params in client.cursor.calls
            if "superseded" in sql
        ]
        self.assertEqual(len(updates), 1)
        self.assertEqual(updates[0][1], (7,))


class ArchiveRetentionTests(unittest.TestCase):
    def make_client(self):
        client = MySQLClient.__new__(MySQLClient)
        client.cursor = RecordingCursor()
        client.conn = type("DummyConn", (), {"commit": lambda self: None})()
        client.ensure_visit_exists = lambda visit_id: None
        return client

    def statements(self, client):
        return [sql for sql, _ in client.cursor.calls]

    def test_insert_record_keeps_only_the_latest_snapshot_per_visit(self):
        client = self.make_client()
        archived = client.insert_record(
            "V-1", "full text", {"a": 1}, retention_days=7
        )
        self.assertTrue(archived)
        statements = self.statements(client)
        self.assertIn(
            "DELETE FROM medical_record WHERE visit_id=%s", statements
        )
        self.assertTrue(any("INTERVAL" in sql for sql in statements))
        insert = [call for call in client.cursor.calls
                  if "INSERT INTO medical_record" in call[0]][0]
        self.assertEqual(insert[1][0], "V-1")
        self.assertEqual(insert[1][1], "full text")
        self.assertEqual(json.loads(insert[1][2]), {"a": 1})

    def test_insert_record_keeps_forever_when_retention_is_negative(self):
        client = self.make_client()
        client.insert_record("V-1", "text", {}, retention_days=-1)
        statements = self.statements(client)
        self.assertIn("DELETE FROM medical_record WHERE visit_id=%s", statements)
        self.assertFalse(any("INTERVAL" in sql for sql in statements))

    def test_insert_record_archives_nothing_when_retention_is_zero(self):
        client = self.make_client()
        archived = client.insert_record("V-1", "text", {}, retention_days=0)
        self.assertFalse(archived)
        self.assertEqual(client.cursor.calls, [])

    def test_insert_record_without_retention_still_replaces_same_visit(self):
        client = self.make_client()
        client.insert_record("V-1", "text", {})
        statements = self.statements(client)
        self.assertIn("DELETE FROM medical_record WHERE visit_id=%s", statements)
        self.assertFalse(any("INTERVAL" in sql for sql in statements))

    def test_prune_uses_the_retention_window(self):
        client = self.make_client()
        client.cursor.rowcount = 5
        deleted = client.prune_medical_records(7)
        self.assertEqual(deleted, 5)
        sql, params = client.cursor.calls[-1]
        self.assertIn("created_at < NOW() - INTERVAL %s DAY", sql)
        self.assertEqual(params, (7,))

    def test_prune_with_zero_clears_everything(self):
        client = self.make_client()
        client.cursor.rowcount = 240
        deleted = client.prune_medical_records(0)
        self.assertEqual(deleted, 240)
        self.assertEqual(
            client.cursor.calls[-1], ("DELETE FROM medical_record", None)
        )

    def test_prune_with_negative_retention_is_a_noop(self):
        client = self.make_client()
        deleted = client.prune_medical_records(-1)
        self.assertEqual(deleted, 0)
        self.assertEqual(client.cursor.calls, [])


class ArchiveRetentionSettingTests(unittest.TestCase):
    ENV = "MEDICAL_ARCHIVE_RETENTION_DAYS"

    def test_unset_uses_the_seven_day_default(self):
        with patch.dict(os.environ, {self.ENV: ""}):
            self.assertEqual(archive_retention_days(), 7)

    def test_positive_zero_and_negative_values_are_preserved(self):
        for raw, expected in (("30", 30), ("0", 0), ("-1", -1)):
            with patch.dict(os.environ, {self.ENV: raw}):
                self.assertEqual(archive_retention_days(), expected)

    def test_invalid_value_means_keep_not_delete_sooner(self):
        with patch.dict(os.environ, {self.ENV: "7d"}):
            self.assertIsNone(archive_retention_days())


if __name__ == "__main__":
    unittest.main()
