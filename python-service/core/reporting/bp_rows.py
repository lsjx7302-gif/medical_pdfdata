"""Blood-pressure report rows, including deduplication and source priority."""

import re
from core.extraction.blood_pressure import (
    dynamic_bp_measurement_type_near,
    is_kept_bp_measurement_type,
    is_reference_blood_pressure,
)
from core.extraction.bp_dedupe import (
    copy_key as _bp_copy_key,
    is_copied_narrative as _bp_is_copied_narrative,
    measurement_site as _bp_measurement_site,
)
from core.extraction.time_binding import extract_datetime
from pathlib import Path
from core.knowledge.manual_records import (
    MANUAL_REVIEW_STATUS,
    load_bp_additions,
    manual_bp_keys,
)
from core.reporting.corrections import _apply_bp_correction, _load_bp_corrections, _resolve_duplicate_result
from core.reporting.labels import _display_identifiers, _record_datetime, _treatment_stage
from core.reporting.source_keys import dump_fact_ids, load_fact_ids, report_source_key


def _bp_is_narrative_monitoring_range_without_explicit_time(item):
    """Detect summary BP ranges that should not borrow nearby chapter times."""
    time_source = str(item.get("time_source", ""))
    if re.search(r"首次病程记录|病程记录|主治医师查房记录|主任医师查房记录|查房记录|入院记录", time_source):
        return False

    section = str(item.get("section", ""))
    text = " ".join(str(item.get(key, "")) for key in (
        "section", "stage", "time_source", "source_text", "context"
    ))
    compact = re.sub(r"\s+", "", text)
    weak_time_source = (
        not time_source
        or bool(re.search(r"章节标签|最近时间|血压前最近时间|来源待确认|未识别|relative_time_expression", time_source))
    )
    narrative_section = section in {
        "诊疗经过", "诊断依据", "辅助检查", "入院诊断", "出院诊断", "现病史"
    } or bool(re.search(r"诊疗经过|诊断依据|依据患儿|请.{0,8}会诊|补充诊断", compact))
    narrative_monitoring = bool(re.search(
        r"(?:入院后|住院期间|院内|治疗期间|依据.{0,12})?"
        r"(?:监测血压|血压波动)(?:波动)?(?:于|在|为)?\d{2,3}",
        compact,
    ))
    explicit_measurement = bool(re.search(r"综合心电监护示|查体(?:BP|血压)|四肢血压|动态血压", compact))
    return weak_time_source and narrative_section and narrative_monitoring and not explicit_measurement


def _bp_is_diagnostic_threshold(item):
    """Return True for BP thresholds quoted as diagnostic criteria, not observations."""
    bp = item.get("blood_pressure", {}) or {}
    systolic = re.sub(r"\s+", "", str(bp.get("systolic", "")))
    diastolic = re.sub(r"\s+", "", str(bp.get("diastolic", "")))
    if not systolic or not diastolic:
        return False
    pair = rf"{re.escape(systolic)}[/／]{re.escape(diastolic)}"
    text = " ".join(str(item.get(key, "")) for key in (
        "section", "stage", "time_source", "source_text", "context"
    ))
    compact = re.sub(r"\s+", "", text)
    return bool(re.search(
        rf"(?:符合|达到)?高血压[^。；;]{{0,30}}[（(]?{pair}(?:mmHg|mmhg)?[）)]?[^。；;]{{0,12}}诊断标准"
        rf"|[（(]?{pair}(?:mmHg|mmhg)?[）)]?[^。；;]{{0,12}}诊断标准",
        compact,
        re.I,
    ))


