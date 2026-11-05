import unittest

from core.extraction.page_map import page_number_for_position, page_ranges
from core.knowledge.facts import build_standardized_facts


class PageMapTests(unittest.TestCase):
    def test_page_ranges_and_positions(self):
        text = "入院记录\n第一页内容\n第二页内容"
        document = {
            "pages": [
                {"page": 1, "text": "入院记录\n第一页内容"},
                {"page": 2, "text": "第二页内容"},
            ]
        }
        ranges = page_ranges(document, text)
        self.assertEqual(page_number_for_position(ranges, 0), 1)
        self.assertEqual(
            page_number_for_position(ranges, text.index("第二页内容")), 2
        )
        self.assertIsNone(page_number_for_position(ranges, 10 ** 6))

    def test_facts_get_page_numbers_from_document(self):
        text = "入院记录\n第一页内容\n第二页内容\n复查肌酐 169μmol/L"
        document = {
            "pages": [
                {"page": 1, "text": "入院记录\n第一页内容"},
                {"page": 2, "text": "第二页内容\n复查肌酐 169μmol/L"},
            ]
        }
        lab_start = text.index("肌酐")
        bp_start = text.index("第二页内容") + 2
        raw = {
            "lab_results": [{
                "name": "肌酐",
                "value": "169",
                "unit": "μmol/L",
                "source_start": lab_start,
                "source_text": "复查肌酐 169μmol/L",
                "confidence": 0.9,
            }],
            "blood_pressure_records": [{
                "date_time": "2026-05-21 08:30:00",
                "time_precision": "minute",
                "time_source": "动态血压",
                "event_type": "progress_note",
                "measurement_type": "全天血压平均值",
                "blood_pressure": {
                    "systolic": "140", "diastolic": "90",
                    "raw": "140/90mmHg",
                },
                "source_text": "动态血压140/90mmHg",
                "context": "2026-05-21 08:30 24小时动态血压平均值140/90mmHg",
                "source_start": bp_start,
                "confidence": 0.96,
            }],
            "diagnoses": [],
            "normalized_terms": [],
        }
        facts = build_standardized_facts(text, raw, document=document)
        self.assertEqual(facts["lab_result_facts"][0]["page_number"], 2)
        self.assertEqual(facts["blood_pressures"][0]["page_number"], 2)
        for event in facts["medical_events"]:
            self.assertIn(event["page_start"], (1, 2))
            self.assertIn(event["page_end"], (1, 2))


if __name__ == "__main__":
    unittest.main()
