"""Apply reviewed manual changes to extraction results without any DB access.

The Java management backend owns ``manual_change`` rows and sends them to the
stateless Python service. This module matches a change to the raw extraction
record and its fact, applies the edit/delete/append, and reports unmatched
changes as orphans instead of dropping them.
"""

import hashlib
from pathlib import Path

from core.knowledge.facts import (
    diagnosis_status as _diagnosis_status,
    diagnosis_type as _diagnosis_type,
    normalize_diagnosis_name,
    stable_id,
    time_precision as _time_precision,
)
from core.knowledge.terminology import normalize_term


MANUAL_REVIEW_STATUS = "人工确认"

_KIND_INFO = {
    "BP": ("bp_id", "blood_pressure_records", "blood_pressures"),
    "DIAGNOSIS": ("diagnosis_id", "diagnoses", "diagnosis_facts"),
    "LAB": ("lab_id", "lab_results", "lab_result_facts"),
}


def _pick(mapping, *keys, default=""):
    if not isinstance(mapping, dict):
        return default
    for key in keys:
        if key in mapping and mapping[key] not in (None, ""):
            return mapping[key]
    return default


def _sha1(value):
    return hashlib.sha1(str(value or "").encode("utf-8")).hexdigest()


def _change_id(change):
    return _pick(change, "id", "change_id", "changeId", default=None)


def _entity_type(change):
    return str(_pick(change, "entity_type", "entityType", default="")).strip().upper()


def _operation(change):
    return str(
        _pick(change, "operation", "op", "action", default="UPSERT")
    ).strip().upper()


def _payload(change):
    value = _pick(change, "payload", "payload_json", "payloadJson", default={})
    return value if isinstance(value, dict) else {}


def _identity(change):
    value = _pick(change, "identity", "identity_json", "identityJson", default={})
    return value if isinstance(value, dict) else {}


def _entity_key(change):
    return str(_pick(change, "entity_key", "entityKey", default="")).strip()


def _fallback_key(change):
    return str(_pick(change, "fallback_key", "fallbackKey", default="")).strip()


def _file_name(change):
    return str(_pick(change, "file_name", "fileName", default="")).strip()


def _revision(change):
    try:
        return int(_pick(change, "revision", default=0) or 0)
    except (TypeError, ValueError):
        return 0


def _items(raw, key):
    return [item for item in raw.get(key, []) or [] if isinstance(item, dict)]


def _source_document_id(raw):
    documents = _items(raw, "source_documents")
    return documents[0].get("source_document_id", "") if documents else ""


# ---------------------------------------------------------------------------
# Fingerprints (the Java backend must use the same formula)
# ---------------------------------------------------------------------------

def bp_fingerprint(file_name, systolic, diastolic, time_value, measurement_type,
                   source_start, source_text):
    parts = [
        "BP", file_name, systolic, diastolic, time_value, measurement_type,
        source_start, _sha1(source_text),
    ]
    return _sha1("|".join(str(part or "") for part in parts))


def diagnosis_fingerprint(file_name, normalized_name, status, diagnosis_type,
                          diagnosis_time, evidence, department):
    parts = [
        "DX", file_name, normalized_name, status, diagnosis_type, diagnosis_time,
        _sha1(evidence), department,
    ]
    return _sha1("|".join(str(part or "") for part in parts))


def lab_fingerprint(file_name, name, value, unit, time_value, source_start,
                    source_text):
    parts = [
        "LAB", file_name, name, value, unit, time_value, source_start,
        _sha1(source_text),
    ]
    return _sha1("|".join(str(part or "") for part in parts))


def event_fingerprint(file_name, event_type, event_title, event_start_time,
                      source_start):
    parts = [
        "EVENT", file_name, event_type, event_title, event_start_time,
        source_start,
    ]
    return _sha1("|".join(str(part or "") for part in parts))


def _bp_record_fp(file_name, record):
    bp = record.get("blood_pressure") or {}
    return bp_fingerprint(
        file_name,
        bp.get("systolic", ""),
        bp.get("diastolic", ""),
        record.get("date_time") or record.get("date") or "",
        record.get("measurement_type", ""),
        record.get("source_start"),
        record.get("source_text") or record.get("context", ""),
    )


def _bp_fact_fp(file_name, fact):
    return bp_fingerprint(
        file_name,
        fact.get("systolic", ""),
        fact.get("diastolic", ""),
        fact.get("measurement_time", ""),
        fact.get("measurement_type", ""),
        fact.get("source_start"),
        fact.get("source_text", ""),
    )


def _diagnosis_name(item):
    return normalize_diagnosis_name(
        item.get("normalized_name") or item.get("content")
        or item.get("normalized_diagnosis") or item.get("raw_diagnosis") or ""
    )


