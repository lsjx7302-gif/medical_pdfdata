import hashlib
import re
from difflib import SequenceMatcher
from pathlib import Path

from core.extraction.bp_dedupe import (
    copy_key as bp_copy_key,
    is_copied_narrative,
)
from core.extraction.blood_pressure import (
    is_kept_bp_measurement_type,
    valid_bp,
)
from core.extraction.diagnosis import is_clinical_finding, looks_like_noise_fragment
from core.extraction.doctor import extract_event_doctor
from core.extraction.lab_results import (
    _DATE_TOKEN_RE,
    _nearest_date,
    labeled_event_date,
)
from core.extraction.page_map import (
    page_number_for_position,
    page_ranges,
)
from core.extraction.text import (
    clean_value,
)
from core.extraction.time_binding import (
    extract_datetime,
)
from core.knowledge.manual_corrections import (
    CORRECTION_SOURCE,
    bp_correction_for,
    bp_value_text,
    load_bp_corrections,
)
from core.knowledge.manual_records import (
    MANUAL_REVIEW_STATUS,
    load_bp_additions,
    manual_bp_keys,
)
from core.domain_rules import EVENT_HEADINGS


FACT_VERSION = "v5.0"


def stable_id(prefix, *parts):
    text = "|".join(str(part or "") for part in parts)
    digest = hashlib.sha1(text.encode("utf-8")).hexdigest()[:14].upper()
    return f"{prefix}-{digest}"


def bp_fact_id(source_document_id, index, systolic, diastolic, time_value,
               source_start, source_text):
    return stable_id(
        "BP", source_document_id, index, systolic, diastolic, time_value,
        source_start, (source_text or "")[:80],
    )


def diagnosis_fact_id(source_document_id, index, normalized_name, status,
                      diagnosis_type, diagnosis_time, evidence):
    return stable_id(
        "DX", source_document_id, index, normalized_name, status, diagnosis_type,
        diagnosis_time, (evidence or "")[:80],
    )


def lab_fact_id(source_document_id, index, name, value, unit, date_time,
                source_start):
    return stable_id(
        "LAB", source_document_id, index, name, value, unit, date_time,
        source_start,
    )


def time_precision(value):
    value = str(value or "")
    if re.search(r"\d{1,2}:\d{2}", value):
        return "minute"
    if re.fullmatch(r"20\d{2}", value):
        return "year"
    if re.search(r"20\d{2}-\d{2}-\d{2}", value):
        return "day"
    return "unknown"


def _event_type_from_heading(heading):
    if re.search(r"会诊.*申请|申请.*会诊|邀请会诊|申请会诊", heading):
        return "consultation_request"
    if re.search(r"会诊意见|应诊|完成时间|会诊记录", heading):
        return "consultation_completion"
    if re.search(r"出院", heading):
        return "discharge_record"
    if re.search(r"入院", heading):
        return "admission_record"
    if re.search(r"病程|查房", heading):
        return "progress_note"
    if re.search(r"手术", heading):
        return "operation_record"
    return "medical_record"


def _nearest_department(text, position):
    before = text[max(0, position - 1200):position + 200]
    matches = list(re.finditer(
        r"(?:科室|住院科别|申请科室|邀请会诊科别|会诊医生所在科别|诊疗科室)"
        r"\s*[:：]?\s*([\u4e00-\u9fff]{1,18}科)",
        before,
    ))
    return clean_value(matches[-1].group(1)) if matches else ""


def _event_header_time(text, start, end):
    window = text[max(0, start - 120):min(len(text), end + 120)]
    return extract_datetime(window)


