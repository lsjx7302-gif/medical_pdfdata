import unittest

from core.knowledge.terminology import normalize_term
from core.knowledge.terminology_decision import build_decision_plan


def make_request(**overrides):
    review_overrides = overrides.pop("review", None)
    payload = {
        "contract_version": 1,
        "review_id": 12,
        "reviewer": "alice",
        "status": "corrected",
        "selected_concept_id": "LC-DIS-000007",
        "comment": "审核通过",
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
    }
    payload.update(overrides)
    if review_overrides:
        payload["review"] = {**payload["review"], **review_overrides}
    return payload


class TerminologyDecisionPlanTests(unittest.TestCase):
    def test_corrected_review_sets_human_decision_and_learned_key(self):
        plan = build_decision_plan(make_request())

        self.assertEqual(plan["status"], "success")
        decision = plan["decision"]
        self.assertEqual(decision["review_status"], "corrected")
        self.assertEqual(decision["mapping_decision"], "human_corrected")
        self.assertEqual(decision["mapping_concept_id"], "LC-DIS-000007")
        self.assertEqual(decision["learned"]["concept_id"], "LC-DIS-000007")
        self.assertEqual(
            decision["learned"]["match_key"], normalize_term("心力衰竭")
        )
        self.assertEqual(decision["learned"]["source_review_id"], 12)
        self.assertEqual(decision["learned"]["source_mapping_id"], 34)

    def test_approved_without_selection_keeps_current_concept(self):
        plan = build_decision_plan(
            make_request(status="approved", selected_concept_id=None)
        )

        decision = plan["decision"]
        self.assertEqual(decision["mapping_decision"], "human_approved")
        self.assertIsNone(decision["mapping_concept_id"])
        self.assertEqual(
            decision["learned"]["concept_id"], "LC-DIS-000007"
        )

    def test_rejected_review_drops_concept_but_keeps_rejection(self):
        plan = build_decision_plan(
            make_request(status="rejected", selected_concept_id=None)
        )

        decision = plan["decision"]
        self.assertEqual(decision["mapping_decision"], "human_rejected")
        self.assertIsNone(decision["learned"]["concept_id"])

    def test_rejected_review_must_not_select_concept(self):
        with self.assertRaisesRegex(ValueError, "must not select a concept"):
            build_decision_plan(make_request(status="rejected"))

    def test_corrected_review_requires_concept(self):
        with self.assertRaisesRegex(ValueError, "requires selected_concept_id"):
            build_decision_plan(
                make_request(status="corrected", selected_concept_id=None)
            )

    def test_inactive_concept_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "not active"):
            build_decision_plan(make_request(concept_exists=False))

    def test_pending_confirmation_review_is_accepted(self):
        plan = build_decision_plan(
            make_request(
                status="approved",
                selected_concept_id=None,
                review={"status": "pending_confirmation"},
            )
        )

        self.assertEqual(plan["decision"]["review_status"], "approved")
        self.assertEqual(plan["decision"]["mapping_decision"], "human_approved")

    def test_non_pending_review_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "not open"):
            build_decision_plan(make_request(review={"status": "approved"}))

    def test_unknown_status_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "status must be"):
            build_decision_plan(make_request(status="skipped"))

    def test_missing_term_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "raw_term or review.normalized_term"):
            build_decision_plan(
                make_request(
                    review={"normalized_term": "", "raw_term": ""}
                )
            )

    def test_contract_version_mismatch_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "unsupported contract_version"):
            build_decision_plan(make_request(contract_version=99))

    def test_match_key_normalizes_spacing_and_case(self):
        plan = build_decision_plan(
            make_request(
                review={"normalized_term": "慢性 心力衰竭急性发作"}
            )
        )

        learned = plan["decision"]["learned"]
        self.assertEqual(learned["normalized_term"], "慢性 心力衰竭急性发作")
        self.assertEqual(
            learned["match_key"], normalize_term("慢性 心力衰竭急性发作")
        )
        self.assertNotIn(" ", learned["match_key"])


if __name__ == "__main__":
    unittest.main()
