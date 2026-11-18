"""Laboratory report rows shared by JSON, CSV and MySQL."""

from pathlib import Path

from core.knowledge.terminology import TerminologyService, normalize_term
from core.reporting.labels import _display_identifiers
from core.reporting.source_keys import report_source_key


_STATIC_LAB_INDEX = None


def _preferred_loinc(concept):
    """Return (code, title) for the preferred LOINC mapping of a concept."""
    mappings = [
        item for item in concept.get("external_mappings", []) or []
        if item.get("system") == "LOINC" and item.get("code")
    ]
    if not mappings:
        return "", ""
    selected = next((item for item in mappings if item.get("preferred")), None)
    if selected is None:
        selected = next(
            (item for item in mappings if item.get("equivalence") == "equivalent"),
            mappings[0],
        )
    return selected.get("code", ""), selected.get("title") or selected.get("name", "")


def _static_lab_index():
    """Alias -> (concept_id, preferred_name, loinc_code, loinc_title).

    Lab items do not go through the terminology review queue; the report layer
    resolves their local concept and LOINC mapping directly.
    """
    global _STATIC_LAB_INDEX
    if _STATIC_LAB_INDEX is None:
        service = TerminologyService(icd_client=False)
        index = {}
        for concept in service.concepts:
            if concept.get("term_type") != "laboratory":
                continue
            concept_id = concept.get("local_concept_id", "")
            preferred = concept.get("preferred_name", "")
            if not concept_id:
                continue
            loinc_code, loinc_title = _preferred_loinc(concept)
            for description in service.concept_descriptions(concept):
                key = normalize_term(description.get("term", ""))
                if key:
                    index.setdefault(
                        key, (concept_id, preferred, loinc_code, loinc_title)
                    )
        _STATIC_LAB_INDEX = index
    return _STATIC_LAB_INDEX


def _concept_lookup(raw):
    lookup = dict(_static_lab_index())
    for term in raw.get("normalized_terms", []) or []:
        if term.get("term_type") != "laboratory":
            continue
        selected = term.get("selected_concept") or {}
        concept_id = selected.get("local_concept_id") or selected.get("concept_id") or ""
        preferred = selected.get("preferred_name", "")
        if not concept_id:
            continue
        loinc_code, loinc_title = _preferred_loinc(selected)
        for field in ("raw_term", "normalized_term", "match_key"):
            key = normalize_term(term.get(field, ""))
            if not key:
                continue
            existing = lookup.get(key)
            if existing:
                loinc_code = loinc_code or existing[2]
                loinc_title = loinc_title or existing[3]
            lookup[key] = (concept_id, preferred, loinc_code, loinc_title)
    return lookup


def result_to_lab_rows(result):
    raw = result.get("raw", {}) or {}
    patient_id, visit_id = _display_identifiers(result, raw)
    lookup = _concept_lookup(raw)
    rows = []
    seen = set()
    facts = raw.get("lab_result_facts") or []
    for fact in facts:
        if not isinstance(fact, dict) or fact.get("_manual_suppressed"):
            continue
        name = str(fact.get("name") or "").strip()
        value = str(fact.get("value") or "").strip()
        if not name or not value:
            continue
        unit = str(fact.get("unit") or "").strip()
        measurement_time = str(fact.get("measurement_time") or "").strip()
        event_type = str(fact.get("event_type") or "").strip()
        key = (name, value, unit, measurement_time, event_type)
        if key in seen:
            continue
        seen.add(key)
        concept_id, preferred, loinc_code, loinc_title = lookup.get(
            normalize_term(name), ("", "", "", "")
        )
        rows.append({
            "文件名": result.get("file_name", Path(result.get("pdf_path", "")).name),
            "患者内部编号": patient_id,
            "本次住院编号": visit_id,
            "脱敏住院号": raw.get("masked_identifier") if raw.get("masked_identifier") not in (None, "", "未提及") else "未提及",
            "脱敏姓名": raw.get("masked_name") or raw.get("name", ""),
            "指标名称": name,
            "标准概念ID": concept_id,
            "标准名称": preferred,
            "LOINC编码": loinc_code,
            "LOINC名称": loinc_title,
            "原始值": str(fact.get("raw_value") or value),
            "数值": value,
            "单位": unit,
            "样本类型": str(fact.get("specimen") or ""),
            "检测时间": measurement_time,
            "时间精度": str(fact.get("time_precision") or ""),
            "时间来源": str(fact.get("time_source") or ""),
            "异常标记": str(fact.get("abnormal_flag") or ""),
            "参考范围": str(fact.get("reference_range") or ""),
            "来源片段": str(fact.get("source_text") or "")[:500],
            "事件类型": event_type,
            "所属章节": str(fact.get("section_name") or ""),
            "置信度": fact.get("confidence", 0),
            "source_fact_id": fact.get("lab_id", ""),
            "source_key": report_source_key(visit_id, fact.get("lab_id")),
        })
    rows.sort(key=lambda row: (row.get("检测时间", ""), row.get("指标名称", "")))
    return rows