def _diagnosis_record_fp(file_name, item):
    status = _diagnosis_status(item)
    dtype = _diagnosis_type(item, status)
    return diagnosis_fingerprint(
        file_name,
        _diagnosis_name(item),
        status,
        dtype,
        item.get("date_time") or item.get("date") or "",
        item.get("evidence") or item.get("content") or "",
        item.get("department", ""),
    )


def _diagnosis_fact_fp(file_name, fact):
    return diagnosis_fingerprint(
        file_name,
        fact.get("normalized_diagnosis", ""),
        fact.get("diagnosis_status", ""),
        fact.get("diagnosis_type", ""),
        fact.get("diagnosis_time", ""),
        fact.get("evidence_text", ""),
        fact.get("department", ""),
    )


def _lab_record_fp(file_name, item):
    return lab_fingerprint(
        file_name,
        item.get("name", ""),
        item.get("value", ""),
        item.get("unit", ""),
        item.get("date_time", ""),
        item.get("source_start"),
        item.get("source_text", ""),
    )


def _lab_fact_fp(file_name, fact):
    return lab_fingerprint(
        file_name,
        fact.get("name", ""),
        fact.get("value", ""),
        fact.get("unit", ""),
        fact.get("measurement_time", ""),
        fact.get("source_start"),
        fact.get("source_text", ""),
    )


def _event_fp(file_name, event):
    return event_fingerprint(
        file_name,
        event.get("event_type", ""),
        event.get("event_title", ""),
        event.get("event_start_time", ""),
        event.get("source_start"),
    )


def _match_pair(raw, change, kind, default_file_name=""):
    id_field, record_key, fact_key = _KIND_INFO[kind]
    key = _entity_key(change)
    fallback = _fallback_key(change)
    file_name = _file_name(change) or default_file_name
    record = None
    fact = None
    if key:
        record = next(
            (item for item in _items(raw, record_key) if item.get(id_field) == key),
            None,
        )
        fact = next(
            (item for item in _items(raw, fact_key) if item.get(id_field) == key),
            None,
        )
    if fallback:
        if record is None:
            record_fp = {
                "BP": _bp_record_fp,
                "DIAGNOSIS": _diagnosis_record_fp,
                "LAB": _lab_record_fp,
            }[kind]
            record = next(
                (
                    item for item in _items(raw, record_key)
                    if record_fp(file_name, item) == fallback
                ),
                None,
            )
        if fact is None:
            fact_fp = {
                "BP": _bp_fact_fp,
                "DIAGNOSIS": _diagnosis_fact_fp,
                "LAB": _lab_fact_fp,
            }[kind]
            fact = next(
                (
                    item for item in _items(raw, fact_key)
                    if fact_fp(file_name, item) == fallback
                ),
                None,
            )
    return record, fact


def _match_event(raw, change, default_file_name=""):
    events = _items(raw, "medical_events")
    key = _entity_key(change)
    fallback = _fallback_key(change)
    file_name = _file_name(change) or default_file_name
    if key:
        found = next((item for item in events if item.get("event_id") == key), None)
        if found is not None:
            return found
    if fallback:
        return next(
            (item for item in events if _event_fp(file_name, item) == fallback),
            None,
        )
    return None


# ---------------------------------------------------------------------------
# Apply / suppress / append
# ---------------------------------------------------------------------------

def _mark_manual(target, change, keep=False):
    if target is None:
        return
    cid = _change_id(change)
    if cid is not None:
        target["manual_change_id"] = cid
    if keep:
        target["_manual_keep"] = True
    target.pop("_manual_suppressed", None)


def _suppress(target, change):
    if target is None:
        return
    target["_manual_suppressed"] = True
    cid = _change_id(change)
    if cid is not None:
        target["manual_change_id"] = cid


def _parse_bp_value(value):
    text = str(value or "").replace("mmHg", "").strip()
    if "/" not in text:
        return None
    systolic, diastolic = text.split("/", 1)
    systolic = systolic.strip()
    diastolic = diastolic.strip()
    return (systolic, diastolic) if systolic and diastolic else None


