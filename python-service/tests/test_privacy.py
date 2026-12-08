import unittest
from unittest.mock import patch

from core.extraction.identity import (
    deidentify_medical_text,
    extract_hospital_number,
    make_patient_internal_id,
    make_visit_internal_id,
    mask_hospital_number,
    mask_patient_name,
)
from core.extraction.rules import (
    extract_by_rules,
    extract_from_chunk,
)
from core.reporting.report import result_to_summary_row


class PrivacyTests(unittest.TestCase):
    def test_hospital_number_uses_two_four_stars_two_format(self):
        self.assertEqual(mask_hospital_number("12345678"), "12****78")
        self.assertEqual(mask_hospital_number("12******78"), "12****78")
        self.assertEqual(mask_hospital_number("8****6"), "8****6")
        self.assertEqual(mask_hospital_number("8#seet6"), "8****6")
        self.assertEqual(mask_hospital_number("8+###5"), "8****5")
        self.assertEqual(mask_patient_name("张三"), "张*")
        self.assertEqual(mask_patient_name("董#瑜"), "董*瑜")
        self.assertEqual(mask_patient_name("尚4帆"), "尚*帆")
        self.assertEqual(mask_patient_name("尚*帆"), "尚*帆")

    def test_already_masked_source_name_keeps_first_and_last_character(self):
        data = extract_by_rules(
            "姓名：尚#帆 性别：男 年龄：16岁 住院号：8#seet6"
        )
        self.assertEqual(data["masked_name"], "尚*帆")
        self.assertEqual(data["name"], "尚*帆")

    def test_missing_hospital_number_never_uses_masked_name(self):
        data = extract_by_rules("姓名：曹轩 性别：男 年龄：8月3天")
        self.assertEqual(data["masked_name"], "曹*")
        self.assertEqual(data["masked_identifier"], "未提及")

    def test_name_and_identity_are_removed_before_llm(self):
        text = (
            "姓名：张三 性别：男 住院号：12345678 "
            "身份证号：110101200001011234 手机：13812345678\n"
            "地址：河北省某市某街道\n主诉：头痛"
        )
        safe_text, identifier = deidentify_medical_text(text)
        self.assertEqual(identifier, "12****78")
        self.assertNotIn("张三", safe_text)
        self.assertNotIn("12345678", safe_text)
        self.assertNotIn("110101200001011234", safe_text)
        self.assertNotIn("13812345678", safe_text)
        self.assertNotIn("河北省某市某街道", safe_text)
        self.assertIn("姓名：张*", safe_text)
        self.assertIn("住院号：12****78", safe_text)

    def test_unreliable_ocr_hospital_number_is_removed_not_invented(self):
        safe_text, identifier = deidentify_medical_text("姓名：张三 住院号：8#seet6")
        self.assertEqual(identifier, "8****6")
        self.assertNotIn("8#seet6", safe_text)
        self.assertIn("住院号：8****6", safe_text)

    def test_hospital_number_skips_bad_ocr_candidate(self):
        text = "住院号 :8#stt:t9\n住院号 :8#sept9\n住院号 :8##*##9"
        self.assertEqual(extract_hospital_number(text), "8****9")
        self.assertEqual(extract_by_rules("姓名：卢齐 性别：男 " + text)["masked_identifier"], "8****9")

    def test_structured_name_is_masked_hospital_number(self):
        data = extract_by_rules("姓名：李四 性别：女 年龄：10岁 住院号：87654321\n主诉：发热")
        self.assertEqual(data["name"], "李*")
        self.assertEqual(data["masked_name"], "李*")
        self.assertEqual(data["masked_identifier"], "87****21")
        self.assertRegex(data["patient_internal_id"], r"^P-[0-9A-F]{10}$")

    def test_infant_age_keeps_months_and_days(self):
        data = extract_by_rules("姓名：曹轩 性别：男性 年龄：8 月 3 天 科室：泌尿外科")
        self.assertEqual(data["age"], "8月3天")

    def test_child_age_keeps_years_months_and_days(self):
        data = extract_by_rules("姓名：张三 性别：男 年龄：2岁6月5天")
        self.assertEqual(data["age"], "2岁6月5天")

    def test_patient_and_visit_ids_are_visible_in_report(self):
        patient_id = make_patient_internal_id("12345678")
        visit_id = make_visit_internal_id(patient_id, "case-a.pdf")
        row = result_to_summary_row({
            "file_name": "case-a.pdf", "status": "success",
            "raw": {
                "name": "张*", "masked_name": "张*", "masked_identifier": "12****78",
                "patient_internal_id": patient_id, "visit_internal_id": visit_id,
                "blood_pressure_records": [], "diagnoses": [],
            },
        })
        self.assertEqual(row["患者内部编号"], patient_id)
        self.assertEqual(row["本次住院编号"], visit_id)
        self.assertEqual(row["脱敏住院号"], "12****78")

    def test_llm_receives_only_deidentified_text(self):
        captured = {}

        def fake_ollama(prompt):
            captured["prompt"] = prompt
            return {"response": '{"name":"12****78"}'}

        text = "姓名：张三 住院号：12345678 身份证号：110101200001011234"
        with patch("core.extraction.rules.has_target_fields", return_value=False), patch(
            "core.extraction.rules.ask_siliconflow", side_effect=fake_ollama
        ):
            result = extract_from_chunk(text)
        self.assertNotIn("张三", captured["prompt"])
        self.assertNotIn("12345678", captured["prompt"])
        self.assertNotIn("110101200001011234", captured["prompt"])
        self.assertEqual(result["name"], "张*")


if __name__ == "__main__":
    unittest.main()
