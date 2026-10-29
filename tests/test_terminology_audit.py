import json
import unittest

from core.knowledge.terminology_audit import (
    audit_learned_conflicts,
    pending_reason,
    summarize_pending,
)


def evidence(candidates=None, icd11=None):
    return json.dumps({
        "candidates": candidates or [],
        "icd11_selected": icd11 or {},
    }, ensure_ascii=False)


class PendingReasonTests(unittest.TestCase):
    def test_strong_match_is_blocked_by_missing_external_code(self):
        row = {
            "term_type": "disease",
            "confidence": 0.935,
            "concept_id": "LC-DIS-000007",
            "match_evidence": evidence([{
                "confidence": 0.935,
                "match_level": 1,
                "external_codes_verified": False,
                "external_mapping_exact": False,
                "icd11_match_verified": True,
            }]),
        }

        self.assertEqual(pending_reason(row), "external_code_missing")

    def test_missing_local_concept_is_separate_from_gate_failure(self):
        row = {
            "term_type": "disease",
            "confidence": 0.9,
            "match_evidence": evidence(
                icd11={"code": "DB92.Z", "score": 1.0},
            ),
        }

        self.assertEqual(pending_reason(row), "no_local_concept")

    def test_summary_counts_duplicate_rows_across_patients(self):
        rows = [
            {
                "patient_id": "p1",
                "term_type": "disease",
                "normalized_term": "肥胖症",
                "match_evidence": evidence(icd11={"code": "5B81", "score": 1.0}),
            },
            {
                "patient_id": "p2",
                "term_type": "disease",
                "normalized_term": "肥胖症",
                "match_evidence": evidence(icd11={"code": "5B81", "score": 1.0}),
            },
        ]

        summary = summarize_pending(rows)

        self.assertEqual(summary["rows"], 2)
        self.assertEqual(summary["distinct_terms"], 1)
        self.assertEqual(summary["duplicate_rows"], 1)
        self.assertEqual(summary["by_reason"]["no_local_concept"], 2)


class LearnedConflictTests(unittest.TestCase):
    def test_rejection_that_shadows_a_real_concept_is_flagged(self):
        findings = audit_learned_conflicts(
            [{
                "normalized_term": "心力衰竭",
                "term_type": "disease",
                "decision": "human_rejected",
            }],
            [{
                "concept_id": "LC-DIS-000007",
                "term_type": "disease",
                "preferred_name": "心力衰竭",
                "term": "心力衰竭",
                "normalized_term": "心力衰竭",
            }],
            [{
                "patient_id": "p1",
                "normalized_term": "心力衰竭",
                "term_type": "disease",
                "decision": "human_rejected",
            }],
        )

        self.assertEqual(
            [item["kind"] for item in findings],
            ["rejected_shadows_concept"],
        )

    def test_rejection_of_junk_term_has_no_conflict(self):
        findings = audit_learned_conflicts(
            [{
                "normalized_term": "不是诊断",
                "term_type": "disease",
                "decision": "human_rejected",
            }],
            [],
            [{
                "patient_id": "p1",
                "normalized_term": "不是诊断",
                "term_type": "disease",
                "decision": "human_rejected",
            }],
        )

        self.assertEqual(findings, [])


if __name__ == "__main__":
    unittest.main()