def _apply_bp(record, fact, change):
    payload = _payload(change)
    cid = _change_id(change)
    systolic = _pick(payload, "systolic", "收缩压")
    diastolic = _pick(payload, "diastolic", "舒张压")
    parsed = _parse_bp_value(
        _pick(payload, "blood_pressure_value", "血压值", default="")
    )
    if parsed:
        systolic = systolic or parsed[0]
        diastolic = diastolic or parsed[1]

    measurement_time = _pick(
        payload, "measurement_time", "date_time", "具体日期时间"
    )
    record_time = _pick(payload, "record_time", "记录时间")
    time_source = _pick(payload, "time_source", "时间来源")
    time_precision_value = _pick(payload, "time_precision", "时间精度")
    if measurement_time and not time_precision_value:
        time_precision_value = _time_precision(measurement_time)
    measurement_type = _pick(payload, "measurement_type", "测量类型")
    event_type = _pick(payload, "event_type", "事件类型")
    event_time = _pick(payload, "event_time", "事件时间")
    relative_time = _pick(payload, "relative_time", "相对时间")
    section = _pick(payload, "section", "section_name", "所属章节")
    stage = _pick(payload, "stage", "treatment_stage", "治疗阶段")
    admission_index = _pick(payload, "admission_index", "第几次入院")
    review_status = _pick(
        payload, "review_status", "复核状态", default=MANUAL_REVIEW_STATUS
    )
    confidence = _pick(payload, "confidence", "置信度")
    source_text = _pick(payload, "source_text", "来源原文")
    context = _pick(payload, "context", "原文片段")
    department = _pick(payload, "department", "科室")
    time_text = _pick(payload, "time_text", "原始时间表达")
    time_start = _pick(payload, "time_start", "时间开始")
    time_end = _pick(payload, "time_end", "时间结束")
    keep = bool(
        _pick(payload, "keep_in_report", "_manual_keep", default=False)
        or payload.get("keepInReport")
    )
    suppress = bool(
        _pick(payload, "is_suppressed", "suppress", default=False)
        or payload.get("isSuppressed")
    )

    if record is not None:
        bp = record.get("blood_pressure")
        if not isinstance(bp, dict):
            bp = {}
            record["blood_pressure"] = bp
        if systolic != "":
            bp["systolic"] = str(systolic)
        if diastolic != "":
            bp["diastolic"] = str(diastolic)
        if parsed:
            bp["raw"] = f"{systolic}/{diastolic}mmHg"
        if measurement_time:
            record["date_time"] = measurement_time
            record["date"] = str(measurement_time)[:10]
        if record_time:
            record["record_time"] = record_time
        if time_source:
            record["time_source"] = time_source
        if time_precision_value:
            record["time_precision"] = time_precision_value
        if measurement_type:
            record["measurement_type"] = measurement_type
        if event_type:
            record["event_type"] = event_type
        if event_time:
            record["event_time"] = event_time
        if relative_time:
            record["relative_time"] = relative_time
        if section:
            record["section"] = section
        if stage:
            record["stage"] = stage
        if admission_index != "":
            record["admission_index"] = admission_index
        if review_status:
            record["review_status"] = review_status
        if confidence != "":
            record["confidence"] = confidence
        if source_text:
            record["source_text"] = source_text
        if context:
            record["context"] = context
        if department:
            record["department"] = department
        if time_text:
            record["time_text"] = time_text
        if time_start:
            record["time_start"] = time_start
        if time_end:
            record["time_end"] = time_end
        record["is_manually_corrected"] = 1
        _mark_manual(record, change, keep=keep)
        if suppress:
            _suppress(record, change)

    if fact is not None:
        if systolic != "":
            fact["systolic"] = str(systolic)
        if diastolic != "":
            fact["diastolic"] = str(diastolic)
        if measurement_time:
            fact["measurement_time"] = measurement_time
        if record_time:
            fact["record_time"] = record_time
        if time_source:
            fact["time_source"] = time_source
        if time_precision_value:
            fact["time_precision"] = time_precision_value
        if measurement_type:
            fact["measurement_type"] = measurement_type
        if event_type:
            fact["event_type"] = event_type
        if event_time:
            fact["event_time"] = event_time
        if relative_time:
            fact["relative_time"] = relative_time
        if review_status:
            fact["review_status"] = review_status
        if confidence != "":
            fact["confidence"] = confidence
        if source_text:
            fact["source_text"] = source_text
        if department:
            fact["department"] = department
        fact["is_manually_corrected"] = 1
        fact["correction_source"] = "manual_change"
        _mark_manual(fact, change, keep=keep)
        if suppress:
            _suppress(fact, change)