def extract_medical_events(text, source_document_id=""):
    headings = EVENT_HEADINGS
    heading_pattern = re.compile("|".join(re.escape(item) for item in headings))
    anchors = []
    for match in heading_pattern.finditer(text):
        event_time = _event_header_time(text, match.start(), match.end())
        event_start = match.start()
        if event_time:
            prefix = text[max(0, match.start() - 120):match.start()]
            time_match = list(re.finditer(r"20\d{2}.{0,18}?\d{1,2}[:：]\d{1,2}|20\d{2}.{0,12}?\d{1,2}[日号]", prefix))
            if time_match:
                event_start = max(0, match.start() - len(prefix) + time_match[-1].start())
        anchors.append((event_start, match.start(), match.group(0), event_time))

    # Consultation labels often carry the clinically meaningful event time even
    # when the surrounding title is noisy.
    for label, event_type in (
        ("申请时间", "consultation_request"),
        ("应诊时间", "consultation_response"),
        ("完成时间", "consultation_completion"),
    ):
        for match in re.finditer(label + r"\s*[:：]?\s*(.{0,50})", text):
            event_time = extract_datetime(match.group(0))
            if event_time:
                anchors.append((match.start(), match.start(), label, event_time))

    anchors = sorted(dict.fromkeys(anchors), key=lambda item: item[0])
    events = []
    for index, (event_start, heading_start, heading, event_time) in enumerate(anchors):
        next_start = anchors[index + 1][0] if index + 1 < len(anchors) else min(len(text), event_start + 1800)
        raw_text = clean_value(text[event_start:next_start])[:4000]
        explicit_type = {
            "申请时间": "consultation_request",
            "应诊时间": "consultation_response",
            "完成时间": "consultation_completion",
        }.get(heading)
        event_type = explicit_type or _event_type_from_heading(heading)
        event_id = stable_id("E", source_document_id, event_type, event_time, event_start, heading)
        events.append({
            "event_id": event_id,
            "event_type": event_type,
            "event_title": heading,
            "event_start_time": event_time,
            "event_end_time": "",
            "time_precision": time_precision(event_time),
            "department": _nearest_department(text, heading_start),
            "doctor": extract_event_doctor(raw_text) or None,
            "page_start": None,
            "page_end": None,
            "source_document_id": source_document_id,
            "source_start": event_start,
            "source_end": next_start,
            "raw_text": raw_text,
            "confidence": 0.90 if event_time else 0.65,
        })

    if not events and text:
        event_id = stable_id("E", source_document_id, "document", len(text))
        raw_text = clean_value(text[:4000])
        events.append({
            "event_id": event_id,
            "event_type": "document",
            "event_title": "document",
            "event_start_time": "",
            "event_end_time": "",
            "time_precision": "unknown",
            "department": "",
            "doctor": extract_event_doctor(raw_text) or None,
            "page_start": None,
            "page_end": None,
            "source_document_id": source_document_id,
            "source_start": 0,
            "source_end": len(text),
            "raw_text": raw_text,
            "confidence": 0.50,
        })
    return events


def _event_for_position(events, position, event_type="", event_time=""):
    if position is not None:
        for event in events:
            start = event.get("source_start")
            end = event.get("source_end")
            if isinstance(start, int) and isinstance(end, int) and start <= position <= end:
                return event.get("event_id", "")
    if event_time:
        for event in events:
            if event.get("event_start_time") == event_time:
                return event.get("event_id", "")
    if event_type:
        for event in events:
            if event.get("event_type") == event_type:
                return event.get("event_id", "")
    return events[0].get("event_id", "") if events else ""


def _is_duplicate(candidate, existing, text_field):
    same_key = candidate["_dedupe_key"] == existing["_dedupe_key"]
    if not same_key:
        return False
    left = str(candidate.get(text_field, "") or "")
    right = str(existing.get(text_field, "") or "")
    if not left or not right:
        return True
    return SequenceMatcher(None, left, right).ratio() >= 0.85


