import unittest

from core.knowledge.terminology import TerminologyService, normalize_term, preprocess_medical_term
from core.knowledge.terminology import clean_term_candidate, is_clean_term_candidate, is_plausible_unmapped_term
from core.knowledge.terminology import preferred_name_for_surface


class FakeICDClient:
    def __init__(self, matches):
        self.matches = matches

    def search_diagnosis(self, term, limit=5):
        candidates = self.matches.get(term, [])
        return {
            "source": "WHO ICD-API local",
            "base_url": "http://localhost:8000",
            "release_id": "2026-01",
            "linearization": "mms",
            "language": "zh",
            "query": term,
            "status": "ok",
            "selected": candidates[0] if candidates else None,
            "candidates": candidates[:limit],
            "error": "",
        }


class TerminologyServiceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.service = TerminologyService()

    def test_text_normalization(self):
        self.assertEqual(normalize_term(" 血清 葡萄糖（GLU） "), "血清葡萄糖(glu)")

    def test_conservative_preprocessing_examples(self):
        cases = {
            "Ⅱ型糖尿病": "2型糖尿病",
            "II型糖尿病": "2型糖尿病",
            "２型糖尿病": "2型糖尿病",
            "高 血 压": "高血压",
            "W B C": "WBC",
            "血 糖(GLU)": "血糖(GLU)",
            "mmol／L": "mmol/L",
            "mg·dL-1": "mg/dL",
        }
        for source, expected in cases.items():
            with self.subTest(source=source):
                self.assertEqual(preprocess_medical_term(source)["normalized"], expected)

    def test_protected_qualifiers_are_retained(self):
        qualifiers = [
            "左侧", "右侧", "急性", "慢性", "原发性", "继发性", "有", "无",
            "血清", "血浆", "全血", "空腹", "餐后", "定性", "定量",
            "疑似", "确诊", "排除", "术前", "术后", "上升", "下降"
        ]
        source = " ".join(qualifiers)
        result = preprocess_medical_term(source)
        for qualifier in qualifiers:
            self.assertIn(qualifier, result["normalized"])

    def test_six_level_matching_routes(self):
        level_1 = self.service.map_term("2型糖尿病", "", "disease")
        level_2 = self.service.map_term("Ⅱ型糖尿病", "", "disease")
        level_3 = self.service.map_term("HTN", "血压升高", "disease")
        level_4 = self.service.map_term(
            "空腹血清葡萄糖定量上升", "空腹血清标本 mmol/L", "laboratory"
        )
        self.assertEqual(level_1["selected_concept"]["match_level"], 1)
        self.assertEqual(level_2["selected_concept"]["match_level"], 2)
        self.assertEqual(level_3["selected_concept"]["match_level"], 3)
        self.assertEqual(level_4["selected_concept"]["match_level"], 4)
        self.assertEqual(level_4["decomposition"]["base_term"], "葡萄糖")
        self.assertEqual(level_4["decomposition"]["attributes"]["specimen"], ["血清"])
        # LOINC 2.80 gives the base concept an equivalent mapping, so the
        # decomposed term now clears the external-code gate. The decomposition
        # attributes remain in the result; lab terms are still excluded from
        # the review queue by the extraction pipeline.
        self.assertEqual(level_4["decision"], "auto_approved")
        self.assertEqual(level_4["selected_concept"]["standard_code"], "14749-6")

    def test_fuzzy_match_never_auto_codes(self):
        result = self.service.map_term("冠心疾", "冠脉检查", "disease")
        if result["candidates"]:
            self.assertEqual(result["candidates"][0]["match_level"], 5)
        self.assertNotEqual(result["decision"], "auto_approved")

    def test_semantic_reranker_cannot_invent_concept(self):
        service = TerminologyService(
            semantic_reranker=lambda payload: ["INVENTED-CODE", "LC-DIS-000003"]
        )
        result = service.map_term("冠心疾", "冠脉检查", "disease")
        self.assertEqual(
            result["candidates"][0]["local_concept_id"],
            "LC-DIS-000003"
        )
        self.assertTrue(result["semantic_reranking"]["used"])
        self.assertNotIn(
            "INVENTED-CODE",
            {item["local_concept_id"] for item in result["candidates"]}
        )
        self.assertNotEqual(result["decision"], "auto_approved")

    def test_exact_synonym_auto_approved(self):
        service = TerminologyService(icd_client=FakeICDClient({
            "冠心病": [{
                "system": "ICD-11-MMS",
                "code": "BA5Z",
                "title": "未特指的慢性缺血性心脏病",
                "linearization_uri": "http://id.who.int/icd/release/11/2026-01/mms/1221742343/unspecified",
                "foundation_uri": "http://id.who.int/icd/entity/1221742343",
                "score": 1.0,
            }]
        }))
        result = service.map_term("冠心病", "冠脉造影提示狭窄", "disease")
        self.assertEqual(result["selected_concept"]["local_concept_id"], "LC-DIS-000003")
        self.assertEqual(result["selected_concept"]["standard_code"], "I25.10")
        self.assertEqual(result["decision"], "auto_approved")
        self.assertTrue(result["selected_concept"]["icd11_match_verified"])

    def test_disease_auto_approval_requires_icd11_match(self):
        service = TerminologyService(icd_client=FakeICDClient({}))
        result = service.map_term("冠心病", "冠脉造影提示狭窄", "disease")
        self.assertIsNotNone(result["selected_concept"])
        self.assertEqual(result["decision"], "needs_review")
        self.assertFalse(result["selected_concept"]["icd11_match_verified"])

    def test_low_icd11_score_blocks_auto_approval(self):
        service = TerminologyService(icd_client=FakeICDClient({
            "冠心病": [{
                "system": "ICD-11-MMS",
                "code": "BA5Z",
                "title": "弱匹配",
                "linearization_uri": "http://id.who.int/icd/release/11/2026-01/mms/example",
                "foundation_uri": "http://id.who.int/icd/entity/example",
                "score": 0.80,
            }],
            "冠状动脉粥样硬化性心脏病": [{
                "system": "ICD-11-MMS",
                "code": "BA52.0",
                "title": "更弱的匹配",
                "linearization_uri": "http://id.who.int/icd/release/11/2026-01/mms/example2",
                "foundation_uri": "http://id.who.int/icd/entity/example2",
                "score": 0.70,
            }],
        }))
        result = service.map_term("冠心病", "冠脉造影提示狭窄", "disease")
        self.assertEqual(result["decision"], "needs_review")
        self.assertFalse(result["selected_concept"]["icd11_match_verified"])

    def test_exact_icd11_label_is_accepted_below_score_cutoff(self):
        service = TerminologyService(icd_client=FakeICDClient({
            "冠状动脉粥样硬化性心脏病": [{
                "system": "ICD-11-MMS",
                "code": "BA52.0",
                "title": "冠状动脉粥样硬化",
                "linearization_uri": "http://id.who.int/icd/release/11/2026-01/mms/cad",
                "foundation_uri": "http://id.who.int/icd/entity/cad",
                "score": 0.894,
                "matching_terms": [{
                    "property": "title",
                    "label": "冠状动脉粥样硬化性心脏病",
                    "score": 0.894,
                }],
            }]
        }))
        result = service.map_term(
            "冠状动脉粥样硬化性心脏病", "冠脉造影提示狭窄", "disease"
        )
        self.assertTrue(result["selected_concept"]["icd11_match_verified"])
        self.assertEqual(result["decision"], "auto_approved")

    def test_icd11_lookup_falls_back_to_matched_concept_name(self):
        service = TerminologyService(icd_client=FakeICDClient({
            "高血压病": [{
                "system": "ICD-11-MMS",
                "code": "8D60.Y",
                "title": "弱匹配",
                "linearization_uri": "http://id.who.int/icd/release/11/2026-01/mms/weak",
                "foundation_uri": "http://id.who.int/icd/entity/weak",
                "score": 0.76,
            }],
            "原发性高血压": [{
                "system": "ICD-11-MMS",
                "code": "BA00.Z",
                "title": "原发性高血压，未特指",
                "linearization_uri": "http://id.who.int/icd/release/11/2026-01/mms/strong",
                "foundation_uri": "http://id.who.int/icd/entity/strong",
                "score": 1.0,
            }],
        }))
        result = service.map_term("高血压病", "血压升高，给予降压治疗", "disease")
        self.assertEqual(result["selected_concept"]["local_concept_id"], "LC-DIS-000001")
        self.assertEqual(result["icd11_selected"]["code"], "BA00.Z")
        self.assertTrue(result["selected_concept"]["icd11_match_verified"])
        self.assertEqual(result["decision"], "auto_approved")

    def test_non_disease_auto_approval_does_not_require_icd11(self):
        knowledge_base = {
            "version": "test-1",
            "system_versions": {"LOINC": "2.80"},
            "mapping_rules": [],
            "concepts": [{
                "local_concept_id": "LC-LAB-TEST",
                "term_type": "laboratory",
                "preferred_name": "血糖",
                "definition": "",
                "descriptions": [{
                    "description_id": "LC-LAB-TEST-D001",
                    "term": "血糖",
                    "description_type": "preferred",
                    "language": "zh-CN",
                    "source": "local",
                    "status": "active"
                }],
                "external_mappings": [{
                    "system": "LOINC",
                    "code": "2345-7",
                    "version": "2.80",
                    "equivalence": "equivalent",
                    "preferred": True
                }],
                "context_keywords": ["空腹", "血清", "血糖", "检测"],
                "negative_keywords": []
            }]
        }
        service = TerminologyService(
            knowledge_base=knowledge_base,
            catalog_paths=[],
            icd_client=FakeICDClient({})
        )
        result = service.map_term("血糖", "空腹 血清 血糖 检测", "laboratory")
        self.assertEqual(result["decision"], "auto_approved")
        self.assertFalse(result["selected_concept"]["icd11_match_verified"])

    def test_disease_auto_approval_uses_icd11_as_sole_external_gate(self):
        knowledge_base = {
            "version": "test-1",
            "system_versions": {"ICD-11-MMS": "2026-01"},
            "mapping_rules": [],
            "concepts": [{
                "local_concept_id": "LC-DIS-TEST",
                "term_type": "disease",
                "preferred_name": "测试病",
                "definition": "",
                "descriptions": [{
                    "description_id": "LC-DIS-TEST-D001",
                    "term": "测试病",
                    "description_type": "preferred",
                    "language": "zh-CN",
                    "source": "local",
                    "status": "active"
                }],
                "external_mappings": [],
                "context_keywords": ["测试病", "症状", "检查"],
                "negative_keywords": []
            }]
        }
        service = TerminologyService(
            knowledge_base=knowledge_base,
            catalog_paths=[],
            icd_client=FakeICDClient({
                "测试病": [{
                    "system": "ICD-11-MMS",
                    "code": "5A00",
                    "title": "测试病",
                    "linearization_uri": "http://id.who.int/icd/release/11/2026-01/mms/test",
                    "foundation_uri": "http://id.who.int/icd/entity/test",
                    "score": 1.0,
                }]
            }),
        )
        result = service.map_term("测试病", "测试病 症状 检查", "disease")
        self.assertFalse(result["selected_concept"]["external_codes_verified"])
        self.assertTrue(result["selected_concept"]["icd11_match_verified"])
        self.assertEqual(result["decision"], "auto_approved")

    def test_disease_mapping_is_enriched_with_icd11(self):
        service = TerminologyService(icd_client=FakeICDClient({
            "冠心病": [{
                "system": "ICD-11-MMS",
                "code": "BA5Z",
                "title": "未特指的慢性缺血性心脏病",
                "linearization_uri": "http://id.who.int/icd/release/11/2026-01/mms/1221742343/unspecified",
                "foundation_uri": "http://id.who.int/icd/entity/1221742343",
                "score": 1.0,
            }]
        }))
        result = service.map_term("冠心病", "冠脉造影提示狭窄", "disease")
        self.assertEqual(result["icd11_selected"]["code"], "BA5Z")
        self.assertEqual(result["selected_concept"]["icd11_code"], "BA5Z")
        self.assertIn(
            "ICD-11-MMS",
            {item["system"] for item in result["selected_concept"]["external_mappings"]},
        )

    def test_unmapped_disease_keeps_icd11_candidate_for_review(self):
        service = TerminologyService(icd_client=FakeICDClient({
            "甲状腺炎": [{
                "system": "ICD-11-MMS",
                "code": "5A00",
                "title": "甲状腺疾病候选",
                "linearization_uri": "http://id.who.int/icd/release/11/2026-01/mms/example",
                "foundation_uri": "http://id.who.int/icd/entity/example",
                "score": 0.86,
            }]
        }))
        result = service.map_term("甲状腺炎", "", "disease")
        self.assertEqual(result["decision"], "needs_review")
        self.assertIsNone(result["selected_concept"])
        self.assertEqual(result["icd11_candidates"][0]["code"], "5A00")

    def test_rule_then_mapping(self):
        result = self.service.map_term("诊断为高血压病", "血压160/95mmHg", "disease")
        self.assertEqual(result["selected_concept"]["standard_code"], "I10")
        self.assertIn("disease_remove_diagnostic_prefix", result["applied_rules"])

    def test_aliases_are_distinct_descriptions_of_one_concept(self):
        aliases = ["原发性高血压", "高血压病", "高血压", "HTN", "EH", "血压高"]
        results = [
            self.service.map_term(alias, "血压升高，给予降压治疗", "disease")
            for alias in aliases
        ]
        self.assertEqual(
            {item["selected_concept"]["local_concept_id"] for item in results},
            {"LC-DIS-000001"}
        )
        self.assertEqual(
            len({item["selected_concept"]["matched_description"]["description_id"]
                 for item in results}),
            len(aliases)
        )
        self.assertEqual([item["raw_term"] for item in results], aliases)

    def test_lab_mapping(self):
        result = self.service.map_term("血清血糖", "空腹 7.2 mmol/L", "laboratory")
        self.assertEqual(result["selected_concept"]["standard_code"], "14749-6")
        codes = {
            item["code"] for item in result["selected_concept"]["external_mappings"]
        }
        self.assertIn("2345-7", codes)

    def test_unknown_requires_no_false_mapping(self):
        result = self.service.map_term("罕见未知术语XYZ", "", "disease")
        self.assertEqual(result["decision"], "unmapped")
        self.assertIsNone(result["selected_concept"])

    def test_extraction_keeps_source_and_version(self):
        results = self.service.normalize_extraction({
            "diagnoses": [{"content": "冠心病"}],
            "symptoms": ["胸痛"],
            "lab_results": [{"name": "HbA1c", "value": "7.1", "unit": "%"}]
        })
        self.assertEqual(len(results), 3)
        self.assertEqual(
            {item["source_field"] for item in results},
            {"diagnoses", "symptoms", "lab_results"}
        )
        self.assertTrue(all(item["terminology_version"] == self.service.version for item in results))

    def test_priority_catalog_and_units_coverage(self):
        report = self.service.coverage_report()
        self.assertTrue(report["priority_complete"])
        self.assertGreaterEqual(report["counts"]["unit"], 20)
        priority_ids = {
            *(f"LC-DIS-{index:06d}" for index in range(1, 8)),
            "LC-LAB-000001",
            *(f"LC-LAB-{index:06d}" for index in range(3, 11)),
            *(f"LC-VIT-{index:06d}" for index in range(1, 5)),
        }
        for concept in self.service.concepts:
            if concept["local_concept_id"] in priority_ids:
                self.assertGreaterEqual(len(self.service.concept_descriptions(concept)), 5)

    def test_review_input_cleanup_and_deduplication(self):
        self.assertEqual(clean_term_candidate("1. 高血压"), "高血压")
        self.assertEqual(clean_term_candidate("2、脑梗死"), "脑梗死")
        results = self.service.normalize_extraction({
            "diagnoses": [
                {"content": "1. 高血压；2. 高血压；3. 甲状腺炎"},
                {"content": "治疗经过：给予药物治疗，建议复查"},
                {"content": "1. ��Ѫѹ����"},
                {"content": "患者目前情况稳定，饮食睡眠可，继续观察治疗并定期复查"}
            ]
        })
        self.assertEqual(
            [item["raw_term"] for item in results].count("高血压"),
            1
        )
        self.assertIn("甲状腺炎", [item["raw_term"] for item in results])
        self.assertFalse(any("\ufffd" in item["raw_term"] for item in results))
        self.assertFalse(any("治疗经过" in item["raw_term"] for item in results))

    def test_only_medical_unmapped_terms_are_reviewable(self):
        self.assertTrue(is_plausible_unmapped_term("甲状腺炎", "disease"))
        self.assertFalse(is_plausible_unmapped_term("患者情况稳定", "disease"))
        self.assertFalse(is_plausible_unmapped_term("请继续观察并定期复查", "disease"))

    def test_high_frequency_aliases_resolve_to_preferred_names(self):
        # The report layer uses this to query ICD-11 with a standard name when
        # the raw report fragment was dropped from normalized_terms.
        self.assertEqual(preferred_name_for_surface("肥胖"), "肥胖症")
        self.assertEqual(preferred_name_for_surface("胰岛素抵抗"), "代谢综合征")
        self.assertEqual(preferred_name_for_surface("双眼屈光不正"), "屈光不正")
        self.assertEqual(preferred_name_for_surface("短阵室性心动过速"), "室性心动过速")
        self.assertEqual(preferred_name_for_surface("肾性贫血"), "慢性肾脏病引起的贫血")
        self.assertEqual(preferred_name_for_surface("高血压肾损害"), "高血压性肾病")
        self.assertEqual(preferred_name_for_surface("肾性高血压"), "继发性高血压")
        self.assertEqual(preferred_name_for_surface("高血脂"), "高脂血症")
        self.assertIsNone(preferred_name_for_surface("完全未知的术语XYZ"))

    def test_queue_cleanup_strips_signature_and_lab_fragments(self):
        self.assertEqual(clean_term_candidate("屈光不正主治医师茎」仨名"), "屈光不正")
        self.assertEqual(
            clean_term_candidate("左心室肥厚 ( 向心性重塑 ) 医师简名"),
            "左心室肥厚 ( 向心性重塑 )",
        )
        self.assertEqual(
            clean_term_candidate("高血压 1 级 2 FA ok PZ FA ek"),
            "高血压 1 级",
        )
        self.assertEqual(
            clean_term_candidate("上呼吸道感染转入诊疗计划 : 1. 儿内科护理常规"),
            "上呼吸道感染",
        )
        self.assertEqual(clean_term_candidate("为 1, 肝功能异常"), "肝功能异常")
        self.assertFalse(is_clean_term_candidate("高血压三项 : 未见异常", "disease"))
        self.assertFalse(is_clean_term_candidate("乙肝、丙肝、梅毒、HIV", "disease"))
        self.assertFalse(is_clean_term_candidate("肝功能", "disease"))


if __name__ == "__main__":
    unittest.main()
