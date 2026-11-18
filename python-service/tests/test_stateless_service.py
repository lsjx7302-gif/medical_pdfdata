import unittest
from unittest.mock import patch

from api import stateless_service


class StatelessServiceTests(unittest.TestCase):
    def test_extract_payload_does_not_use_database(self):
        fake_result = {
            "status": "success",
            "raw": {
                "name": "张三",
                "masked_name": "张*",
                "masked_identifier": "8****9",
                "normalized_terms": [],
            },
            "raw_text": "full text",
            "chunks": 2,
            "pdf_path": "case.pdf",
        }

        def attach_ids(result, pdf_path):
            result["raw"]["patient_internal_id"] = "P-TEST"
            result["raw"]["visit_internal_id"] = "V-TEST"
            result["patient_internal_id"] = "P-TEST"
            result["visit_id"] = "V-TEST"
            return result

        def attach_rows(result, icd_client=None):
            result["report_rows"] = {
                "summary": [],
                "blood_pressure": [],
                "diagnosis": [],
                "lab_result": [],
            }
            return result

        with patch(
            "api.stateless_service.run", return_value=fake_result
        ), patch(
            "api.stateless_service.cli.attach_record_identifiers",
            side_effect=attach_ids,
        ), patch(
            "api.stateless_service.cli.attach_report_rows",
            side_effect=attach_rows,
        ), patch(
            "api.stateless_service.deidentify_medical_text",
            return_value=("masked text", []),
        ), patch(
            "pymysql.connect", side_effect=AssertionError("DB must not be used")
        ) as connect:
            payload = stateless_service.extract_payload("case.pdf")

        connect.assert_not_called()
        self.assertEqual(payload["status"], "success")
        self.assertEqual(payload["patient_id"], "P-TEST")
        self.assertEqual(payload["visit_id"], "V-TEST")
        self.assertEqual(payload["raw_text"], "masked text")
        self.assertEqual(payload["chunks"], 2)
        self.assertIn("raw_original", payload)
        self.assertIn("report_rows", payload)
        self.assertEqual(payload["overlay"]["applied_change_ids"], [])

    def test_rebuild_payload_does_not_use_database(self):
        raw = {
            "patient_internal_id": "P-TEST",
            "visit_internal_id": "V-TEST",
            "normalized_terms": [],
        }

        def attach_ids(result, pdf_path):
            result["patient_internal_id"] = "P-TEST"
            result["visit_id"] = "V-TEST"
            return result

        def attach_rows(result, icd_client=None):
            result["report_rows"] = {"blood_pressure": []}
            return result

        with patch(
            "api.stateless_service.cli.attach_record_identifiers",
            side_effect=attach_ids,
        ), patch(
            "api.stateless_service.cli.attach_report_rows",
            side_effect=attach_rows,
        ), patch(
            "api.stateless_service.ICDAPIClient"
        ), patch(
            "pymysql.connect", side_effect=AssertionError("DB must not be used")
        ) as connect:
            payload = stateless_service.rebuild_payload(
                raw, file_name="case.pdf"
            )

        connect.assert_not_called()
        self.assertEqual(payload["status"], "success")
        self.assertEqual(payload["file_name"], "case.pdf")
        self.assertEqual(payload["raw"], raw)
        self.assertEqual(payload["overlay"]["revision"], 0)


if __name__ == "__main__":
    unittest.main()
