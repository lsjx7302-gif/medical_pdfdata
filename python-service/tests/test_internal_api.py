import os
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from api.main import app


INTERNAL_TOKEN = "test-internal-token"

FAKE_PAYLOAD = {
    "contract_version": 1,
    "status": "success",
    "file_name": "case.pdf",
    "pdf_path": "/tmp/case.pdf",
    "chunks": 1,
    "patient": {"patient_id": "P-TEST"},
    "patient_id": "P-TEST",
    "visit_id": "V-TEST",
    "raw": {"normalized_terms": []},
    "raw_original": {"normalized_terms": []},
    "raw_text": "masked text",
    "report_rows": {
        "summary": [],
        "blood_pressure": [],
        "diagnosis": [],
        "lab_result": [],
    },
    "fact_ids": {},
    "terminology_terms": [],
    "overlay": {
        "applied_change_ids": [],
        "orphan_change_ids": [],
        "revision": 0,
    },
    "warnings": [],
    "error": "",
}


class InternalApiTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)
        self.env = patch.dict(
            os.environ,
            {"MEDICAL_INTERNAL_SERVICE_TOKEN": INTERNAL_TOKEN},
            clear=False,
        )
        self.env.start()
        self.addCleanup(self.env.stop)

    def _headers(self):
        return {"Authorization": f"Bearer {INTERNAL_TOKEN}"}

    def test_health_requires_token(self):
        response = self.client.get("/internal/v1/health")
        self.assertEqual(response.status_code, 401)

    def test_health_with_token(self):
        response = self.client.get(
            "/internal/v1/health", headers=self._headers()
        )
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertTrue(body["stateless"])
        self.assertEqual(body["contract_version"], 1)

    def test_health_does_not_touch_database(self):
        with patch(
            "pymysql.connect", side_effect=AssertionError("DB must not be used")
        ):
            response = self.client.get(
                "/internal/v1/health", headers=self._headers()
            )
        self.assertEqual(response.status_code, 200)

    def test_catalog_requires_token(self):
        response = self.client.get("/internal/v1/terminology/catalog")
        self.assertEqual(response.status_code, 401)

    def test_catalog_returns_concepts_codes_descriptions_and_rules(self):
        response = self.client.get(
            "/internal/v1/terminology/catalog", headers=self._headers()
        )
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["contract_version"], 1)
        self.assertTrue(body["version"])
        self.assertTrue(body["concepts"])
        self.assertTrue(body["rules"])
        concept = next(
            item for item in body["concepts"]
            if item["concept_id"] == "LC-DIS-000001"
        )
        self.assertTrue(concept["descriptions"])
        self.assertTrue(concept["concept_codes"])
        self.assertTrue(
            any(item["description_type"] == "preferred"
                for item in concept["descriptions"])
        )

    def test_extract_requires_token(self):
        response = self.client.post(
            "/internal/v1/extract",
            files={"file": ("case.pdf", b"%PDF-1.4\n% test", "application/pdf")},
        )
        self.assertEqual(response.status_code, 401)

    def test_extract_returns_payload(self):
        with patch("api.internal.extract_payload", return_value=FAKE_PAYLOAD):
            response = self.client.post(
                "/internal/v1/extract",
                files={
                    "file": (
                        "case.pdf",
                        b"%PDF-1.4\n% test",
                        "application/pdf",
                    )
                },
                headers=self._headers(),
            )
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["status"], "success")
        self.assertEqual(body["patient_id"], "P-TEST")
        self.assertIn("report_rows", body)
        self.assertIn("raw_original", body)

    def test_extract_accepts_integer_manual_change_ids(self):
        payload = dict(
            FAKE_PAYLOAD,
            overlay={
                "applied_change_ids": [1, 2],
                "orphan_change_ids": [3],
                "revision": 2,
            },
        )
        with patch("api.internal.extract_payload", return_value=payload):
            response = self.client.post(
                "/internal/v1/extract",
                files={
                    "file": (
                        "case.pdf",
                        b"%PDF-1.4\n% test",
                        "application/pdf",
                    )
                },
                headers=self._headers(),
            )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json()["overlay"]["applied_change_ids"], [1, 2]
        )

    def test_extract_rejects_non_pdf(self):
        response = self.client.post(
            "/internal/v1/extract",
            files={"file": ("case.txt", b"not a pdf", "text/plain")},
            headers=self._headers(),
        )
        self.assertEqual(response.status_code, 400)

    def test_extract_rejects_invalid_learned_terms(self):
        response = self.client.post(
            "/internal/v1/extract",
            files={
                "file": ("case.pdf", b"%PDF-1.4\n% test", "application/pdf")
            },
            data={"learned_terms": "{not-json"},
            headers=self._headers(),
        )
        self.assertEqual(response.status_code, 400)

    def test_rebuild_returns_payload(self):
        with patch("api.internal.rebuild_payload", return_value=FAKE_PAYLOAD):
            response = self.client.post(
                "/internal/v1/rebuild",
                json={"raw": {}, "file_name": "case.pdf"},
                headers=self._headers(),
            )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "success")

    def test_terminology_decision_plan_returns_plan(self):
        response = self.client.post(
            "/internal/v1/terminology/decision-plan",
            json={
                "contract_version": 1,
                "review_id": 12,
                "reviewer": "alice",
                "status": "corrected",
                "selected_concept_id": "LC-DIS-000007",
                "comment": "ok",
                "concept_exists": True,
                "review": {
                    "mapping_id": 34,
                    "status": "pending",
                    "terminology_version": "2026.07.1",
                    "term_type": "disease",
                    "normalized_term": "心力衰竭",
                    "raw_term": "慢性心力衰竭急性发作",
                    "current_concept_id": "LC-DIS-000007",
                },
            },
            headers=self._headers(),
        )
        self.assertEqual(response.status_code, 200)
        decision = response.json()["decision"]
        self.assertEqual(decision["review_status"], "corrected")
        self.assertEqual(decision["mapping_decision"], "human_corrected")
        self.assertTrue(decision["learned"]["match_key"])

    def test_terminology_decision_plan_rejects_invalid_status(self):
        response = self.client.post(
            "/internal/v1/terminology/decision-plan",
            json={
                "review_id": 12,
                "reviewer": "alice",
                "status": "corrected",
                "concept_exists": True,
                "review": {
                    "mapping_id": 34,
                    "status": "pending",
                    "terminology_version": "2026.07.1",
                    "term_type": "disease",
                    "normalized_term": "心力衰竭",
                },
            },
            headers=self._headers(),
        )
        self.assertEqual(response.status_code, 422)

    def test_internal_token_is_separate_from_public_api_key(self):
        with patch.dict(
            os.environ,
            {
                "MEDICAL_API_KEY": "public-key",
                "MEDICAL_INTERNAL_SERVICE_TOKEN": INTERNAL_TOKEN,
            },
            clear=False,
        ):
            internal_with_public_key = self.client.get(
                "/internal/v1/health", headers={"X-API-Key": "public-key"}
            )
            public_with_internal_token = self.client.get(
                "/api/v1/patients",
                headers={"Authorization": f"Bearer {INTERNAL_TOKEN}"},
            )
        self.assertEqual(internal_with_public_key.status_code, 401)
        self.assertEqual(public_with_internal_token.status_code, 401)


if __name__ == "__main__":
    unittest.main()