def _bp_has_explicit_exam_date_anchor(item, date_time=None):
    """True when a BP value should keep a local exam/report date over copied note time."""
    value = date_time if date_time is not None else item.get("date_time") or item.get("date", "")
    if not value or re.search(r"\d{1,2}:\d{2}", str(value)):
        return False
    # Dates inferred from a progress-note header or a record-header field
    # (入院时间/出院时间/记录日期) anchor the enclosing record, not a local exam
    # date printed beside the report; they get their own priority below.
    if str(item.get("time_source", "")) in (
        "dynamic_bp_progress_note_time",
        "dynamic_bp_record_header_time",
    ):
        return False
    text = " ".join(str(item.get(key, "")) for key in (
        "section", "stage", "time_source", "source_text", "context"
    ))
    compact = re.sub(r"\s+", "", text)
    dynamic_or_aux = bool(re.search(r"动态血压|24小时动态|辅助检查|实验室及器械检查|诊疗经过", compact))
    return dynamic_or_aux and bool(re.fullmatch(r"20\d{2}-\d{2}-\d{2}", str(value)))


def _bp_relative_time_text(item):
    for key in ("relative_time", "time_text"):
        value = str(item.get(key, "") or "").strip()
        if value:
            return value
    text = " ".join(str(item.get(key, "")) for key in (
        "section", "stage", "time_source", "source_text", "context"
    ))
    compact = re.sub(r"\s+", "", text)
    for pattern in (
        r"(入院后|住院期间|院内|治疗期间|转入后|转科后|转出后|术后第\d+天|术后|今晨|昨日|复查时)",
        r"(入院时|转入时|转科时|出院时|术前|术中|术后)",
    ):
        match = re.search(pattern, compact)
        if match:
            return match.group(1)
    return ""


def _bp_event_type(relative_time):
    if not relative_time:
        return ""
    if "入院" in relative_time or "住院" in relative_time or "院内" in relative_time:
        return "hospitalization"
    if "转入" in relative_time or "转科" in relative_time or "转出" in relative_time:
        return "transfer"
    if "出院" in relative_time:
        return "discharge"
    if "术" in relative_time:
        return "operation"
    if "复查" in relative_time:
        return "follow_up"
    return "relative_event"


def _bp_time_precision(item, date_time):
    if item.get("time_precision"):
        precision = item.get("time_precision")
        # Older snapshots stored "event" for records whose relative-time
        # expression never resolved to a date. An event time with no date
        # contradicts the 具体日期时间 column, so normalise it here too.
        return "unknown" if (precision == "event" and not date_time) else precision
    if _bp_is_narrative_monitoring_range_without_explicit_time(item):
        return "period"
    if date_time and re.search(r"\d{1,2}:\d{2}", str(date_time)):
        if re.search(r"入院时间|入院日期|转入时间|转科时间|出院时间|手术时间", str(item.get("time_source", ""))):
            return "event"
        return "minute"
    if date_time:
        return "day"
    if _bp_relative_time_text(item):
        return "event"
    return "unknown"


def _bp_source_priority(item):
    """Rank duplicate BP sources; clinical progress notes are authoritative."""
    text = " ".join(str(item.get(key, "")) for key in (
        "section", "stage", "time_source", "context"
    ))
    time_source = str(item.get("time_source", ""))
    if _bp_has_explicit_exam_date_anchor(item):
        return 5
    if _bp_is_copied_narrative(item):
        return 2
    if time_source == "dynamic_bp_progress_note_time":
        return 4
    if time_source == "dynamic_bp_record_header_time":
        return 3
    if re.search(r"首次病程记录|病程记录|主治医师查房记录|主任医师查房记录|查房记录", text):
        return 4
    if re.search(r"入院情况|入院查体|入院时|出院情况|出院查体|出院时|动态血压", text):
        return 3
    if item.get("date_time") or item.get("date"):
        return 2
    return 1


