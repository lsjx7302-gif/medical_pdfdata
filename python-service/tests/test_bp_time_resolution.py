import unittest

from core.extraction.blood_pressure import extract_blood_pressure_records
from core.reporting.bp_rows import result_to_bp_rows


class BloodPressureTimeResolutionTests(unittest.TestCase):
    def test_history_relative_days_use_record_date_as_anchor(self):
        text = (
            "2026-05-21 10:30 入院记录\n"
            "现病史：患者6天前发现血压升高，血压160/100mmHg。"
        )
        records = extract_blood_pressure_records(text)
        target = records[0]

        self.assertEqual(target["date_time"], "2026-05-15")
        self.assertEqual(target["record_time"], "2026-05-21 10:30:00")
        self.assertEqual(target["time_source"], "relative_time_in_history")
        self.assertEqual(target["time_precision"], "day")
        self.assertEqual(target["relative_time"], "6天前")

    def test_history_today_infers_day_not_record_clock(self):
        text = (
            "2026-05-21 10:30 入院记录\n"
            "现病史：患者今日头晕，测血压160/100mmHg，遂来我院就诊。"
        )
        records = extract_blood_pressure_records(text)
        target = records[0]

        self.assertEqual(target["date_time"], "2026-05-21")
        self.assertEqual(target["record_time"], "2026-05-21 10:30:00")
        self.assertEqual(target["time_source"], "relative_time_in_history")
        self.assertEqual(target["time_precision"], "day")
        self.assertNotEqual(target["date_time"], "2026-05-21 10:30:00")

    def test_dynamic_copy_with_an_explicit_date_wins_the_dedupe(self):
        """同一份动态血压报告出现多次时，保留带明确日期的那份副本。"""
        text = (
            "2026-05-11 入院记录\n"
            "现病史：就诊于当地医院，24小时动态血压示血压平均值141/77mmHg。\n"
            "5. 实验室及器械检查：(2026-05-04 赞皇县中医院) 肾功能未见异常，"
            "24小时动态血压示血压平均值141/77mmHg。"
        )
        targets = [
            record for record in extract_blood_pressure_records(text)
            if (record["blood_pressure"]["systolic"],
                record["blood_pressure"]["diastolic"]) == ("141", "77")
        ]

        self.assertEqual(len(targets), 1)
        self.assertEqual(targets[0]["date_time"], "2026-05-04")
        self.assertEqual(targets[0]["time_source"], "dynamic_bp_explicit_nearby_time")

    def test_same_bp_at_different_times_is_not_collapsed(self):
        # 用报表范围内的类型验证去重键：同样的数值、不同的时间不能合并。
        raw = {
            "blood_pressure_records": [
                {
                    "date_time": "2026-05-21 08:00:00",
                    "time_source": "动态血压",
                    "section": "动态血压",
                    "measurement_type": "全天血压平均值",
                    "review_status": "已确认",
                    "blood_pressure": {"systolic": "140", "diastolic": "90"},
                    "source_text": "08:00 BP140/90mmHg",
                },
                {
                    "date_time": "2026-05-21 12:00:00",
                    "time_source": "动态血压",
                    "section": "动态血压",
                    "measurement_type": "全天血压平均值",
                    "review_status": "已确认",
                    "blood_pressure": {"systolic": "140", "diastolic": "90"},
                    "source_text": "12:00 BP140/90mmHg",
                },
            ],
            "diagnoses": [],
        }
        rows = result_to_bp_rows({"file_name": "case.pdf", "raw": raw})

        self.assertEqual(len(rows), 2)
        self.assertEqual(
            {row["具体日期时间"] for row in rows},
            {"2026-05-21 08:00:00", "2026-05-21 12:00:00"},
        )

    def test_dynamic_bp_ocr_missing_slash_is_repaired_conservatively(self):
        text = (
            "\u5b8c\u558424\u5c0f\u65f6\u52a8\u6001\u8840\u538b\u76d1\u6d4b\uff1a"
            "24\u5c0f\u65f6\uff1a\u6536\u7f29\u538b\u548c\u8212\u5f20\u538b\u5747\u503c 151 654 "
            "\u767d\u5929\u6e05\u9192\u65f6\u6bb5\uff1a\u6536\u7f29\u538b\u548c\u8212\u5f20\u538b\u5747\u503c117/65mmHg\uff1b"
            "\u591c\u95f4\u7761\u7720\u65f6\u6bb5\u6536\u7f29\u538b\u548c\u8212\u5f20\u538b\u5747\u503c105/58\u3002"
        )
        records = extract_blood_pressure_records(text)
        pairs = {
            (item["blood_pressure"]["systolic"], item["blood_pressure"]["diastolic"])
            for item in records
        }

        self.assertIn(("115", "64"), pairs)
        self.assertNotIn(("151", "65"), pairs)
        repaired = next(
            item for item in records
            if item["blood_pressure"]["systolic"] == "115"
        )
        self.assertEqual(repaired["time_source"], "dynamic_bp_time_unknown")
        self.assertEqual(repaired["review_status"], "OCR修正待复核")

    def test_dynamic_bp_uses_progress_note_header_over_completion_time(self):
        """动态血压落在病程记录里时，取该病程记录抬头日期，不取会诊完成时间。"""
        text = (
            "2026-05-01 11:25 入院记录\n"
            "记录日期：2026-05-01 11:25\n"
            "入院情况：患儿发现血压升高。\n"
            "完成时间：2026-05-03 15:34:11 会诊医师：主治医师鲍玉星\n"
            "病程记录\n"
            "2026-05-03 09:57 “ 主任医师查房记录李博副主任医师查房记录：患儿无发热。\n"
            "24小时动态血压监测：24小时平均血压127/64mmHg，收缩压昼夜节律减弱。\n"
        )
        target = extract_blood_pressure_records(text)[0]

        self.assertEqual(target["date_time"], "2026-05-03")
        self.assertEqual(target["record_time"], "2026-05-03 09:57:00")
        self.assertEqual(target["time_source"], "dynamic_bp_progress_note_time")
        self.assertEqual(target["measurement_type"], "全天血压平均值")
        self.assertEqual(target["review_status"], "已确认")

    def test_dynamic_bp_record_header_date_is_only_estimated(self):
        """出院记录里的动态血压只能借出院时间推定，不能标成已确认。"""
        text = (
            "2026-05-01 11:25 入院记录\n"
            "记录日期：2026-05-01 11:25\n"
            "2026-05-05 出院记录\n"
            "入院时间：2026-05-01 11:25\n"
            "出院时间：2026-05-05 08:00\n"
            "辅助检查：动态血压：24小时收缩压和舒张压平均值132/64mmHg，"
            "白天清醒时段收缩压和舒张压平均值136/65mmHg，"
            "夜间睡眠时段收缩压和舒张压平均值112/58mmHg。\n"
        )
        records = extract_blood_pressure_records(text)

        self.assertEqual({item["date_time"] for item in records}, {"2026-05-05"})
        self.assertEqual(
            {item["time_source"] for item in records},
            {"dynamic_bp_record_header_time"},
        )
        self.assertEqual({item["review_status"] for item in records}, {"推定时间"})

    def test_completion_time_outside_consult_note_does_not_anchor_dynamic_bp(self):
        text = (
            "2026-05-01 11:25 入院记录\n"
            "记录日期：2026-05-01 11:25\n"
            "完成时间：2026-05-02 15:00 会诊医师：主治医师鲍玉星\n"
            "完善24小时动态血压监测：24小时平均血压127/64mmHg。\n"
        )
        target = extract_blood_pressure_records(text)[0]

        self.assertEqual(target["date_time"], "2026-05-01")
        self.assertEqual(target["time_source"], "dynamic_bp_record_header_time")

    def test_ocr_damaged_progress_note_date_is_repaired_but_needs_review(self):
        text = (
            "2O26-O5-O4 1O:3O “ 主任医师查房记录李博副主任医师查房记录：患儿体温正常。\n"
            "24小时动态血压监测：24小时平均血压127/64mmHg。\n"
        )
        target = extract_blood_pressure_records(text)[0]

        self.assertEqual(target["date_time"], "2026-05-04")
        self.assertEqual(target["time_source"], "dynamic_bp_progress_note_time")
        self.assertEqual(target["review_status"], "OCR修正待复核")

    def test_dynamic_bp_without_any_date_stays_time_unconfirmed(self):
        text = "动态血压监测：24小时平均血压127/64mmHg，收缩压昼夜节律减弱。\n"
        target = extract_blood_pressure_records(text)[0]

        self.assertEqual(target["date_time"], "")
        self.assertEqual(target["time_source"], "dynamic_bp_time_unknown")
        self.assertEqual(target["review_status"], "时间待确认")

    def test_advice_threshold_bp_is_not_extracted(self):
        text = (
            "\u5efa\u8bae\uff1a\u7ee7\u7eed\u76d1\u6d4b\u8840\u538b\uff0c"
            "\u5982\u53cd\u590d\u9ad8\u4e8e122/76mmHg\u5de6\u53f3\uff0c"
            "\u5efa\u8bae\u8f6c\u81f3\u6211\u79d1\u3002"
        )

        self.assertEqual(extract_blood_pressure_records(text), [])

    def test_discharge_target_bp_is_not_extracted(self):
        text = (
            "\u51fa\u9662\u533b\u5631\uff1a\u6bcf\u65e5\u65e9\u4e2d\u665a"
            "\u76d1\u6d4b\u8840\u538b\u3001\u5fc3\u7387\u5e76\u8bb0\u5f55\uff0c"
            "\u76ee\u6807\u8840\u538b124/78mmHg\u3002"
        )

        self.assertEqual(extract_blood_pressure_records(text), [])

    def test_dynamic_bp_values_are_repaired_and_target_bp_is_filtered(self):
        text = (
            "\u5b8c\u558424\u5c0f\u65f6\u52a8\u6001\u8840\u538b\u76d1\u6d4b\uff1a"
            "24\u5c0f\u65f6\uff1a\u6536\u7f29\u538b\u548c\u8212\u5f20\u538b\u5747\u503c 151 654 "
            "\u767d\u5929\u6e05\u9192\u65f6\u6bb5\uff1a\u6536\u7f29\u538b\u548c\u8212\u5f20\u538b\u5747\u503c117/65mmHg\uff1b"
            "\u591c\u95f4\u7761\u7720\u65f6\u6bb5\u6536\u7f29\u538b\u548c\u8212\u5f20\u538b\u5747\u503c105/58\uff1b"
            "\u8d77\u5e8a\u540e\u6e05\u9192\u65f6\u6bb5\uff1a\u6536\u7f29\u538b\u548c\u8212\u5f20\u538b\u5747\u503c114/63mmHg\u3002"
            "\u51fa\u9662\u533b\u5631\uff1a\u76ee\u6807\u8840\u538b124/78mmHg\u3002"
        )
        records = extract_blood_pressure_records(text)
        pairs = {
            (item["blood_pressure"]["systolic"], item["blood_pressure"]["diastolic"])
            for item in records
        }
        types = {
            (item["blood_pressure"]["systolic"], item["blood_pressure"]["diastolic"]): item["measurement_type"]
            for item in records
        }

        self.assertEqual(pairs, {("115", "64"), ("117", "65"), ("105", "58"), ("114", "63")})
        self.assertEqual(types[("115", "64")], "\u5168\u5929\u8840\u538b\u5e73\u5747\u503c")
        self.assertEqual(types[("117", "65")], "\u65e5\u95f4\u8840\u538b\u5e73\u5747\u503c")
        self.assertEqual(types[("105", "58")], "\u591c\u95f4\u8840\u538b\u5e73\u5747\u503c")
        self.assertEqual(types[("114", "63")], "\u8d77\u5e8a\u540e\u6e05\u9192\u8840\u538b\u5e73\u5747\u503c")

    def test_collapsed_admission_bp_ocr_is_bound_to_admission_time(self):
        text = (
            "\u5165\u9662\u65f6\u95f4\uff1a2026\u5e7404\u670824\u65e508\u65f654\u5206\u3002"
            "\u5165\u9662\u60c5\u51b5\uff1a\u67e5\u4f53 BP111174nmHg\uff0c\u795e\u6e05\u3002"
            "\u5efa\u8bae\uff1a\u5982\u53cd\u590d\u9ad8\u4e8e122/76mmHg\u5de6\u53f3\u518d\u8bca\u3002"
        )
        records = extract_blood_pressure_records(text)
        target = next(
            item for item in records
            if item["blood_pressure"]["systolic"] == "111"
        )

        self.assertEqual(target["blood_pressure"]["diastolic"], "74")
        self.assertEqual(target["date_time"], "2026-04-24 08:54:00")
        self.assertEqual(target["time_source"], "\u5165\u9662\u65f6\u95f4")

    def test_systolic_only_history_bp_is_ignored(self):
        text = (
            "\u7533\u8bf7\u65f6\u95f4\uff1a2026-04-27 17:12:03\u3002"
            "\u65e2\u5f803\u5e74\u524d\u5373\u53d1\u73b0\u8840\u538b\u5347\u9ad8\uff0c"
            "\u6536\u7f29\u538b\u7ea6130mmHg\u5de6\u53f3\uff0c\u540e\u672a\u89c4\u5f8b\u76d1\u6d4b\u8840\u538b\u3002"
        )
        records = extract_blood_pressure_records(text)

        self.assertFalse(any(
            item["blood_pressure"].get("systolic") == "130"
            and not item["blood_pressure"].get("diastolic")
            for item in records
        ))

    def test_report_does_not_invent_time_from_context(self):
        raw = {
            "blood_pressure_records": [{
                "date_time": "",
                "time_source": "未识别",
                "time_precision": "unknown",
                "measurement_type": "全天血压平均值",
                "blood_pressure": {"systolic": "118", "diastolic": "70"},
                "context": "2026-05-13 09:20 会诊意见：24小时动态血压均值118/70mmHg",
                "source_text": "24小时动态血压均值118/70mmHg",
            }],
            "diagnoses": [{
                "date_time": "2026-05-13 09:20:00",
                "content": "会诊意见",
            }],
        }
        rows = result_to_bp_rows({"file_name": "case.pdf", "raw": raw})

        self.assertEqual(rows[0]["具体日期时间"], "")
        self.assertEqual(rows[0]["时间精度"], "unknown")


if __name__ == "__main__":
    unittest.main()