def _apply_diagnosis(raw, record, fact, change):
    payload = _payload(change)
    cid = _change_id(change)
    name = _pick(
        payload, "normalized_diagnosis", "diagnosis", "name", "content", "诊断内容"
    )
    raw_name = _pick(payload, "raw_diagnosis")
    status = _pick(payload, "diagnosis_status", "status", "确定性")
    dtype = _pick(payload, "diagnosis_type", "type", "诊断类型")
    department = _pick(payload, "department", "诊断科室")
    time_value = _pick(payload, "diagnosis_time", "date_time", "具体日期时间")
    time_source = _pick(payload, "time_source", "时间来源")
    time_precision_value = _pick(payload, "time_precision", "时间精度")
    if time_value and not time_precision_value:
        time_precision_value = _time_precision(time_value)
    evidence = _pick(payload, "evidence_text", "evidence", "诊断依据")
    confidence = _pick(payload, "confidence", "置信度")
    event_type = _pick(payload, "event_type", "事件类型")
    is_noise = payload.get("is_noise") if "is_noise" in payload else None
    icd_code = _pick(payload, "icd11_code", "ICD-11编码")
    icd_title = _pick(payload, "icd11_title", "ICD-11名称")
    suppress = bool(
        _pick(payload, "is_suppressed", "suppress", default=False)
        or payload.get("isSuppressed")
    )

    if record is not None:
        if name:
            record["content"] = name
            record["normalized_name"] = name
        if raw_name:
            record["raw_diagnosis"] = raw_name
        if status:
            record["certainty"] = status
        if dtype:
            record["type"] = dtype
        if department:
            record["department"] = department
        if time_value:
            record["date_time"] = time_value
            record["date"] = str(time_value)[:10]
        if time_source:
            record["time_source"] = time_source
        if time_precision_value:
            record["time_precision"] = time_precision_value
        if evidence:
            record["evidence"] = evidence
        if confidence != "":
            record["confidence"] = confidence
        if event_type:
            record["event_type"] = event_type
        _mark_manual(record, change)
        if suppress:
            _suppress(record, change)

    if fact is not None:
        if name:
            fact["normalized_diagnosis"] = name
        if raw_name:
            fact["raw_diagnosis"] = raw_name
        if status:
            fact["diagnosis_status"] = status
        if dtype:
            fact["diagnosis_type"] = dtype
        if department:
            fact["department"] = department
        if time_value:
            fact["diagnosis_time"] = time_value
        if time_source:
            fact["time_source"] = time_source
        if time_precision_value:
            fact["time_precision"] = time_precision_value
        if evidence:
            fact["evidence_text"] = evidence
        if confidence != "":
            fact["confidence"] = confidence
        if event_type:
            fact["event_type"] = event_type
        if is_noise is not None:
            fact["is_noise"] = int(bool(is_noise))
        _mark_manual(fact, change)
        if suppress:
            _suppress(fact, change)

    if icd_code:
        names = [
            name,
            (fact or {}).get("normalized_diagnosis", ""),
            (record or {}).get("content", ""),
        ]
        _inject_icd11(raw, names, icd_code, icd_title)


def _apply_lab(raw, record, fact, change):
    payload = _payload(change)
    cid = _change_id(change)
    name = _pick(payload, "name", "item_name", "指标名称")
    value = _pick(payload, "value", "数值")
    raw_value = _pick(payload, "raw_value", "原始值")
    unit = _pick(payload, "unit", "单位")
    specimen = _pick(payload, "specimen", "样本类型")
    time_value = _pick(payload, "measurement_time", "date_time", "检测时间")
    time_source = _pick(payload, "time_source", "时间来源")
    time_precision_value = _pick(payload, "time_precision", "时间精度")
    if time_value and not time_precision_value:
        time_precision_value = _time_precision(time_value)
    abnormal_flag = _pick(payload, "abnormal_flag", "异常标记")
    reference_range = _pick(payload, "reference_range", "参考范围")
    confidence = _pick(payload, "confidence", "置信度")
    source_text = _pick(payload, "source_text", "来源片段")
    event_type = _pick(payload, "event_type", "事件类型")
    section_name = _pick(payload, "section_name", "所属章节")
    concept_id = _pick(payload, "standard_concept_id", "标准概念ID")
    standard_name = _pick(payload, "standard_name", "标准名称")
    loinc_code = _pick(payload, "loinc_code", "LOINC编码")
    loinc_title = _pick(payload, "loinc_title", "LOINC名称")
    suppress = bool(
        _pick(payload, "is_suppressed", "suppress", default=False)
        or payload.get("isSuppressed")
    )

    if record is not None:
        if name:
            record["name"] = name
        if value:
            record["value"] = value
        if raw_value:
            record["raw_value"] = raw_value
        if unit:
            record["unit"] = unit
        if specimen:
            record["specimen"] = specimen
        if time_value:
            record["date_time"] = time_value
        if time_source:
            record["time_source"] = time_source
        if time_precision_value:
            record["time_precision"] = time_precision_value
        if abnormal_flag:
            record["abnormal_flag"] = abnormal_flag
        if reference_range:
            record["reference_range"] = reference_range
        if confidence != "":
            record["confidence"] = confidence
        if source_text:
            record["source_text"] = source_text
        _mark_manual(record, change)
        if suppress:
            _suppress(record, change)

    if fact is not None:
        if name:
            fact["name"] = name
        if value:
            fact["value"] = value
        if raw_value:
            fact["raw_value"] = raw_value
        if unit:
            fact["unit"] = unit
        if specimen:
            fact["specimen"] = specimen
        if time_value:
            fact["measurement_time"] = time_value
        if time_source:
            fact["time_source"] = time_source
        if time_precision_value:
            fact["time_precision"] = time_precision_value
        if abnormal_flag:
            fact["abnormal_flag"] = abnormal_flag
        if reference_range:
            fact["reference_range"] = reference_range
        if confidence != "":
            fact["confidence"] = confidence
        if source_text:
            fact["source_text"] = source_text
        if event_type:
            fact["event_type"] = event_type
        if section_name:
            fact["section_name"] = section_name
        _mark_manual(fact, change)
        if suppress:
            _suppress(fact, change)

    if concept_id or loinc_code:
        _inject_lab_concept(
            raw,
            name or (fact or {}).get("name", ""),
            concept_id,
            standard_name,
            loinc_code,
            loinc_title,
        )