def _recover_bp_records_from_diagnoses(raw):
    """Recover measured BP values lost by OCR validation in diagnosis narratives."""
    recovered = []
    existing = {
        (
            str((item.get("blood_pressure", {}) or {}).get("systolic", "")),
            str((item.get("blood_pressure", {}) or {}).get("diastolic", "")),
        )
        for item in raw.get("blood_pressure_records", []) or []
        if isinstance(item, dict)
    }
    pattern = re.compile(r"血压(?:最高|为|[:：])\s*(\d{2,3})\s*[/／]\s*(\d{2,3})\s*(?:mmHg|mmhg)")
    for diagnosis in raw.get("diagnoses", []) or []:
        if not isinstance(diagnosis, dict):
            continue
        content = str(diagnosis.get("content", ""))
        for match in pattern.finditer(content):
            systolic, diastolic = match.group(1), match.group(2)
            # A PDF line break can drop the first "1" from 110. Repair only
            # in the narrow, clinically consistent "severe/max BP" context.
            if int(systolic) >= 160 and int(diastolic) < 30 and (
                "血压最高" in content and "重度高血压" in content
            ):
                diastolic = f"1{diastolic}"
            if not (50 <= int(systolic) <= 260 and 30 <= int(diastolic) <= 180):
                continue
            if (systolic, diastolic) in existing:
                continue
            nearby = content[max(0, match.start() - 180):match.end() + 80]
            admission_match = re.search(r"第\s*(\d+)\s*次入院", content)
            recovered.append({
                "stage": "入院后",
                "date": extract_datetime(content)[:10],
                "date_time": extract_datetime(content),
                "time_source": "同一病程明确日期",
                "section": "诊疗经过",
                "measurement_type": "患者实测值",
                "review_status": "OCR修正待复核",
                "confidence": 0.70,
                "source_text": match.group(0),
                "admission_index": int(admission_match.group(1)) if admission_match else None,
                "blood_pressure": {
                    "systolic": systolic,
                    "diastolic": diastolic,
                    "raw": f"{systolic}/{diastolic}mmHg",
                },
                "context": nearby,
            })
            existing.add((systolic, diastolic))
    return recovered


def _bp_text(bp):
    if not isinstance(bp, dict):
        return ""
    systolic = bp.get("systolic", "")
    diastolic = bp.get("diastolic", "")
    if not systolic or not diastolic:
        return ""
    return f"{systolic}/{diastolic}mmHg"


def _has_complete_bp_pair(bp):
    if not isinstance(bp, dict):
        return False
    systolic = str(bp.get("systolic", "") or "").strip()
    diastolic = str(bp.get("diastolic", "") or "").strip()
    if not systolic or not diastolic:
        return False
    return bool(re.search(r"\d{2,3}", systolic) and re.search(r"\d{2,3}", diastolic))


def _prepared_bp_row_has_complete_pair(row):
    if not isinstance(row, dict):
        return False
    value = str(row.get("血压值", "") or "").strip()
    systolic = str(row.get("收缩压", "") or "").strip()
    diastolic = str(row.get("舒张压", "") or "").strip()
    if not systolic or not diastolic:
        return False
    if re.search(r"\bSBP\s*\d{2,3}", value, re.I):
        return False
    return "/" in value or "／" in value


def _infer_bp_measurement_type(item):
    """Fill in a missing period label for a dynamic-BP value.

    The extractor already labels dynamic values; this only covers raw records
    that carry a bare "动态血压" marker. The period comes from the nearest
    preceding label in the same sentence, matching the extraction layer.
    """
    existing = item.get("measurement_type", "")
    if existing and existing not in ("动态血压", "动态血压值"):
        return existing
    value = item.get("blood_pressure", {}) or {}
    pair = rf"{re.escape(str(value.get('systolic', '')))}\s*/\s*{re.escape(str(value.get('diastolic', '')))}"
    context = re.sub(r"\s+", "", str(item.get("context", "")))
    match = re.search(pair, context)
    if match:
        inferred = dynamic_bp_measurement_type_near(context, match.start())
        if inferred:
            return inferred
    return existing or "患者实测值"


def _bp_record_datetime(item, raw):
    """Use only the extractor-resolved BP time.

    Time binding belongs in the extraction layer.  The report layer must not
    borrow dates from diagnoses or nearby narrative text, otherwise CSV output
    can silently disagree with the factual BP record and appear fabricated.
    """
    if _bp_is_narrative_monitoring_range_without_explicit_time(item):
        return ""
    if str(item.get("time_source", "")).startswith("dynamic_bp_time_unknown"):
        return ""
    return _record_datetime(item)


