import json
import re
import unittest
from pathlib import Path

from core.extraction.lab_results import LAB_ITEMS

ROOT = Path(__file__).resolve().parents[1]
CATALOGS = [
    ROOT / "assets" / "terminology" / "concepts.json",
    ROOT / "assets" / "terminology" / "catalog_v1_priority.json",
]
LOINC_VERSION = "2.80"
CODE_RE = re.compile(r"^\d{3,7}-\d$")
ALLOWED_EQUIVALENCE = {"equivalent", "related", "broader", "narrower"}


def _load_lab_concepts():
    concepts = {}
    for path in CATALOGS:
        data = json.loads(path.read_text(encoding="utf-8"))
        for concept in data.get("concepts", []):
            if concept.get("term_type") != "laboratory":
                continue
            concept_id = concept["local_concept_id"]
            existing = concepts.get(concept_id)
            if existing is not None:
                # The same concept can appear in more than one catalog; its
                # LOINC mapping must stay identical.
                assert existing.get("external_mappings") == concept.get("external_mappings"), (
                    f"{concept_id} has conflicting mappings across catalogs"
                )
                continue
            concepts[concept_id] = concept
    return concepts


class LoincMappingTests(unittest.TestCase):
    def setUp(self):
        self.concepts = _load_lab_concepts()

    def test_every_lab_item_has_a_loinc_mapping(self):
        by_name = {c["preferred_name"]: c for c in self.concepts.values()}
        missing = [item["name"] for item in LAB_ITEMS if item["name"] not in by_name]
        self.assertEqual(missing, [])
        for item in LAB_ITEMS:
            mappings = [
                m for m in by_name[item["name"]].get("external_mappings", [])
                if m.get("system") == "LOINC"
            ]
            self.assertTrue(mappings, f"{item['name']} has no LOINC mapping")

    def test_loinc_mapping_shape_and_version(self):
        for concept in self.concepts.values():
            mappings = concept.get("external_mappings", []) or []
            loinc = [m for m in mappings if m.get("system") == "LOINC"]
            self.assertTrue(loinc, f"{concept['preferred_name']} missing LOINC")
            for mapping in loinc:
                self.assertRegex(mapping.get("code", ""), CODE_RE)
                self.assertEqual(mapping.get("version"), LOINC_VERSION)
                self.assertIn(mapping.get("equivalence"), ALLOWED_EQUIVALENCE)
                self.assertTrue(mapping.get("title"), "LOINC title is required")
                self.assertIsInstance(mapping.get("preferred"), bool)
            preferred = [m for m in loinc if m.get("preferred")]
            self.assertEqual(
                len(preferred), 1,
                f"{concept['preferred_name']} must have exactly one preferred LOINC mapping",
            )

    def test_loinc_codes_are_unique_across_concepts(self):
        seen = {}
        for concept in self.concepts.values():
            for mapping in concept.get("external_mappings", []) or []:
                if mapping.get("system") != "LOINC":
                    continue
                code = mapping["code"]
                if code in seen and seen[code] != concept["local_concept_id"]:
                    self.fail(
                        f"LOINC {code} mapped to {seen[code]} and "
                        f"{concept['local_concept_id']}"
                    )
                seen[code] = concept["local_concept_id"]

    def test_known_codes_are_stable(self):
        expected = {
            "肌酐": "14682-9",
            "血红蛋白": "718-7",
            "葡萄糖": "14749-6",
            "糖化血红蛋白": "4548-4",
            "促甲状腺激素": "3016-3",
            "C肽": "1986-9",
        }
        by_name = {c["preferred_name"]: c for c in self.concepts.values()}
        for name, code in expected.items():
            preferred = [
                m for m in by_name[name]["external_mappings"]
                if m.get("preferred")
            ][0]
            self.assertEqual(preferred["code"], code)


if __name__ == "__main__":
    unittest.main()