def _mark_duplicates(items, text_field, copied_field=None):
    canonical = []
    duplicate_groups = {}
    for item in items:
        duplicate_of = next((old for old in canonical if _is_duplicate(item, old, text_field)), None)
        if duplicate_of:
            group_id = duplicate_groups.get(duplicate_of["id"])
            if not group_id:
                group_id = stable_id("G", duplicate_of["_dedupe_key"], duplicate_of["id"])
                duplicate_groups[duplicate_of["id"]] = group_id
                duplicate_of["duplicate_group_id"] = group_id
            item["duplicate_group_id"] = group_id
            item["is_duplicate"] = True
        else:
            item["duplicate_group_id"] = ""
            item["is_duplicate"] = False
            canonical.append(item)
    if copied_field:
        # Report layer drops a copied narrative once a non-copied value with
        # the same value + site exists. The fact layer keeps the row and marks
        # it, so both layers answer "is this a copy?" the same way.
        markers = {}
        for item in items:
            if item.get(copied_field) or item.get("is_duplicate"):
                continue
            markers.setdefault(item.get("_copy_key"), item)
        for item in items:
            if not item.get(copied_field) or item.get("is_duplicate"):
                continue
            duplicate_of = markers.get(item.get("_copy_key"))
            if duplicate_of is None:
                continue
            group_id = duplicate_of.get("duplicate_group_id")
            if not group_id:
                group_id = stable_id("G", duplicate_of["_dedupe_key"], duplicate_of["id"])
                duplicate_of["duplicate_group_id"] = group_id
            item["duplicate_group_id"] = group_id
            item["is_duplicate"] = True
    for item in items:
        item.pop("_dedupe_key", None)
        item.pop("id", None)
        item.pop("_copy_key", None)
        if copied_field:
            item.pop(copied_field, None)
    return items


def build_blood_pressure_facts(raw, events, source_document_id="", file_name=""):
    """Build BP facts for the reported scope only.

    The fact table and the report layer must agree, so both apply the same
    manual corrections and keep only the dynamic-BP values (全天/日间/夜间平均值
    和 动态血压值). Manually corrected facts keep the raw extraction in the
    original_* columns.
    """
    facts = []
    additions = load_bp_additions(file_name) if file_name else []
    records = list(raw.get("blood_pressure_records", []) or [])
    records.extend(additions)
    manual_keys = manual_bp_keys(additions)
    corrections = load_bp_corrections() if file_name else {}
    for index, record in enumerate(records, start=1):
        if not isinstance(record, dict):
            continue
        bp = record.get("blood_pressure", {}) or {}
        if not valid_bp(bp):
            continue
        original_systolic = str(bp.get("systolic", "") or "")
        original_diastolic = str(bp.get("diastolic", "") or "")
        original_value = bp_value_text(bp)
        original_time = record.get("date_time") or record.get("date") or ""
        original_time_precision = (
            record.get("time_precision") or time_precision(original_time)
        )
        original_measurement_type = record.get("measurement_type", "")
        original_time_source = record.get("time_source", "")
        original_event_type = record.get("event_type") or ""
        original_review_status = record.get("review_status", "")

        correction = (
            bp_correction_for(file_name, original_value, corrections)
            if file_name else {}
        )
        systolic_value = original_systolic
        diastolic_value = original_diastolic
        measurement_time = original_time
        time_source = original_time_source
        time_precision_value = original_time_precision
        event_type = original_event_type
        review_status = original_review_status
        measurement_type = original_measurement_type
        if correction:
            measurement_type = correction.get("测量类型", measurement_type)
            measurement_time = correction.get("具体日期时间", measurement_time)
            time_source = correction.get("时间来源", time_source)
            time_precision_value = (
                correction.get("时间精度") or time_precision(measurement_time)
            )
            event_type = correction.get("事件类型", event_type)
            review_status = correction.get("复核状态", review_status)
            if "收缩压" in correction:
                systolic_value = str(correction["收缩压"])
            if "舒张压" in correction:
                diastolic_value = str(correction["舒张压"])
            if "血压值" in correction:
                value_text = str(correction["血压值"]).replace("mmHg", "")
                if "/" in value_text:
                    part_systolic, part_diastolic = value_text.split("/", 1)
                    systolic_value = part_systolic.strip()
                    diastolic_value = part_diastolic.strip()

        if not is_kept_bp_measurement_type(measurement_type):
            continue
        if review_status != MANUAL_REVIEW_STATUS:
            key = (systolic_value, diastolic_value, measurement_type)
            if key in manual_keys:
                continue
        event_id = _event_for_position(
            events,
            record.get("source_start"),
            event_type=event_type,
            event_time=measurement_time,
        )
        source_text = record.get("source_text") or record.get("context", "")
        bp_id = bp_fact_id(
            source_document_id, index, original_systolic, original_diastolic,
            original_time, record.get("source_start"), source_text,
        )
        # Link the raw record to its fact so manual overlays can update both.
        record["bp_id"] = bp_id
        fact = {
            "bp_id": bp_id,
            "event_id": event_id,
            "systolic": systolic_value,
            "diastolic": diastolic_value,
            "unit": "mmHg",
            "measurement_time": measurement_time,
            "record_time": record.get("record_time", ""),
            "time_precision": time_precision_value,
            "time_source": time_source,
            "time_confidence": record.get("location_confidence") or record.get("confidence") or 0,
            "event_type": event_type,
            "department": record.get("department", ""),
            "source_document_id": source_document_id,
            "page_number": record.get("page_number"),
            "source_text": source_text,
            "confidence": record.get("confidence", 0),
            "measurement_type": measurement_type,
            "review_status": review_status,
            "source_start": record.get("source_start"),
            "source_end": record.get("source_end"),
            "original_measurement_time": original_time if correction else None,
            "original_value": original_value if correction else "",
            "original_time_source": original_time_source if correction else "",
            "original_time_precision": original_time_precision if correction else "",
            "original_measurement_type": original_measurement_type if correction else "",
            "original_event_type": original_event_type if correction else "",
            "original_review_status": original_review_status if correction else "",
            "correction_source": CORRECTION_SOURCE if correction else "",
            "is_manually_corrected": 1 if correction else 0,
            "_dedupe_key": (
                systolic_value,
                diastolic_value,
                measurement_time,
                event_type,
                # 动态血压报告里同一天的 全天 和 日间 可能同值（test.pdf 的
                # 163/80），它们是两个不同时段的测量，不是复述副本。
                measurement_type,
            ),
            "_copied_narrative": is_copied_narrative(record),
            "_copy_key": bp_copy_key(record),
            "id": bp_id,
        }
        facts.append(fact)
    return _mark_duplicates(
        facts, "source_text", copied_field="_copied_narrative"
    )