def _add_source_id(row, fact_id):
    if not row or not fact_id:
        return
    ids = load_fact_ids(row.get("source_fact_ids_json", ""))
    row["source_fact_ids_json"] = dump_fact_ids(ids + [fact_id])


def _merge_source_ids(row, old_row, visit_id):
    if not old_row:
        return
    ids = load_fact_ids(row.get("source_fact_ids_json", ""))
    ids += load_fact_ids(old_row.get("source_fact_ids_json", ""))
    row["source_fact_ids_json"] = dump_fact_ids(ids)
    if not row.get("source_fact_id") and old_row.get("source_fact_id"):
        row["source_fact_id"] = old_row["source_fact_id"]
    row["source_key"] = report_source_key(visit_id, row.get("source_fact_id"))
    row["_manual_keep"] = bool(row.get("_manual_keep") or old_row.get("_manual_keep"))


def result_to_bp_rows(result):
    result = _resolve_duplicate_result(result)
    raw = result.get("raw", {}) or {}
    patient_id, visit_id = _display_identifiers(result, raw)
    file_name = result.get("file_name", Path(result.get("pdf_path", "")).name)
    rules_file_name = result.get("_canonical_file_name", file_name)
    corrections = _load_bp_corrections()
    rows = []
    seen = {}
    items = [item if isinstance(item, dict) else {} for item in raw.get("blood_pressure_records", []) or []]
    items.extend(_recover_bp_records_from_diagnoses(raw))
    additions = load_bp_additions(rules_file_name)
    items.extend(additions)
    manual_keys = manual_bp_keys(additions)
    confirmed_values = {
        (str(item.get("blood_pressure", {}).get("systolic", "")),
         str(item.get("blood_pressure", {}).get("diastolic", "")))
        for item in items
        if item.get("review_status") == "已确认"
    }
    numeric_occurrences = {}
    non_copied_bp_markers = set()
    for candidate in items:
        if (
            not isinstance(candidate, dict)
            or candidate.get("_manual_suppressed")
            or _bp_is_copied_narrative(candidate)
        ):
            continue
        non_copied_bp_markers.add(_bp_copy_key(candidate))
    for item in items:
        item = item if isinstance(item, dict) else {}
        if item.get("_manual_suppressed"):
            continue
        bp = item.get("blood_pressure", {})
        if not _has_complete_bp_pair(bp):
            continue
        measurement_type = _infer_bp_measurement_type(item)
        if measurement_type == "医院建议/参考值":
            continue
        if item.get("review_status") != MANUAL_REVIEW_STATUS:
            auto_key = (
                str(bp.get("systolic", "")),
                str(bp.get("diastolic", "")),
                str(item.get("measurement_type", "")),
            )
            if auto_key in manual_keys:
                continue
        if item.get("is_reference") is True:
            continue
        if _bp_is_diagnostic_threshold(item):
            continue
        if "is_reference" not in item and is_reference_blood_pressure(item.get("context", "")):
            continue
        value_key = (str(bp.get("systolic", "")), str(bp.get("diastolic", "")))
        site = _bp_measurement_site(item)
        if _bp_is_copied_narrative(item) and _bp_copy_key(item) in non_copied_bp_markers:
            continue
        pair_pattern = rf"(?:BP|血压)\s*[:：]?\s*{re.escape(value_key[0])}\s*[/／]\s*{re.escape(value_key[1])}"
        # When the general BP and one limb have the same number, keep the first
        # occurrence as the general BP and the later occurrence as site BP.
        occurrence = numeric_occurrences.get(value_key, 0)
        if site and occurrence == 0 and re.search(pair_pattern, str(item.get("context", "")), re.I):
            site = ""
        numeric_occurrences[value_key] = occurrence + 1
        if value_key in confirmed_values and item.get("review_status") == "来源待确认":
            continue
        date_time = _bp_record_datetime(item, raw)
        time_key = (
            date_time
            or item.get("relative_time")
            or item.get("time_text")
            or item.get("record_time")
            or ""
        )
        key = (
            str(bp.get("systolic", "")),
            str(bp.get("diastolic", "")),
            site,
            str(time_key),
            str(item.get("event_type", "")),
            str(item.get("admission_index") or ""),
            str(item.get("section", "")),
        )
        stage = item.get("stage", "")
        priority = _bp_source_priority(item)
        replaced_row = None
        if key in seen:
            old_priority, old_time, old_index = seen[key]
            current_type = measurement_type
            average_types = ["\u5168\u5929\u8840\u538b\u5e73\u5747\u503c", "\u65e5\u95f4\u8840\u538b\u5e73\u5747\u503c", "\u591c\u95f4\u8840\u538b\u5e73\u5747\u503c"]
            if current_type in average_types and rows[old_index] is not None:
                old_type = rows[old_index].get("\u6d4b\u91cf\u7c7b\u578b", "")
                if current_type not in old_type:
                    rows[old_index]["\u6d4b\u91cf\u7c7b\u578b"] = f"{old_type}\u3001{current_type}" if old_type else current_type
            # Prefer progress/rounding notes. Within the same source class,
            # keep the newer explicit note instead of an older narrative copy.
            if priority < old_priority or (priority == old_priority and date_time <= old_time):
                current_type = measurement_type
                average_types = ["\u5168\u5929\u8840\u538b\u5e73\u5747\u503c", "\u65e5\u95f4\u8840\u538b\u5e73\u5747\u503c", "\u591c\u95f4\u8840\u538b\u5e73\u5747\u503c"]
                if current_type in average_types and rows[old_index] is not None:
                    old_type = rows[old_index].get("\u6d4b\u91cf\u7c7b\u578b", "")
                    if current_type not in old_type:
                        rows[old_index]["\u6d4b\u91cf\u7c7b\u578b"] = f"{old_type}\u3001{current_type}" if old_type else current_type
                _add_source_id(rows[old_index], item.get("bp_id"))
                continue
            replaced_row = rows[old_index]
            rows[old_index] = None
        seen[key] = (priority, date_time, len(rows))
        relative_time = _bp_relative_time_text(item)
        time_precision = _bp_time_precision(item, date_time)
        time_source = item.get("time_source", "")
        if time_precision == "period" and not date_time:
            time_source = "relative_time_expression"
        row = {
            "\u6587\u4ef6\u540d": file_name,
            "患者内部编号": patient_id,
            "本次住院编号": visit_id,
            "脱敏住院号": raw.get("masked_identifier") if raw.get("masked_identifier") not in (None, "", "未提及") else "未提及",
            "脱敏姓名": raw.get("masked_name") or raw.get("name", ""),
            "\u5177\u4f53\u65e5\u671f\u65f6\u95f4": date_time,
            "\u8bb0\u5f55\u65f6\u95f4": item.get("record_time", ""),
            "\u65f6\u95f4\u6765\u6e90": time_source,
            "时间精度": time_precision,
            "原始时间表达": item.get("time_text") or relative_time,
            "时间开始": item.get("time_start", ""),
            "时间结束": item.get("time_end", ""),
            "事件类型": item.get("event_type") or _bp_event_type(relative_time),
            "事件时间": item.get("event_time") if time_precision == "event" else item.get("event_time", ""),
            "相对时间": item.get("relative_time") or relative_time,
            "\u6240\u5c5e\u7ae0\u8282": item.get("section") or item.get("stage", ""),
            "\u6d4b\u91cf\u7c7b\u578b": measurement_type,
            "\u6cbb\u7597\u9636\u6bb5": _treatment_stage(item),
            "\u7f6e\u4fe1\u5ea6": item.get("confidence", ""),
            "\u590d\u6838\u72b6\u6001": item.get("review_status", "\u5f85\u590d\u6838"),
            "\u6765\u6e90\u539f\u6587": item.get("source_text", ""),
            "\u7b2c\u51e0\u6b21\u5165\u9662": item.get("admission_index") or "",
            "\u8840\u538b\u503c": _bp_text(bp),
            "\u6536\u7f29\u538b": bp.get("systolic", ""),
            "\u8212\u5f20\u538b": bp.get("diastolic", ""),
            "\u539f\u6587\u7247\u6bb5": item.get("context", ""),
            "source_fact_id": item.get("bp_id", ""),
            "source_fact_ids_json": dump_fact_ids([item.get("bp_id")]),
            "source_key": report_source_key(visit_id, item.get("bp_id")),
            "_manual_keep": bool(item.get("_manual_keep")),
        }
        if replaced_row is not None:
            _merge_source_ids(row, replaced_row, visit_id)
        row = _apply_bp_correction(row, rules_file_name, corrections)
        if _bp_is_narrative_monitoring_range_without_explicit_time(item) and not row.get("具体日期时间"):
            if row.get("时间来源") in ("", "未识别", "relative_time_expression"):
                row["时间来源"] = "relative_time_expression"
            row["时间精度"] = "period"
            if not row.get("相对时间"):
                row["相对时间"] = _bp_relative_time_text(item)
            if not row.get("原始时间表达"):
                row["原始时间表达"] = row.get("相对时间", "")
            if not row.get("事件类型"):
                row["事件类型"] = _bp_event_type(row.get("相对时间", ""))
        if site:
            row["\u6d4b\u91cf\u7c7b\u578b"] = f"\u56db\u80a2\u8840\u538b\uff08{site}\uff09"
            bp_display = row["\u8840\u538b\u503c"]
            row["\u8840\u538b\u503c"] = f"{site}\uff1a{bp_display}"
            row = _apply_bp_correction(row, rules_file_name, corrections)
        rows.append(row)
    rows = [_apply_bp_correction(row, rules_file_name, corrections) for row in rows if row is not None]
    for row in rows:
        if row.get("\u6d4b\u91cf\u7c7b\u578b") == "\u5168\u5929\u8840\u538b\u5e73\u5747\u503c\u3001\u65e5\u95f4\u8840\u538b\u5e73\u5747\u503c":
            row["\u6d4b\u91cf\u7c7b\u578b"] = "\u5168\u5929\u8840\u538b\u5e73\u5747\u503c"
    average_rows = [row for row in rows if row.get("测量类型") in ("全天血压平均值", "日间血压平均值", "夜间血压平均值")]
    has_day = any(row.get("测量类型") == "日间血压平均值" for row in average_rows)
    all_day = next((row for row in average_rows if row.get("测量类型") == "全天血压平均值"), None)
    if all_day and not has_day and re.search(r"日间|白天", all_day.get("原文片段", "")):
        all_day["测量类型"] = "全天血压平均值、日间血压平均值"
    for row in rows:
        measurement_type = row.get("测量类型", "")
        if "血压平均值" in measurement_type and "患者实测值" in measurement_type:
            row["测量类型"] = "、".join(
                part for part in measurement_type.split("、") if part != "患者实测值"
            )
    # 报表层（CSV、clinical_indicator）与事实表同口径：只输出动态血压报告里的
    # 全天/日间/夜间平均值，以及未分时段细分的动态血压值；单次实测、血压范围、
    # 四肢血压、入院查体血压和最大值仍保留在 output/json 的原始抽取结果里。
    rows = [
        row for row in rows
        if is_kept_bp_measurement_type(row.get("测量类型", ""))
        or row.get("_manual_keep")
    ]
    bp_type_order = {
        "全天血压平均值": 0,
        "日间血压平均值": 1,
        "夜间血压平均值": 2,
        "起床后清醒血压平均值": 3,
    }
    for row in rows:
        row.pop("_manual_keep", None)
    return sorted(
        rows,
        key=lambda row: (
            row.get("具体日期时间", "") or "9999-99-99",
            bp_type_order.get(row.get("测量类型", ""), 9),
        ),
    )