def _apply_event(event, change):
    payload = _payload(change)
    for source, target in (
        (("event_type", "事件类型"), "event_type"),
        (("event_title", "事件标题"), "event_title"),
        (("event_start_time", "开始时间"), "event_start_time"),
        (("event_end_time", "结束时间"), "event_end_time"),
        (("time_precision", "时间精度"), "time_precision"),
        (("department", "科室"), "department"),
        (("doctor", "医生"), "doctor"),
        (("confidence", "置信度"), "confidence"),
        (("raw_text", "原文"), "raw_text"),
    ):
        value = _pick(payload, *source)
        if value != "":
            event[target] = value
    _mark_manual(event, change)


def _apply_patient(raw, change):
    payload = _payload(change)
    for key in ("masked_name", "masked_identifier", "gender", "age", "name"):
        value = _pick(payload, key)
        if value != "":
            raw[key] = value


def _inject_icd11(raw, names, code, title):
    if not code:
        return
    for name in names:
        name = str(name or "").strip()
        key = normalize_term(name) if name else ""
        if not key:
            continue
        entry = {
            "raw_term": name,
            "normalized_term": name,
            "match_key": key,
            "term_type": "disease",
            "icd11_selected": {
                "code": code,
                "title": title,
                "score": 1.0,
                "matching_terms": [{"label": name}],
            },
            "selected_concept": {
                "icd11_match_verified": True,
                "icd11_code": code,
                "icd11_title": title,
                "icd11_match_score": 1.0,
            },
        }
        _replace_term(raw, entry, key, "disease")


def _inject_lab_concept(raw, name, concept_id, preferred_name, loinc_code,
                        loinc_title):
    name = str(name or "").strip()
    key = normalize_term(name) if name else ""
    if not key or not concept_id:
        return
    external = []
    if loinc_code:
        external.append({
            "system": "LOINC",
            "code": loinc_code,
            "title": loinc_title,
            "preferred": True,
            "equivalence": "equivalent",
        })
    entry = {
        "raw_term": name,
        "normalized_term": name,
        "match_key": key,
        "term_type": "laboratory",
        "selected_concept": {
            "local_concept_id": concept_id,
            "concept_id": concept_id,
            "preferred_name": preferred_name or name,
            "external_mappings": external,
        },
    }
    _replace_term(raw, entry, key, "laboratory")


def _replace_term(raw, entry, key, term_type):
    terms = raw.setdefault("normalized_terms", [])
    for index, term in enumerate(terms):
        if not isinstance(term, dict) or term.get("term_type") != term_type:
            continue
        keys = {
            normalize_term(term.get(field, ""))
            for field in ("raw_term", "normalized_term", "match_key")
        }
        if key in keys:
            terms[index] = {**term, **entry}
            return
    terms.append(entry)


def _manual_key(kind, change, signature):
    return stable_id(f"MANUAL-{kind}", _change_id(change), signature)


