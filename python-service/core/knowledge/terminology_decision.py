"""Build a terminology-review decision plan without touching the database.

The Java management backend owns the terminology tables. It sends a snapshot
of one pending review and the reviewer's decision; this module validates it and
returns every value Java must write, including the normalized learned-term key.
Keeping this logic in Python avoids a second Chinese term-normalization
implementation in Java.
"""

from core.knowledge.terminology import normalize_term


CONTRACT_VERSION = 1
STATUS_TO_DECISION = {
    "approved": "human_approved",
    "corrected": "human_corrected",
    "rejected": "human_rejected",
}


def _text(value, field, required=False):
    text = str(value or "").strip()
    if required and not text:
        raise ValueError(f"{field} is required")
    return text


def _integer(value, field):
    try:
        return int(value)
    except (TypeError, ValueError):
        raise ValueError(f"{field} must be an integer") from None


def build_decision_plan(request):
    if not isinstance(request, dict):
        raise ValueError("request must be an object")

    contract_version = request.get("contract_version")
    if contract_version not in (None, ""):
        if _integer(contract_version, "contract_version") != CONTRACT_VERSION:
            raise ValueError(
                f"unsupported contract_version; expected {CONTRACT_VERSION}"
            )

    review = request.get("review") or {}
    if not isinstance(review, dict):
        raise ValueError("review must be an object")

    review_id = _integer(request.get("review_id"), "review_id")
    mapping_id = _integer(review.get("mapping_id"), "review.mapping_id")
    status = _text(request.get("status"), "status", required=True)
    if status not in STATUS_TO_DECISION:
        raise ValueError("status must be approved, corrected, or rejected")
    reviewer = _text(request.get("reviewer"), "reviewer", required=True)
    comment = str(request.get("comment") or "")

    selected_concept = (
        _text(request.get("selected_concept_id"), "selected_concept_id") or None
    )
    if status == "rejected" and selected_concept:
        raise ValueError("rejected review must not select a concept")
    if status == "corrected" and not selected_concept:
        raise ValueError("corrected review requires selected_concept_id")
    if selected_concept and request.get("concept_exists") is not True:
        raise ValueError(
            "selected terminology concept is not active in this version"
        )

    review_status = _text(review.get("status"), "review.status")
    if review_status and review_status not in ("pending", "pending_confirmation"):
        raise ValueError("review is not open")

    terminology_version = _text(
        review.get("terminology_version"),
        "review.terminology_version",
        required=True,
    )
    term_type = _text(review.get("term_type"), "review.term_type") or "unknown"
    raw_term = _text(review.get("raw_term"), "review.raw_term")
    normalized_term = _text(review.get("normalized_term"), "review.normalized_term")
    if not raw_term and not normalized_term:
        raise ValueError("review.raw_term or review.normalized_term is required")
    current_concept = (
        _text(review.get("current_concept_id"), "review.current_concept_id")
        or None
    )

    decision = STATUS_TO_DECISION[status]
    learned_concept = (
        None if status == "rejected" else (selected_concept or current_concept)
    )
    learned_term = normalized_term or raw_term
    return {
        "contract_version": CONTRACT_VERSION,
        "status": "success",
        "decision": {
            "review_id": review_id,
            "mapping_id": mapping_id,
            "review_status": status,
            "reviewer": reviewer,
            "selected_concept_id": selected_concept,
            "selected_terminology_version": terminology_version,
            "comment_text": comment,
            # COALESCE keeps the existing concept when this is null.
            "mapping_concept_id": selected_concept,
            "mapping_decision": decision,
            "learned": {
                "raw_term": raw_term,
                "normalized_term": learned_term,
                "match_key": normalize_term(learned_term),
                "term_type": term_type,
                "concept_id": learned_concept,
                "decision": decision,
                "terminology_version": terminology_version,
                "reviewer": reviewer,
                "source_review_id": review_id,
                "source_mapping_id": mapping_id,
                "comment_text": comment,
            },
        },
        "warnings": [],
    }
