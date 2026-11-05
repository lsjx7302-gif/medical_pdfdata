import unittest

from core.extraction.lab_results import extract_lab_results, normalize_lab_unit
from core.reporting.lab_rows import result_to_lab_rows


class LabExtractionTests(unittest.TestCase):
    def by_name(self, text):
        return {item["name"]: item for item in extract_lab_results(text)}

    def test_blood_panel_values_units_and_specimen(self):
        items = self.by_name(
            "化验血常规 : 白细胞 13. 1#10「9/L, 血红蛋白 102g/L, 血小板 340#10 9/L"
        )
        self.assertEqual(items["白细胞计数"]["value"], "13.1")
        self.assertEqual(items["白细胞计数"]["unit"], "10^9/L")
        self.assertEqual(items["白细胞计数"]["specimen"], "全血")
        self.assertEqual(items["血红蛋白"]["value"], "102")
        self.assertEqual(items["血红蛋白"]["unit"], "g/L")
        self.assertEqual(items["血小板计数"]["value"], "340")

    def test_creatinine_uric_acid_and_urea(self):
        items = self.by_name(
            "复查肾功三项 : 肌酐 169 4mol/L, 尿酸 644 4mol/L , 尿素 25. 65mmol/L"
        )
        self.assertEqual(items["肌酐"]["unit"], "μmol/L")
        self.assertEqual(items["尿酸"]["unit"], "μmol/L")
        self.assertEqual(items["尿素"]["value"], "25.65")
        self.assertEqual(items["肌酐"]["specimen"], "血清")

    def test_urine_qualitative_values(self):
        items = self.by_name("尿常规 : 蛋白 +-, 白细胞 122/HP, 白细胞酯酶 3+")
        self.assertEqual(items["尿蛋白"]["value"], "+-")
        self.assertEqual(items["尿蛋白"]["abnormal_flag"], "弱阳性")
        self.assertEqual(items["尿白细胞"]["value"], "122")
        self.assertEqual(items["尿白细胞"]["unit"], "/HP")
        self.assertEqual(items["白细胞酯酶"]["abnormal_flag"], "阳性")

    def test_qualifier_between_name_and_value(self):
        items = self.by_name("血红蛋白最低 89g/L, 血清铁 5. 72umol/L")
        self.assertEqual(items["血红蛋白"]["value"], "89")
        self.assertEqual(items["血清铁"]["unit"], "μmol/L")

    def test_implausible_ocr_concatenation_is_dropped(self):
        items = self.by_name("血红蛋白 1628g/L, 血小板 305x10 9/L")
        self.assertNotIn("血红蛋白", items)
        self.assertEqual(items["血小板计数"]["unit"], "10^9/L")

    def test_no_value_means_no_lab_item(self):
        self.assertEqual(extract_lab_results("建议复查血常规、肝功能"), [])

    def test_unit_normalization(self):
        self.assertEqual(normalize_lab_unit("mmo1/L"), "mmol/L")
        self.assertEqual(normalize_lab_unit("umol/L"), "μmol/L")
        self.assertEqual(normalize_lab_unit("mg/dl"), "mg/dL")

    def test_panel_date_within_extended_window_is_bound(self):
        text = "2026-04-27 清河县中医院\n高血压五项 : " + "无" * 200 + "\n肌酐 169μmol/L"
        self.assertEqual(self.by_name(text)["肌酐"]["date_time"], "2026-04-27")

    def test_date_beyond_lookback_is_not_bound(self):
        text = "2026-04-27\n" + "无" * 900 + "\n肌酐 169μmol/L"
        self.assertEqual(self.by_name(text)["肌酐"]["date_time"], "")

    def test_date_does_not_cross_new_admission_boundary(self):
        text = (
            "2024-01-01 第 1 次入院。查血常规：白细胞 10x10^9/L。"
            + "无" * 80
            + "第 2 次入院。复查肌酐 100μmol/L"
        )
        self.assertEqual(self.by_name(text)["肌酐"]["date_time"], "")

    def test_date_belongs_to_current_admission_header(self):
        text = "2024-01-01 第 2 次入院。复查肌酐 100μmol/L"
        self.assertEqual(self.by_name(text)["肌酐"]["date_time"], "2024-01-01")


class LabReportRowsTests(unittest.TestCase):
    def test_lab_rows_use_facts_and_standard_concept(self):
        raw = {
            "masked_name": "张*",
            "masked_identifier": "12****78",
            "lab_result_facts": [{
                "name": "肌酐",
                "raw_value": "1694mol/L",
                "value": "169",
                "unit": "μmol/L",
                "specimen": "血清",
                "measurement_time": "2026-05-01",
                "time_precision": "day",
                "time_source": "医疗事件时间",
                "abnormal_flag": "↑",
                "reference_range": "44-133",
                "source_text": "肌酐 169 μmol/L",
                "event_type": "progress_note",
                "section_name": "病程记录",
                "confidence": 0.9,
            }],
            "normalized_terms": [{
                "term_type": "laboratory",
                "raw_term": "肌酐",
                "normalized_term": "肌酐",
                "match_key": "肌酐",
                "selected_concept": {"local_concept_id": "LC-LAB-000006"},
            }],
        }
        rows = result_to_lab_rows({"file_name": "case.pdf", "raw": raw})
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual(row["指标名称"], "肌酐")
        self.assertEqual(row["标准概念ID"], "LC-LAB-000006")
        self.assertEqual(row["数值"], "169")
        self.assertEqual(row["单位"], "μmol/L")
        self.assertEqual(row["异常标记"], "↑")
        self.assertEqual(row["来源片段"], "肌酐 169 μmol/L")


if __name__ == "__main__":
    unittest.main()