def _append_bp(raw, change):
    payload = _payload(change)
    cid = _change_id(change)
    systolic = str(_pick(payload, "systolic", "收缩压", default=""))
    diastolic = str(_pick(payload, "diastolic", "舒张压", default=""))
    parsed = _parse_bp_value(
        _pick(payload, "blood_pressure_value", "血压值", default="")
    )
    if parsed:
        systolic = systolic or parsed[0]
        diastolic = diastolic or parsed[1]
    if not systolic or not diastolic:
        return False
    measurement_time = _pick(
        payload, "measurement_time", "date_time", "具体日期时间"
    )
    measurement_type = _pick(payload, "measurement_type", "测量类型")
    signature = "|".join([systolic, diastolic, str(measurement_time), str(measurement_type)])
    manual_key = _manual_key("BP", change, signature)
    review_status = _pick(
        payload, "review_status", "复核状态", default=MANUAL_REVIEW_STATUS
    )
    source_text = _pick(payload, "source_text", "来源原文")
    context = _pick(payload, "context", "原文片段")
    record = {
        "blood_pressure": {
            "systolic": systolic,
            "diastolic": diastolic,
            "raw": f"{systolic}/{diastolic}mmHg",
        },
        "date_time": measurement_time,
        "date": str(measurement_time)[:10] if measurement_time else "",
        "record_time": _pick(payload, "record_time", "记录时间"),
        "time_source": _pick(payload, "time_source", "时间来源"),
        "time_precision": _pick(payload, "time_precision", "时间精度")
        or (_time_precision(measurement_time) if measurement_time else ""),
        "measurement_type": measurement_type,
        "event_type": _pick(payload, "event_type", "事件类型"),
        "event_time": _pick(payload, "event_time", "事件时间"),
        "relative_time": _pick(payload, "relative_time", "相对时间"),
        "section": _pick(payload, "section", "section_name", "所属章节"),
        "stage": _pick(payload, "stage", "treatment_stage", "治疗阶段"),
        "admission_index": _pick(payload, "admission_index", "第几次入院"),
        "department": _pick(payload, "department", "科室"),
        "review_status": review_status,
        "confidence": _pick(payload, "confidence", "置信度", default=1.0),
        "source_text": source_text,
        "context": context,
        "source_start": None,
        "source_end": None,
        "bp_id": manual_key,
        "is_manually_corrected": 1,
        "_manual_keep": True,
        "manual_change_id": cid,
    }
    fact = {
        "bp_id": manual_key,
        "event_id": None,
        "systolic": systolic,
        "diastolic": diastolic,
        "unit": "mmHg",
        "measurement_time": measurement_time,
        "record_time": record["record_time"],
        "time_precision": record["time_precision"],
        "time_source": record["time_source"],
        "time_confidence": 1.0,
        "event_type": record["event_type"],
        "department": record["department"],
        "source_document_id": _source_document_id(raw),
        "page_number": payload.get("page_number"),
        "source_text": source_text,
        "confidence": record["confidence"],
        "measurement_type": measurement_type,
        "review_status": review_status,
        "source_start": None,
        "source_end": None,
        "original_measurement_time": None,
        "original_value": "",
        "original_time_source": "",
        "original_time_precision": "",
        "original_measurement_type": "",
        "original_event_type": "",
        "original_review_status": "",
        "correction_source": "manual_change",
        "is_manually_corrected": 1,
        "_manual_keep": True,
        "manual_change_id": cid,
    }
    raw.setdefault("blood_pressure_records", []).append(record)
    raw.setdefault("blood_pressures", []).append(fact)
    _suppress_bp_twins(raw, manual_key, systolic, diastolic, measurement_type)
    return True


def _append_diagnosis(raw, change):
    payload = _payload(change)
    cid = _change_id(change)
    name = _pick(
        payload, "normalized_diagnosis", "diagnosis", "name", "content", "诊断内容"
    )
    if not name:
        return False
    raw_name = _pick(payload, "raw_diagnosis", default=name)
    status = _pick(payload, "diagnosis_status", "status", "确定性", default="confirmed")
    dtype = _pick(
        payload, "diagnosis_type", "type", "诊断类型",
        default="progress_note_diagnosis",
    )
    department = _pick(payload, "department", "诊断科室")
    time_value = _pick(payload, "diagnosis_time", "date_time", "具体日期时间")
    evidence = _pick(payload, "evidence_text", "evidence", "诊断依据", default=name)
    signature = "|".join([name, str(department), str(time_value)])
    manual_key = _manual_key("DX", change, signature)
    record = {
        "content": name,
        "normalized_name": name,
        "raw_diagnosis": raw_name,
        "department": department,
        "type": dtype,
        "event_type": _pick(payload, "event_type", "事件类型"),
        "date_time": time_value,
        "date": str(time_value)[:10] if time_value else "",
        "time_source": _pick(payload, "time_source", "时间来源"),
        "time_precision": _pick(payload, "time_precision", "时间精度")
        or (_time_precision(time_value) if time_value else ""),
        "source_section": _pick(payload, "source_section", "来源段落"),
        "certainty": status,
        "evidence": evidence,
        "confidence": _pick(payload, "confidence", "置信度", default=1.0),
        "diagnosis_id": manual_key,
        "_manual_keep": True,
        "manual_change_id": cid,
    }
    fact = {
        "diagnosis_id": manual_key,
        "event_id": None,
        "raw_diagnosis": raw_name,
        "normalized_diagnosis": name,
        "diagnosis_code": "",
        "diagnosis_status": status,
        "diagnosis_type": dtype,
        "diagnosis_time": time_value,
        "time_precision": record["time_precision"],
        "department": department,
        "event_type": record["event_type"],
        "evidence_text": evidence,
        "page_number": payload.get("page_number"),
        "time_source": record["time_source"],
        "confidence": record["confidence"],
        "is_duplicate": 0,
        "is_noise": 0,
        "is_manually_corrected": 1,
        "correction_source": "manual_change",
        "_manual_keep": True,
        "manual_change_id": cid,
    }
    raw.setdefault("diagnoses", []).append(record)
    raw.setdefault("diagnosis_facts", []).append(fact)
    _suppress_diagnosis_twins(raw, manual_key, name, department, time_value)
    return True