def normalize_diagnosis_name(value):
    text = clean_value(value)
    text = re.sub(r"^(?:考虑|目前考虑|疑似|可能为|可能|不除外|诊断为|诊断|印象)\s*[:：]?", "", text)
    text = re.sub(r"(?:\?|？|待排|可能)$", "", text)
    text = re.split(r"[。；;\n]", text)[0]
    return clean_value(text)[:255]


def diagnosis_status(item):
    certainty = str(item.get("certainty", "") or item.get("diagnosis_status", "")).strip()
    if certainty in {"confirmed", "suspected", "history", "negated", "ruled_out"}:
        return certainty
    text = re.sub(r"\s+", "", str(item.get("content", "") or item.get("evidence", "")))
    if re.search(r"否认|无|未见|未发现|除外", text):
        return "negated"
    if re.search(r"排除|已排除|后排除", text):
        return "ruled_out"
    if re.search(r"病史|既往|既往诊断|既往有", text):
        return "history"
    if re.search(r"考虑|疑似|可能|不除外|待排|\?|？", text):
        return "suspected"
    return "confirmed"


def diagnosis_type(item, status):
    role = str(item.get("diagnosis_role", "") or "").strip()
    if role == "consultation_diagnosis":
        return "consultation_diagnosis"
    if item.get("event_type") == "consultation_request" and status == "suspected":
        return "pre_consultation_diagnosis"
    source_type = str(item.get("type", "") or item.get("source_section", ""))
    if "入院" in source_type:
        return "admission_diagnosis"
    if "出院" in source_type:
        return "discharge_diagnosis"
    if "会诊" in source_type:
        return "consultation_diagnosis"
    if status == "history":
        return "history_diagnosis"
    return "progress_note_diagnosis"


