import unittest

from core.knowledge.terminology import TerminologyService


class EmptyICDClient:
    def search_diagnosis(self, term, limit=5):
        return {
            "source": "WHO ICD-API local",
            "base_url": "",
            "release_id": "2026-01",
            "linearization": "mms",
            "language": "zh",
            "query": term,
            "status": "ok",
            "selected": None,
            "candidates": [],
            "error": "",
        }


class LearnedTerminologyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.version = TerminologyService(icd_client=EmptyICDClient()).version

    def service(self, **overrides):
        item = {
            "raw_term": "肥胖症",
            "normalized_term": "肥胖症",
            "match_key": "肥胖症",
            "term_type": "disease",
            "concept_id": "LC-DIS-000002",
            "decision": "human_corrected",
            "terminology_version": self.version,
            "reviewer": "doctor_001",
            "source_review_id": 12,
            "source_mapping_id": 34,
            "comment_text": "确认改为 2 型糖尿病",
        }
        item.update(overrides)
        return TerminologyService(
            learned_terms=[item], icd_client=EmptyICDClient()
        )

    def test_human_correction_overrides_normal_matching(self):
        result = self.service().map_term("肥胖症", "", "disease")
        self.assertEqual(result["decision"], "human_corrected")
        self.assertEqual(result["selected_concept"]["local_concept_id"], "LC-DIS-000002")
        self.assertEqual(result["confidence"], 1.0)
        self.assertEqual(result["selected_concept"]["match_method"], "human_learned")
        self.assertEqual(result["learned_from"]["reviewer"], "doctor_001")
        self.assertEqual(result["learned_from"]["source_review_id"], 12)

    def test_learned_term_uses_normalized_key(self):
        result = self.service().map_term("肥 胖 症", "", "disease")
        self.assertEqual(result["decision"], "human_corrected")
        self.assertEqual(result["selected_concept"]["local_concept_id"], "LC-DIS-000002")

    def test_ocr_variant_reuses_learned_conclusion(self):
        """同一个病的 OCR 变体也应命中上次结论，而不是重新排队。"""
        result = self.service().map_term("肥胖疙", "", "disease")

        self.assertEqual(result["normalized_term"], "肥胖症")
        self.assertEqual(result["decision"], "human_corrected")
        self.assertEqual(result["selected_concept"]["local_concept_id"], "LC-DIS-000002")

    def test_human_approval_without_concept_still_leaves_review_queue(self):
        result = self.service(concept_id=None, decision="human_approved").map_term(
            "肥胖症", "", "disease"
        )
        self.assertEqual(result["decision"], "human_approved")
        self.assertIsNone(result["selected_concept"])
        self.assertEqual(result["candidates"], [])

    def test_human_rejection_stays_unmapped_without_asking_again(self):
        result = self.service(
            concept_id=None, decision="human_rejected", comment_text="不是诊断"
        ).map_term("肥胖症", "", "disease")
        self.assertEqual(result["decision"], "human_rejected")
        self.assertIsNone(result["selected_concept"])
        self.assertEqual(result["candidates"], [])

    def test_other_version_is_ignored(self):
        result = self.service(terminology_version="1900.01.0").map_term(
            "肥胖症", "", "disease"
        )
        self.assertNotEqual(result["decision"], "human_corrected")

    def test_other_term_type_is_ignored(self):
        result = self.service().map_term("恶心", "", "symptom")
        self.assertEqual(result["selected_concept"]["local_concept_id"], "LC-SYM-000001")
        self.assertNotIn("learned_from", result)

    def test_unknown_concept_falls_back_to_normal_matching(self):
        result = self.service(concept_id="LC-DIS-999999").map_term(
            "肥胖症", "", "disease"
        )
        self.assertNotEqual(result["decision"], "human_corrected")
        self.assertNotIn("learned_from", result)

    def test_normalize_extraction_applies_learned_result(self):
        results = self.service().normalize_extraction({
            "diagnoses": [{"content": "肥胖症"}],
        })
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["decision"], "human_corrected")
        self.assertEqual(results[0]["selected_concept"]["local_concept_id"], "LC-DIS-000002")
        self.assertEqual(results[0]["source_field"], "diagnoses")

    def test_normalize_extraction_keeps_rejection_for_traceability(self):
        results = self.service(
            concept_id=None, decision="human_rejected"
        ).normalize_extraction({"diagnoses": [{"content": "肥胖症"}]})
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["decision"], "human_rejected")


if __name__ == "__main__":
    unittest.main()