def _append_lab(raw, change):
    payload = _payload(change)
    cid = _change_id(change)
    name = _pick(payload, "name", "item_name", "指标名称")
    value = _pick(payload, "value", "数值")
    if not name or not value:
        return False
    unit = _pick(payload, "unit", "单位")
    time_value = _pick(payload, "measurement_time", "date_time", "检测时间")
    signature = "|".join([name, str(value), str(unit), str(time_value)])
    manual_key = _manual_key("LAB", change, signature)
    source_text = _pick(payload, "source_text", "来源片段")
    record = {
        "name": name,
        "value": value,
        "raw_value": _pick(payload, "raw_value", "原始值", default=value),
        "unit": unit,
        "specimen": _pick(payload, "specimen", "样本类型"),
        "date_time": time_value,
        "time_source": _pick(payload, "time_source", "时间来源"),
        "time_precision": _pick(payload, "time_precision", "时间精度")
        or (_time_precision(time_value) if time_value else ""),
        "abnormal_flag": _pick(payload, "abnormal_flag", "异常标记"),
        "reference_range": _pick(payload, "reference_range", "参考范围"),
        "confidence": _pick(payload, "confidence", "置信度", default=1.0),
        "source_text": source_text,
        "source_start": None,
        "source_end": None,
        "lab_id": manual_key,
        "_manual_keep": True,
        "manual_change_id": cid,
    }
    fact = {
        "lab_id": manual_key,
        "event_id": None,
        "name": name,
        "raw_value": record["raw_value"],
        "value": value,
        "unit": unit,
        "specimen": record["specimen"],
        "measurement_time": time_value,
        "time_precision": record["time_precision"],
        "time_source": record["time_source"],
        "abnormal_flag": record["abnormal_flag"],
        "reference_range": record["reference_range"],
        "source_document_id": _source_document_id(raw),
        "event_type": _pick(payload, "event_type", "事件类型"),
        "department": _pick(payload, "department", "科室"),
        "section_name": _pick(payload, "section_name", "所属章节"),
        "source_text": source_text,
        "source_start": None,
        "source_end": None,
        "page_number": payload.get("page_number"),
        "confidence": record["confidence"],
        "is_manually_corrected": 1,
        "correction_source": "manual_change",
        "_manual_keep": True,
        "manual_change_id": cid,
    }
    raw.setdefault("lab_results", []).append(record)
    raw.setdefault("lab_result_facts", []).append(fact)
    _suppress_lab_twins(raw, manual_key, name, value, unit, time_value)
    concept_id = _pick(payload, "standard_concept_id", "标准概念ID")
    loinc_code = _pick(payload, "loinc_code", "LOINC编码")
    if concept_id or loinc_code:
        _inject_lab_concept(
            raw,
            name,
            concept_id,
            _pick(payload, "standard_name", "标准名称"),
            loinc_code,
            _pick(payload, "loinc_title", "LOINC名称"),
        )
    return True


def _suppress_bp_twins(raw, manual_key, systolic, diastolic, measurement_type):
    for record in _items(raw, "blood_pressure_records"):
        if record.get("bp_id") == manual_key:
            continue
        bp = record.get("blood_pressure") or {}
        if (
            str(bp.get("systolic", "")) == str(systolic)
            and str(bp.get("diastolic", "")) == str(diastolic)
            and str(record.get("measurement_type", "")) == str(measurement_type)
        ):
            record["_manual_suppressed"] = True
    for fact in _items(raw, "blood_pressures"):
        if fact.get("bp_id") == manual_key:
            continue
        if (
            str(fact.get("systolic", "")) == str(systolic)
            and str(fact.get("diastolic", "")) == str(diastolic)
            and str(fact.get("measurement_type", "")) == str(measurement_type)
        ):
            fact["_manual_suppressed"] = True