def build_diagnosis_facts(raw, events, source_document_id=""):
    facts = []
    for index, item in enumerate(raw.get("diagnoses", []) or [], start=1):
        if not isinstance(item, dict):
            continue
        raw_name = clean_value(item.get("content", "") or item.get("raw_diagnosis", ""))
        normalized_name = normalize_diagnosis_name(item.get("normalized_name") or raw_name)
        if not raw_name or not normalized_name:
            continue
        status = diagnosis_status(item)
        dtype = diagnosis_type(item, status)
        diagnosis_time = item.get("date_time") or item.get("date") or ""
        event_type = item.get("event_type") or ""
        event_id = _event_for_position(events, None, event_type=event_type, event_time=diagnosis_time)
        evidence = item.get("evidence") or raw_name
        diagnosis_id = diagnosis_fact_id(
            source_document_id, index, normalized_name, status, dtype,
            diagnosis_time, evidence,
        )
        item["diagnosis_id"] = diagnosis_id
        fact = {
            "diagnosis_id": diagnosis_id,
            "event_id": event_id,
            "raw_diagnosis": raw_name[:500],
            "normalized_diagnosis": normalized_name,
            "diagnosis_code": item.get("diagnosis_code", ""),
            "diagnosis_status": status,
            "diagnosis_type": dtype,
            "diagnosis_time": diagnosis_time,
            "time_precision": time_precision(diagnosis_time),
            "department": item.get("department", ""),
            "event_type": event_type,
            "evidence_text": evidence[:1000],
            "page_number": item.get("page_number"),
            "time_source": item.get("time_source", ""),
            "confidence": item.get("confidence", 0.90 if status == "confirmed" else 0.80),
            # Kept rather than dropped: the fact layer is the archive. The flag
            # lets a query exclude non-disease fragments without losing them.
            "is_noise": 1 if looks_like_noise_fragment(normalized_name) else 0,
            # Organ/function descriptions (肝功能异常, 心肌损害) are findings,
            # not independent diseases; the report layer excludes them from
            # diagnosis rows and ICD-11 coding.
            "is_finding": 1 if is_clinical_finding(normalized_name) else 0,
            "_dedupe_key": (normalized_name, status, dtype, diagnosis_time, event_type),
            "id": diagnosis_id,
        }
        facts.append(fact)
    return _mark_duplicates(facts, "evidence_text")


