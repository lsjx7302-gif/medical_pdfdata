import os
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from api.main import app


FAKE_EXTRACT = {
    "status": "success",
    "file_name": "case.pdf",
    "patient_internal_id": "P-TEST",
    "visit_internal_id": "V-TEST",
    "summary": {"文件名": "case.pdf"},
    "report_rows": {
        "summary": [{"文件名": "case.pdf"}],
        "blood_pressure": [],
        "diagnosis": [],
        "lab_result": [],
    },
    "counts": {"blood_pressure_report_rows": 0},
    "db_status": "success",
    "db_error": "",
    "archive_status": "saved",
    "error": "",
}


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def test_health(self):
        response = self.client.get("/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "ok")

    def test_ready_uses_service_status(self):
        with patch(
            "api.main.service.check_ready",
            return_value={
                "status": "ok",
                "database": "ok",
                "icd_api": "ok",
                "error": "",
            },
        ):
            response = self.client.get("/health/ready")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["database"], "ok")

    def test_ready_returns_503_when_database_down(self):
        with patch(
            "api.main.service.check_ready",
            return_value={
                "status": "degraded",
                "database": "unavailable",
                "icd_api": "unknown",
                "error": "connection refused",
            },
        ):
            response = self.client.get("/health/ready")
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()["database"], "unavailable")

    def test_api_key_is_enforced_when_configured(self):
        with patch.dict(os.environ, {"MEDICAL_API_KEY": "secret"}, clear=False):
            with patch(
                "api.main.service.list_patients",
                return_value={"total": 0, "items": []},
            ):
                unauthorized = self.client.get("/api/v1/patients")
                authorized = self.client.get(
                    "/api/v1/patients", headers={"X-API-Key": "secret"}
                )
        self.assertEqual(unauthorized.status_code, 401)
        self.assertEqual(authorized.status_code, 200)

    def test_extract_rejects_non_pdf(self):
        response = self.client.post(
            "/api/v1/extract",
            files={"file": ("case.txt", b"not a pdf", "text/plain")},
            params={"save_db": "false"},
        )
        self.assertEqual(response.status_code, 400)

    def test_extract_defaults_to_no_database_write(self):
        with patch.dict(os.environ, {"MEDICAL_STATELESS": "1"}, clear=False):
            with patch("api.main.service.process_pdf", return_value=FAKE_EXTRACT) as process:
                response = self.client.post(
                    "/api/v1/extract",
                    files={"file": ("case.pdf", b"%PDF-1.4\n% test", "application/pdf")},
                )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(process.call_args.kwargs["save_db"])

    def test_extract_rejects_save_db_in_stateless_mode(self):
        with patch.dict(os.environ, {"MEDICAL_STATELESS": "1"}, clear=False):
            with patch("api.main.service.process_pdf") as process:
                response = self.client.post(
                    "/api/v1/extract",
                    files={"file": ("case.pdf", b"%PDF-1.4\n% test", "application/pdf")},
                    params={"save_db": "true"},
                )
        self.assertEqual(response.status_code, 400)
        self.assertIn("stateless", response.json()["detail"])
        process.assert_not_called()

    def test_extract_allows_save_db_when_stateless_disabled(self):
        with patch.dict(os.environ, {"MEDICAL_STATELESS": "0"}, clear=False):
            with patch("api.main.service.process_pdf", return_value=FAKE_EXTRACT) as process:
                response = self.client.post(
                    "/api/v1/extract",
                    files={"file": ("case.pdf", b"%PDF-1.4\n% test", "application/pdf")},
                    params={"save_db": "true"},
                )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(process.call_args.kwargs["save_db"])

    def test_legacy_query_endpoints_are_marked_deprecated(self):
        paths = self.client.get("/openapi.json").json()["paths"]
        self.assertTrue(paths["/api/v1/patients"]["get"]["deprecated"])
        self.assertTrue(paths["/api/v1/patients/{patient_id}"]["get"]["deprecated"])
        self.assertTrue(paths["/api/v1/visits/{visit_id}"]["get"]["deprecated"])

    def test_extract_returns_report_rows(self):
        with patch("api.main.service.process_pdf", return_value=FAKE_EXTRACT):
            response = self.client.post(
                "/api/v1/extract",
                files={
                    "file": (
                        "case.pdf",
                        b"%PDF-1.4\n% test",
                        "application/pdf",
                    )
                },
                params={"save_db": "false", "include_raw": "false"},
            )
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["status"], "success")
        self.assertEqual(body["patient_internal_id"], "P-TEST")
        self.assertIn("report_rows", body)

    def test_batch_extract(self):
        fake_batch = {
            "total": 2,
            "success": 2,
            "failed": 0,
            "results": [FAKE_EXTRACT, FAKE_EXTRACT],
        }
        with patch("api.main.service.process_batch", return_value=fake_batch):
            response = self.client.post(
                "/api/v1/extract/batch",
                files=[
                    ("files", ("a.pdf", b"%PDF-1.4\n% a", "application/pdf")),
                    ("files", ("b.pdf", b"%PDF-1.4\n% b", "application/pdf")),
                ],
                params={"save_db": "false"},
            )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["success"], 2)

    def test_patient_and_visit_queries(self):
        patient = {
            "patient_id": "P-TEST",
            "patient": {"patient_id": "P-TEST"},
            "visits": [],
            "report_rows": {},
            "counts": {},
        }
        visit = {
            "visit_id": "V-TEST",
            "patient": {"patient_id": "P-TEST"},
            "events": [],
            "blood_pressure": [],
            "diagnosis": [],
            "report_rows": {},
            "counts": {},
        }
        with patch("api.main.service.list_patients", return_value={"total": 1, "items": [patient]}), \
             patch("api.main.service.get_patient", return_value=patient), \
             patch("api.main.service.get_visit", return_value=visit):
            self.assertEqual(self.client.get("/api/v1/patients").status_code, 200)
            self.assertEqual(
                self.client.get("/api/v1/patients/P-TEST").status_code, 200
            )
            self.assertEqual(self.client.get("/api/v1/visits/V-TEST").status_code, 200)

    def test_missing_patient_and_visit_return_404(self):
        with patch("api.main.service.get_patient", return_value=None), \
             patch("api.main.service.get_visit", return_value=None):
            self.assertEqual(
                self.client.get("/api/v1/patients/UNKNOWN").status_code, 404
            )
            self.assertEqual(
                self.client.get("/api/v1/visits/UNKNOWN").status_code, 404
            )


if __name__ == "__main__":
    unittest.main()