def _suppress_diagnosis_twins(raw, manual_key, name, department, time_value):
    normalized = normalize_diagnosis_name(name)
    for record in _items(raw, "diagnoses"):
        if record.get("diagnosis_id") == manual_key:
            continue
        if (
            _diagnosis_name(record) == normalized
            and str(record.get("department", "")) == str(department)
            and str(record.get("date_time") or record.get("date") or "")
            == str(time_value or "")
        ):
            record["_manual_suppressed"] = True
    for fact in _items(raw, "diagnosis_facts"):
        if fact.get("diagnosis_id") == manual_key:
            continue
        if (
            str(fact.get("normalized_diagnosis", "")) == normalized
            and str(fact.get("department", "")) == str(department)
            and str(fact.get("diagnosis_time", "")) == str(time_value or "")
        ):
            fact["_manual_suppressed"] = True


def _suppress_lab_twins(raw, manual_key, name, value, unit, time_value):
    for record in _items(raw, "lab_results"):
        if record.get("lab_id") == manual_key:
            continue
        if (
            str(record.get("name", "")) == str(name)
            and str(record.get("value", "")) == str(value)
            and str(record.get("unit", "")) == str(unit)
            and str(record.get("date_time", "")) == str(time_value or "")
        ):
            record["_manual_suppressed"] = True
    for fact in _items(raw, "lab_result_facts"):
        if fact.get("lab_id") == manual_key:
            continue
        if (
            str(fact.get("name", "")) == str(name)
            and str(fact.get("value", "")) == str(value)
            and str(fact.get("unit", "")) == str(unit)
            and str(fact.get("measurement_time", "")) == str(time_value or "")
        ):
            fact["_manual_suppressed"] = True


def _append(raw, change, kind):
    if kind == "BP":
        return _append_bp(raw, change)
    if kind == "DIAGNOSIS":
        return _append_diagnosis(raw, change)
    if kind == "LAB":
        return _append_lab(raw, change)
    return False


def apply_manual_changes(result, changes):
    """Apply changes in place and return applied/orphan IDs.

    Changes match by stable ``entity_key`` first, then by ``fallback_key``.
    Unmatched changes are reported as orphans and are never silently dropped.
    """
    if not isinstance(result, dict):
        return {"applied_change_ids": [], "orphan_change_ids": [], "revision": 0}
    raw = result.setdefault("raw", {})
    default_file_name = (
        result.get("file_name")
        or result.get("_file_name")
        or Path(result.get("pdf_path", "")).name
    )
    applied = []
    orphans = []
    revisions = []
    previously_applied = set(result.get("_applied_manual_change_ids", []))

    for change in changes or []:
        if not isinstance(change, dict):
            continue
        cid = _change_id(change)
        if cid is not None and cid in previously_applied:
            continue
        kind = _entity_type(change)
        operation = _operation(change)
        if kind == "PATIENT":
            _apply_patient(raw, change)
            applied.append(cid)
            revisions.append(_revision(change))
            continue
        if kind == "EVENT":
            event = _match_event(raw, change, default_file_name)
            if event is None:
                orphans.append(cid)
                continue
            if operation == "DELETE":
                _suppress(event, change)
            elif operation in ("UPSERT", "UPDATE"):
                _apply_event(event, change)
            else:
                orphans.append(cid)
                continue
            applied.append(cid)
            revisions.append(_revision(change))
            continue
        if kind not in _KIND_INFO:
            orphans.append(cid)
            continue
        if operation == "APPEND":
            if _append(raw, change, kind):
                applied.append(cid)
                revisions.append(_revision(change))
            else:
                orphans.append(cid)
            continue
        record, fact = _match_pair(raw, change, kind, default_file_name)
        if record is None and fact is None:
            orphans.append(cid)
            continue
        if operation == "DELETE":
            _suppress(record, change)
            _suppress(fact, change)
        elif operation in ("UPSERT", "UPDATE"):
            if kind == "BP":
                _apply_bp(record, fact, change)
            elif kind == "DIAGNOSIS":
                _apply_diagnosis(raw, record, fact, change)
            else:
                _apply_lab(raw, record, fact, change)
        else:
            orphans.append(cid)
            continue
        applied.append(cid)
        revisions.append(_revision(change))

    result["_applied_manual_change_ids"] = sorted(
        previously_applied | {item for item in applied if item is not None},
        key=str,
    )
    return {
        "applied_change_ids": applied,
        "orphan_change_ids": orphans,
        "revision": max(revisions or [0]),
    }
