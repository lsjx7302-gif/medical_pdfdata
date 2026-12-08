import unittest

from core.extraction.lab_results import extract_lab_results, normalize_lab_unit
from core.reporting.lab_rows import _preferred_loinc, result_to_lab_rows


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
        # Qualitative results have no unit; label the type so the review queue
        # does not ask for a missing unit.
        self.assertEqual(items["尿蛋白"]["unit"], "定性")
        self.assertEqual(items["尿蛋白"]["unit_source"], "定性值")
        self.assertEqual(items["白细胞酯酶"]["unit"], "定性")
        self.assertEqual(items["尿白细胞"]["unit"], "/HP")
        self.assertEqual(items["白细胞酯酶"]["abnormal_flag"], "阳性")

    def test_anion_gap_uses_dictionary_unit(self):
        items = self.by_name("阴离子间隙 22.8")
        self.assertEqual(items["阴离子间隙"]["unit"], "mmol/L")
        self.assertEqual(items["阴离子间隙"]["unit_source"], "默认词表")

    def test_generic_protein_alias_does_not_match_microglobulin(self):
        items = self.by_name("尿 a1 微球蛋白 12.7mg/L")
        self.assertNotIn("尿蛋白", items)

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

    def test_special_lab_items_and_units(self):
        items = self.by_name(
            "谷氨酰转肽酶 109U/L, 碱性磷酸酶 55U/L, 直接胆红素 0.8μmol/L, "
            "肌酸激酶 31U/L; 促甲状腺激素 2.42uIU/ml, 游离甲状腺素 1.21ng/dL; "
            "胰岛素 ( 空腹 )97.21 hU/ml, C 肽 ( 半小时 )19.189ng/ml; "
            "血沉 30mm/h, 同型半胱氨酸 31.02μmol/L, 载脂蛋白B 1.24g/L, "
            "补体C3 1.741g/L"
        )
        self.assertEqual(items["谷氨酰转肽酶"]["unit"], "U/L")
        self.assertEqual(items["促甲状腺激素"]["unit"], "μIU/mL")
        self.assertEqual(items["游离甲状腺素"]["unit"], "ng/dL")
        self.assertEqual(items["胰岛素"]["value"], "97.21")
        self.assertEqual(items["胰岛素"]["unit"], "μU/mL")
        self.assertEqual(items["C肽"]["value"], "19.189")
        self.assertEqual(items["C肽"]["unit"], "ng/mL")
        self.assertEqual(items["血沉"]["unit"], "mm/h")
        self.assertEqual(items["同型半胱氨酸"]["unit"], "μmol/L")
        self.assertEqual(items["载脂蛋白B"]["unit"], "g/L")
        self.assertEqual(items["补体C3"]["value"], "1.741")

    def test_ocr_unit_variants(self):
        items = self.by_name(
            "C 肽 1.54nmol1/L, 游离甲状腺素 1.21ng/d1l, "
            "淋巴细胞百分数 15.1$, 促甲状腺激素 47. ImIU/L"
        )
        self.assertEqual(items["C肽"]["unit"], "nmol/L")
        self.assertEqual(items["游离甲状腺素"]["unit"], "ng/dL")
        self.assertEqual(items["淋巴细胞百分数"]["unit"], "%")
        self.assertEqual(items["促甲状腺激素"]["unit"], "mIU/L")

    def test_arr_ratio_is_not_renin(self):
        items = self.by_name(
            "醛固酮 / 肾素 ( 立位 ) 0.11; 肾素 ( 立位 ) 7.06uIU/ml"
        )
        self.assertEqual(items["肾素"]["value"], "7.06")

    def test_bare_pg_is_rejected_for_hormones(self):
        self.assertNotIn(
            "促肾上腺皮质激素", self.by_name("促肾上腺皮质激素 20.7pg")
        )

    def test_unit_number_normalization_extras(self):
        self.assertEqual(normalize_lab_unit("pg/ml"), "pg/mL")
        self.assertEqual(normalize_lab_unit("uIU/ml"), "μIU/mL")
        self.assertEqual(normalize_lab_unit("nmol1/L"), "nmol/L")
        self.assertEqual(normalize_lab_unit("mm/h"), "mm/h")
        self.assertEqual(normalize_lab_unit("fL"), "fL")
        self.assertEqual(normalize_lab_unit("W%"), "%")
        self.assertEqual(normalize_lab_unit("$"), "%")
        self.assertEqual(normalize_lab_unit("L/L"), "L/L")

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

    def test_missing_unit_falls_back_to_item_dictionary(self):
        items = self.by_name("复查肾功三项 : 肌酐 379 , 尿酸 523")
        self.assertEqual(items["肌酐"]["unit"], "μmol/L")
        self.assertEqual(items["肌酐"]["unit_source"], "默认词表")
        self.assertLessEqual(items["肌酐"]["confidence"], 0.75)

    def test_page_bounded_date_can_exceed_global_lookback(self):
        page_text = (
            "2026-04-27 清河县中医院\n" + "无" * 900 + "\n肌酐 169μmol/L"
        )
        items = extract_lab_results(
            page_text, pages=[{"page": 1, "text": page_text}]
        )
        by_name = {item["name"]: item for item in items}
        self.assertEqual(by_name["肌酐"]["date_time"], "2026-04-27")
        self.assertEqual(by_name["肌酐"]["page_number"], 1)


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
        self.assertEqual(row["LOINC编码"], "14682-9")
        self.assertIn("Creatinine", row["LOINC名称"])

    def test_preferred_loinc_mapping_wins(self):
        concept = {
            "external_mappings": [
                {"system": "LOINC", "code": "2345-7", "preferred": False, "equivalence": "related"},
                {"system": "LOINC", "code": "14749-6", "preferred": True, "equivalence": "equivalent"},
            ]
        }
        self.assertEqual(_preferred_loinc(concept), ("14749-6", ""))


if __name__ == "__main__":
    unittest.main()
