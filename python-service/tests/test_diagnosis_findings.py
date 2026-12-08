import unittest

from core.extraction.diagnosis import is_clinical_finding
from core.knowledge.facts import build_diagnosis_facts
from core.reporting.diagnosis_rows import result_to_diagnosis_rows


class DiagnosisFindingTests(unittest.TestCase):
    def test_organ_findings_are_classified(self):
        for text in (
            "肝功能异常",
            "肝功能损伤",
            "肾功能损害",
            "心肌损害",
            "肠道菌群失调",
            "菌群失调",
            "部分小肠积液",
            "结缔组织疾病",
            "急性感染相关性脑病",
        ):
            with self.subTest(text=text):
                self.assertTrue(is_clinical_finding(text))

    def test_specific_diseases_are_not_findings(self):
        for text in (
            "高血压",
            "脂肪肝",
            "心肌炎",
            "肺炎",
            "心力衰竭",
            "肝功能衰竭",
        ):
            with self.subTest(text=text):
                self.assertFalse(is_clinical_finding(text))

    def test_report_rows_keep_specific_diseases_and_drop_findings(self):
        raw = {
            "diagnoses": [{
                "department": "心内科",
                "type": "诊断",
                "content": "脂肪肝、肝功能异常",
            }]
        }
        rows = result_to_diagnosis_rows({"file_name": "case.pdf", "raw": raw})
        self.assertEqual(rows[0]["诊断内容"], "脂肪肝")

        only_finding = {
            "diagnoses": [{
                "department": "心内科",
                "type": "诊断",
                "content": "心肌损害",
            }]
        }
        self.assertEqual(
            result_to_diagnosis_rows({"file_name": "case.pdf", "raw": only_finding}),
            [],
        )

    def test_fact_layer_marks_finding_without_dropping(self):
        raw = {
            "diagnoses": [{
                "department": "心内科",
                "type": "诊断",
                "content": "心肌损害",
            }]
        }
        facts = build_diagnosis_facts(raw, [])
        self.assertEqual(len(facts), 1)
        self.assertEqual(facts[0]["is_finding"], 1)


if __name__ == "__main__":
    unittest.main()
