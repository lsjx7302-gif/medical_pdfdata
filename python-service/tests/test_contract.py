import json
import unittest
from pathlib import Path

from api.contract_schema import build_internal_contract
from api.main import app
from api.stateless_service import DEFAULT_CONTRACT_VERSION
from core.knowledge.terminology_decision import CONTRACT_VERSION

SNAPSHOT = (
    Path(__file__).resolve().parents[2]
    / "docs"
    / "contracts"
    / "internal-openapi.json"
)


class ContractTests(unittest.TestCase):
    def test_internal_routes_declare_response_models(self):
        paths = app.openapi()["paths"]
        routes = (
            ("/internal/v1/health", "get"),
            ("/internal/v1/extract", "post"),
            ("/internal/v1/rebuild", "post"),
            ("/internal/v1/terminology/catalog", "get"),
            ("/internal/v1/terminology/decision-plan", "post"),
        )
        for path, method in routes:
            schema = paths[path][method]["responses"]["200"]["content"][
                "application/json"
            ]["schema"]
            self.assertIn("$ref", schema, f"{method.upper()} {path} has no response model")

    def test_snapshot_is_current(self):
        self.assertTrue(SNAPSHOT.is_file(), "missing internal contract snapshot")
        rendered = (
            json.dumps(
                build_internal_contract(app.openapi()),
                ensure_ascii=False,
                indent=2,
                sort_keys=True,
            )
            + "\n"
        )
        self.assertEqual(
            SNAPSHOT.read_text(encoding="utf-8"),
            rendered,
            "contract snapshot is stale; run tools/export_internal_openapi.py",
        )

    def test_extraction_contract_has_java_dto_fields(self):
        schemas = build_internal_contract(app.openapi())["components"]["schemas"]
        properties = schemas["InternalExtractionResponse"]["properties"]
        for field in (
            "contract_version",
            "status",
            "file_name",
            "pdf_path",
            "chunks",
            "patient",
            "patient_id",
            "visit_id",
            "raw",
            "raw_original",
            "raw_text",
            "report_rows",
            "fact_ids",
            "terminology_terms",
            "overlay",
            "warnings",
            "error",
        ):
            self.assertIn(field, properties)

    def test_catalog_contract_shape(self):
        schemas = build_internal_contract(app.openapi())["components"]["schemas"]
        properties = schemas["InternalCatalogResponse"]["properties"]
        for field in (
            "contract_version",
            "version",
            "system_versions",
            "concepts",
            "rules",
        ):
            self.assertIn(field, properties)
        concept_properties = schemas["CatalogConcept"]["properties"]
        for field in (
            "concept_id",
            "term_type",
            "preferred_name",
            "definition_text",
            "concept_codes",
            "descriptions",
        ):
            self.assertIn(field, concept_properties)
        self.assertIn("rule_id", schemas["CatalogRule"]["properties"])

    def test_decision_plan_contract_shape(self):
        schemas = build_internal_contract(app.openapi())["components"]["schemas"]
        self.assertIn("decision", schemas["InternalDecisionPlanResponse"]["properties"])
        for field in (
            "review_id",
            "mapping_id",
            "review_status",
            "reviewer",
            "selected_concept_id",
            "selected_terminology_version",
            "comment_text",
            "mapping_concept_id",
            "mapping_decision",
            "learned",
        ):
            self.assertIn(field, schemas["DecisionPlanDecision"]["properties"])
        self.assertIn("match_key", schemas["DecisionPlanLearned"]["properties"])

    def test_contract_versions_agree(self):
        self.assertEqual(DEFAULT_CONTRACT_VERSION, CONTRACT_VERSION)


if __name__ == "__main__":
    unittest.main()