def build_lab_result_facts(raw, events, source_document_id="", file_name="", text=""):
    facts = []
    for index, item in enumerate(raw.get("lab_results", []) or [], start=1):
        if not isinstance(item, dict):
            continue
        name = clean_value(item.get("name", ""))
        value = clean_value(item.get("value", ""))
        if not name or not value:
            continue
        event_id = _event_for_position(events, item.get("source_start"))
        event = next(
            (event for event in events if event.get("event_id") == event_id),
            {},
        )
        date_time = item.get("date_time") or event.get("event_start_time", "")
        time_source = item.get("time_source") or ("医疗事件时间" if date_time else "")
        if not date_time and text:
            event_start = event.get("source_start")
            item_start = item.get("source_start")
            event_text = event.get("raw_text", "") or ""
            relative = None
            if isinstance(event_start, int) and isinstance(item_start, int):
                relative = item_start - event_start
            if relative is not None and relative > 0 and event_text:
                date_time = _nearest_date(event_text, relative, 1200)
                if date_time:
                    time_source = "医疗事件内日期"
            if not date_time and relative is not None and event_text:
                match = _DATE_TOKEN_RE.search(event_text[relative:relative + 300])
                if match:
                    date_time = extract_datetime(match.group(0))
                    if date_time:
                        time_source = "医疗事件内日期"
            if not date_time:
                date_time = labeled_event_date(
                    text, event_start, event.get("event_type")
                )
                if date_time:
                    # The date comes from an explicit OCR label
                    # (入院时间/出院时间/申请时间/完成时间/应诊时间), so it is
                    # not a guess; keep it out of the per-row review queue.
                    time_source = "医疗事件抬头日期"
        lab_id = lab_fact_id(
            source_document_id, index, name, value, item.get("unit", ""),
            date_time, item.get("source_start"),
        )
        item["lab_id"] = lab_id
        facts.append({
            "lab_id": lab_id,
            "event_id": event_id,
            "name": name,
            "raw_value": item.get("raw_value", value),
            "value": value,
            "unit": item.get("unit", ""),
            "specimen": item.get("specimen", ""),
            "measurement_time": date_time,
            "time_precision": time_precision(date_time),
            "time_source": time_source,
            "abnormal_flag": item.get("abnormal_flag", ""),
            "reference_range": item.get("reference_range", ""),
            "source_document_id": source_document_id,
            "event_type": event.get("event_type", ""),
            "department": event.get("department", ""),
            "section_name": event.get("event_title", ""),
            "source_text": item.get("source_text", "")[:500],
            "source_start": item.get("source_start"),
            "source_end": item.get("source_end"),
            "page_number": item.get("page_number"),
            "confidence": item.get("confidence", 0),
            "_dedupe_key": (
                name, value, item.get("unit", ""), date_time,
                event.get("event_type", ""),
            ),
        })
    return facts


def build_standardized_facts(text, raw, pdf_path="", document=None):
    file_name = Path(pdf_path).name if pdf_path else ""
    source_document_id = stable_id("SRC", file_name, len(text), hashlib.sha1(text.encode("utf-8")).hexdigest()[:12])
    source_documents = [{
        "source_document_id": source_document_id,
        "file_name": file_name,
        "pdf_path": str(pdf_path or ""),
        "document_type": "pdf",
        "raw_text_hash": hashlib.sha256(text.encode("utf-8")).hexdigest(),
    }]
    events = extract_medical_events(text, source_document_id=source_document_id)
    blood_pressures = build_blood_pressure_facts(
        raw, events, source_document_id=source_document_id, file_name=file_name
    )
    diagnosis_facts = build_diagnosis_facts(
        raw, events, source_document_id=source_document_id
    )
    lab_result_facts = build_lab_result_facts(
        raw, events, source_document_id=source_document_id,
        file_name=file_name, text=text,
    )

    ranges = page_ranges(document, text) if document else []
    if ranges:
        for event in events:
            event["page_start"] = page_number_for_position(
                ranges, event.get("source_start")
            )
            end = event.get("source_end")
            event["page_end"] = page_number_for_position(
                ranges, end - 1 if isinstance(end, int) and end > 0 else end
            )
        event_pages = {
            event.get("event_id"): event.get("page_start") for event in events
        }
        for record in blood_pressures:
            if record.get("page_number") in (None, ""):
                record["page_number"] = page_number_for_position(
                    ranges, record.get("source_start")
                )
        for item in diagnosis_facts:
            if item.get("page_number") in (None, ""):
                item["page_number"] = event_pages.get(item.get("event_id"))
        for item in lab_result_facts:
            if item.get("page_number") in (None, ""):
                item["page_number"] = page_number_for_position(
                    ranges, item.get("source_start")
                )

    return {
        "fact_processing_version": FACT_VERSION,
        "source_documents": source_documents,
        "medical_events": events,
        "blood_pressures": blood_pressures,
        "diagnosis_facts": diagnosis_facts,
        "lab_result_facts": lab_result_facts,
    }


def attach_fact_identifiers(raw, patient_id, visit_id):
    for collection_name in (
        "source_documents", "medical_events", "blood_pressures",
        "diagnosis_facts", "lab_result_facts",
    ):
        for item in raw.get(collection_name, []) or []:
            if isinstance(item, dict):
                item["patient_id"] = patient_id
                item["visit_id"] = visit_id
    return raw
