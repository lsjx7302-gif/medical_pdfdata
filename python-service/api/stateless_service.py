"""Stateless extraction/rebuild payloads consumed by the Java backend.

This module must never open a database connection. The Java management backend
is the sole writer of clinical tables; Python only returns structured payloads.
"""

from copy import deepcopy
from pathlib import Path

from config.settings import get_env
from core.extraction.identity import deidentify_medical_text
from core.knowledge.icd_api import ICDAPIClient
from core.knowledge.terminology import TerminologyService, normalize_term
from core.knowledge.terminology_payload import persistable_terms
from core.manual_overlay import apply_manual_changes
from core.orchestration import attach_record_identifiers, attach_report_rows
from core.pipeline import run


DEFAULT_CONTRACT_VERSION = 1


def terminology_catalog_payload():
    """Full terminology catalog for the Java-owned MySQL tables.

    Mirrors ``MySQLClient.sync_terminology``: version, concepts, external
    codes, normalized descriptions (including generated alias descriptions)
    and mapping rules. Java is the only writer.
    """
    service = TerminologyService()
    concepts = []
    for concept in service.concepts:
        concept_id = concept.get("local_concept_id")
        if not concept_id:
            continue
        codes = []
        for code in concept.get("external_mappings", []) or []:
            system = code.get("system", "")
            codes.append({
                "system": system,
                "code": code.get("code", ""),
                "version": code.get("version")
                or service.system_versions.get(system, ""),
                "equivalence": code.get("equivalence", "related"),
                "preferred": bool(code.get("preferred")),
            })
        descriptions = []
        for description in service.concept_descriptions(concept):
            term = description.get("term", "")
            descriptions.append({
                "description_id": description.get("description_id", ""),
                "term": term,
                "normalized_term": normalize_term(term),
                "description_type": description.get("description_type", "synonym"),
                "language": description.get("language", "zh-CN"),
                "source": description.get("source", "local"),
                "status": description.get("status", "active"),
            })
        concepts.append({
            "concept_id": concept_id,
            "term_type": concept.get("term_type", ""),
            "preferred_name": concept.get("preferred_name", ""),
            "definition_text": concept.get("definition", "") or "",
            "concept_codes": codes,
            "descriptions": descriptions,
        })
    rules = [
        {
            "rule_id": rule.get("id", ""),
            "term_type": rule.get("term_type"),
            "pattern_text": rule.get("pattern", ""),
            "replacement_text": rule.get("replacement", "") or "",
        }
        for rule in service.rules
    ]
    return {
        "contract_version": contract_version(),
        "version": service.version,
        "system_versions": service.system_versions,
        "concepts": concepts,
        "rules": rules,
    }


def contract_version():
    try:
        return int(str(get_env("MEDICAL_CONTRACT_VERSION", DEFAULT_CONTRACT_VERSION)).strip())
    except (TypeError, ValueError):
        return DEFAULT_CONTRACT_VERSION


def _fact_ids(raw):
    return {
        "source_document": [
            item.get("source_document_id")
            for item in raw.get("source_documents", []) or []
            if isinstance(item, dict) and item.get("source_document_id")
        ],
        "medical_event": [
            item.get("event_id")
            for item in raw.get("medical_events", []) or []
            if isinstance(item, dict) and item.get("event_id")
        ],
        "blood_pressure": [
            item.get("bp_id")
            for item in raw.get("blood_pressures", []) or []
            if isinstance(item, dict) and item.get("bp_id")
        ],
        "diagnosis": [
            item.get("diagnosis_id")
            for item in raw.get("diagnosis_facts", []) or []
            if isinstance(item, dict) and item.get("diagnosis_id")
        ],
        "lab_result": [
            item.get("lab_id")
            for item in raw.get("lab_result_facts", []) or []
            if isinstance(item, dict) and item.get("lab_id")
        ],
    }


def _patient_block(raw):
    return {
        "patient_id": raw.get("patient_internal_id"),
        "gender": raw.get("gender", ""),
        "age": raw.get("age", ""),
        "masked_name": raw.get("masked_name") or raw.get("name", ""),
        "masked_identifier": raw.get("masked_identifier", ""),
    }


def _payload(
    result,
    raw_original,
    raw_text,
    applied_change_ids=None,
    orphan_change_ids=None,
    overlay_revision=0,
    terminology_terms=None,
    warnings=None,
):
    raw = result.get("raw", {}) or {}
    return {
        "contract_version": contract_version(),
        "status": result.get("status") or ("error" if result.get("error") else "success"),
        "file_name": result.get("_file_name")
        or Path(result.get("pdf_path", "")).name,
        "pdf_path": str(result.get("pdf_path", "") or ""),
        "chunks": result.get("chunks", 0),
        "patient": _patient_block(raw),
        "patient_id": result.get("patient_internal_id"),
        "visit_id": result.get("visit_id"),
        "raw": raw,
        "raw_original": raw_original,
        "raw_text": raw_text,
        "report_rows": result.get("report_rows", {}) or {},
        "fact_ids": _fact_ids(raw),
        "terminology_terms": (
            terminology_terms
            if terminology_terms is not None
            else (raw.get("normalized_terms", []) or [])
        ),
        "overlay": {
            "applied_change_ids": list(applied_change_ids or []),
            "orphan_change_ids": list(orphan_change_ids or []),
            "revision": int(overlay_revision or 0),
        },
        "warnings": list(warnings or []),
        "error": result.get("error", ""),
    }


def extract_payload(
    pdf_path,
    learned_terms=None,
    manual_changes=None,
    mode=None,
    bp_llm=None,
):
    """Run extraction and return the Java-facing payload without DB writes."""
    result = run(
        pdf_path,
        mode=mode,
        learned_terms=learned_terms or [],
        bp_llm=bp_llm,
    )
    result["pdf_path"] = str(pdf_path)
    result["_file_name"] = Path(pdf_path).name
    if result.get("status") != "success":
        return _payload(result, {}, "")

    attach_record_identifiers(result, pdf_path)
    raw_original = deepcopy(result.get("raw", {}))
    overlay = apply_manual_changes(result, manual_changes)
    attach_report_rows(result, icd_client=ICDAPIClient())

    raw_text, _ = deidentify_medical_text(result.get("raw_text", ""))
    raw = result.get("raw", {})
    return _payload(
        result,
        raw_original,
        raw_text,
        applied_change_ids=overlay["applied_change_ids"],
        orphan_change_ids=overlay["orphan_change_ids"],
        overlay_revision=overlay["revision"],
        terminology_terms=persistable_terms(raw),
    )


def rebuild_payload(
    raw,
    raw_text="",
    file_name="",
    pdf_path="",
    learned_terms=None,
    manual_changes=None,
    icd_client=None,
):
    """Regenerate report rows from an archived raw payload without DB writes."""
    raw = deepcopy(raw or {})
    source_path = pdf_path or file_name or "rebuild.pdf"
    result = {
        "status": "success",
        "raw": raw,
        "raw_text": raw_text or "",
        "pdf_path": source_path,
        "_file_name": Path(file_name).name if file_name else Path(source_path).name,
        "chunks": 0,
    }
    raw_original = deepcopy(raw)
    attach_record_identifiers(result, source_path)
    overlay = apply_manual_changes(result, manual_changes)
    attach_report_rows(result, icd_client=icd_client or ICDAPIClient())
    return _payload(
        result,
        raw_original,
        raw_text or "",
        applied_change_ids=overlay["applied_change_ids"],
        orphan_change_ids=overlay["orphan_change_ids"],
        overlay_revision=overlay["revision"],
        terminology_terms=persistable_terms(result.get("raw", {})),
    )
