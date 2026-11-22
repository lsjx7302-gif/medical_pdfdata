"""Blood-pressure parsing, filtering, time classification and record extraction."""

import re

from core.extraction.sections import bp_stage_context, classify_bp_stage, locate_bp_section, nearest_admission_index, nearest_department
from core.extraction.text import clean_value
from core.extraction.time_binding import _historical_admission_anchor, event_type_from_relative_time, extract_bp_datetime, extract_datetime, extract_datetime_info, extract_relative_time_text, iter_datetime_tokens, nearest_labeled_datetime, resolve_history_bp_time
from core.domain_rules import PROGRESS_NOTE_HEADINGS


# 报表层（CSV、clinical_indicator）和事实表（blood_pressure）只保留动态血压报告
# 里的这四类值。单次实测、血压范围、四肢血压、入院查体血压、最大值/极值以及
# 医院建议值都不进入这两层，只在 output/json 里保留原始抽取结果。
KEPT_BP_MEASUREMENT_TYPES = (
    "动态血压值",
    "日间血压平均值",
    "夜间血压平均值",
    "全天血压平均值",
)


def is_kept_bp_measurement_type(measurement_type):
    """Return True when a measurement type is inside the reported BP scope."""
    compact = re.sub(r"\s+", "", str(measurement_type or ""))
    if not compact:
        return False
    parts = [part for part in re.split(r"[、,，/]", compact) if part]
    return any(part in KEPT_BP_MEASUREMENT_TYPES for part in parts)


def parse_bp(text):
    """解析 120/80、130-85、收缩压/舒张压 等常见血压写法。"""
    if not text:
        return {"systolic": "", "diastolic": "", "raw": ""}

    match = re.search(
        r"(\d{2,3})(?:\s*-\s*(\d{2,3}))?\s*[/／\\]\s*(\d{2,3})(?:\s*-\s*(\d{2,3}))?\s*(?:mmHg|mmhg)?",
        text,
    )
    if match:
        systolic = match.group(1)
        diastolic = match.group(3)
        if match.group(2):
            systolic = f"{match.group(1)}-{match.group(2)}"
        if match.group(4):
            diastolic = f"{match.group(3)}-{match.group(4)}"

        return {
            "systolic": systolic,
            "diastolic": diastolic,
            "raw": match.group(0)
        }

    match = re.search(
        r"收缩压\s*[:：]?\s*(\d{2,3})\s*(?:mmHg|mmhg)?.{0,20}?舒张压\s*[:：]?\s*(\d{2,3})",
        text,
        re.S,
    )
    if match:
        return {
            "systolic": match.group(1),
            "diastolic": match.group(2),
            "raw": match.group(0).strip()
        }

    match = re.search(r"(?:血压|BP|bp)\s*[:：]?\s*(\d{2,3})\s*-\s*(\d{2,3})\s*(?:mmHg|mmhg)?", text)
    if match:
        return {
            "systolic": match.group(1),
            "diastolic": match.group(2),
            "raw": match.group(0).strip()
        }

    return {"systolic": "", "diastolic": "", "raw": ""}


def valid_bp(bp):
    if not isinstance(bp, dict) or not bp.get("systolic") or not bp.get("diastolic"):
        return False

    def first_number(value):
        match = re.search(r"\d{2,3}", str(value))
        return int(match.group(0)) if match else 0

    systolic = first_number(bp["systolic"])
    diastolic = first_number(bp["diastolic"])
    return 50 <= systolic <= 260 and 30 <= diastolic <= 180 and systolic > diastolic


def is_reference_blood_pressure(text):
    """Return True for an advised/target BP, rather than an observed reading."""
    if not text:
        return False
    compact = re.sub(r"\s+", "", str(text)).replace("／", "/").replace("\\", "/")
    patterns = [
        r"(?:建议|医嘱|出院医嘱|嘱|要求|需|注意事项|健康宣教)[^。；;\n]{0,140}"
        r"(?:目标血压|血压目标|理想血压|监测血压|反复高于|反复低于|高于|低于|超过|不超过|控制在|控制至|维持在)"
        r"[^。；;\n]{0,60}\d{2,3}\s*[/\-]\s*\d{2,3}",
        r"(?:目标血压|血压目标|理想血压|参考血压|血压参考值|正常血压(?:值|范围))"
        r"[^。；;\n]{0,40}\d{2,3}\s*[/\-]\s*\d{2,3}",
        r"(?:如|若|如果)[^。；;\n]{0,40}(?:反复)?(?:血压)?(?:高于|低于|超过|达到|不超过)"
        r"[^。；;\n]{0,20}\d{2,3}\s*[/\-]\s*\d{2,3}",
        r"(?:建议|嘱|要求|需|继续|定期)(?:[^。；;]{0,30})监测血压",
        r"每日(?:早中晚|早、?中、?晚|\d+次)?(?:[^。；;]{0,20})监测血压",
        r"监测血压(?:、心率)?并记录",
        r"目标血压(?:值|范围)?(?:为|是|控制在|应低于|不超过|[:：])?",
        r"血压(?:控制)?目标(?:值|范围)?(?:为|是|[:：])?",
        r"(?:如|若)(?:反复)?(?:测得)?血压(?:高于|低于|超过|达到)",
        r"(?:如|若)(?:反复)?(?:高于|低于|超过)\d{2,3}\s*[/\-]\s*\d{2,3}",
        r"监测血压[^。；;]{0,50}(?:反复)?(?:高于|低于|超过|达到|不超过)\d{2,3}\s*[/\-]\s*\d{2,3}",
        r"反复(?:高于|低于|超过)\d{2,3}\s*[/\-]\s*\d{2,3}",
        r"(?:建议|嘱|要求|应|需)[^。；;]{0,30}血压[^。；;]{0,12}(?:控制|维持)(?:在|于|至|为|到)?",
        r"(?:建议|嘱|要求|应|需)[^。；;]{0,30}(?:控制|维持)血压",
        r"(?:目标|理想)血压|血压(?:控制)?(?:目标|理想值)",
        r"参考血压|血压参考值|正常血压(?:值|范围)",
    ]
    return any(re.search(pattern, compact) for pattern in patterns)


def is_narrative_monitoring_range_without_explicit_bp_time(context, section="", time_source=""):
    """Return True when a summary BP range should keep an unknown time."""
    if not context:
        return False
    if re.search(r"首次病程记录|病程记录|主治医师查房记录|主任医师查房记录|查房记录|入院记录", str(time_source)):
        return False
    compact = re.sub(r"\s+", "", f"{section} {time_source} {context}")
    weak_time_source = (
        not time_source
        or bool(re.search(r"章节标签|最近时间|血压前最近时间|来源待确认|未识别|relative_time_expression", str(time_source)))
    )
    narrative_section = str(section) in {
        "诊疗经过", "诊断依据", "辅助检查", "入院诊断", "出院诊断", "现病史"
    } or bool(re.search(r"诊疗经过|诊断依据|依据患儿|请.{0,8}会诊|补充诊断", compact))
    narrative_monitoring = bool(re.search(
        r"(?:入院后|住院期间|院内|治疗期间|依据.{0,12})?"
        r"(?:监测血压|血压波动)(?:波动)?(?:于|在|为)?\d{2,3}",
        compact,
    ))
    explicit_measurement = bool(re.search(r"综合心电监护示|查体(?:BP|血压)|四肢血压|动态血压", compact))
    return weak_time_source and narrative_section and narrative_monitoring and not explicit_measurement


def bp_time_precision(date_time, context="", section="", time_source=""):
    if is_narrative_monitoring_range_without_explicit_bp_time(context, section, time_source):
        return "period"
    if date_time and re.search(r"\d{1,2}:\d{2}", str(date_time)):
        if re.search(r"入院时间|入院日期|转入时间|转科时间|出院时间|手术时间", str(time_source)):
            return "event"
        return "minute"
    if date_time:
        return "day"
    # A relative-time expression ("入院后第3天") without a resolved date is not
    # an event time we can report; the value and its event_type still carry the
    # reference, so the precision must say "unknown" rather than claim a time.
    return "unknown"


def _bp_label_context(context, bp):
    """Return the part of the classification window that precedes the value.

    Dynamic-BP reports always print the period label before its value. A
    "24小时/白天/夜间" that only appears after the value belongs to something else
    quoted in the same sentence, e.g. "最高可达140/98mmHg，……查24小时动态血压示
    白天血压最大值144/94mmHg". Without this, such a narrative value would be
    typed as a dynamic average.
    """
    compact = re.sub(r"\s+", "", str(context or ""))
    systolic = re.sub(r"\s+", "", str((bp or {}).get("systolic", "")))
    diastolic = re.sub(r"\s+", "", str((bp or {}).get("diastolic", "")))
    if not systolic or not diastolic:
        return compact
    match = re.search(rf"{re.escape(systolic)}[/／]{re.escape(diastolic)}", compact)
    return compact[:match.start()] if match else compact


def classify_blood_pressure_record(bp, context, stage, date_time, reference_context=None):
    context = context or ""
    compact = re.sub(r"\s+", "", context)
    labels = _bp_label_context(compact, bp)
    if is_reference_blood_pressure(reference_context if reference_context is not None else context):
        return "医院建议/参考值", "待复核", 0.35
    if "起床后清醒" in labels:
        return "起床后清醒血压平均值", "待复核", 0.70
    if "夜间睡眠" in labels or "夜间平均血压" in labels:
        return "夜间血压平均值", "待复核", 0.70
    if "白天清醒" in labels or "日间" in labels or "日间平均血压" in labels:
        return "日间血压平均值", "待复核", 0.70
    if "24小时" in labels or "全天平均血压" in labels or "全日血压平均值" in labels or "全日平均血压" in labels:
        return "全天血压平均值", "待复核", 0.70
    if "夜间血压平均值" in labels:
        return "夜间血压平均值", "待复核", 0.70
    if "日间血压平均值" in labels:
        return "日间血压平均值", "待复核", 0.70
    if "全天血压平均值" in labels:
        return "全天血压平均值", "待复核", 0.70
    if "动态血压" in labels or "24小时动态" in labels or re.search(r"ABPM", labels, re.I):
        return "动态血压值", "待复核", 0.65
    if "波动" in context or "范围" in context or "-" in str(bp.get("systolic", "")):
        return "血压范围", "待复核", 0.70
    if not date_time:
        return "患者实测值", "时间待确认", 0.55
    if stage == "来源待确认":
        return "患者实测值", "来源待确认", 0.75
    return "患者实测值", "已确认", 0.95


def _bp_classification_context(text, start, end, before=180, after=100):
    """Return the sentence-level window around a BP value for classification.

    A value in a narrative paragraph must not inherit "夜间/白天/24小时" from
    the dynamic-BP report quoted in the sentence before it, so the window is cut
    at the nearest sentence boundary on both sides.
    """
    window_start = max(0, start - before)
    fragment = text[window_start:min(len(text), end + after)]
    offset = start - window_start
    last_boundary = max(fragment.rfind(mark, 0, offset) for mark in ("。", "；", ";", "\n"))
    if last_boundary >= 0:
        fragment = fragment[last_boundary + 1:]
        offset -= last_boundary + 1
    forward_boundaries = [
        position for position in (
            fragment.find("。", offset),
            fragment.find("；", offset),
            fragment.find(";", offset),
            fragment.find("\n", offset),
        )
        if position >= 0
    ]
    if forward_boundaries:
        fragment = fragment[:min(forward_boundaries) + 1]
    return clean_value(fragment)


def is_dynamic_bp_context(text):
    compact = re.sub(r"\s+", "", str(text or ""))
    return bool(re.search(
        r"动态血压|24小时动态|24小时[:：]|全天|全日|白天清醒|日间|夜间睡眠|起床后清醒|"
        r"收缩压和舒张压均值|收缩压和舒张压平均值|昼夜节律|ABPM",
        compact,
        re.I,
    ))


# 动态血压报告里每个数值前面的时段标签。取“最靠近数值”的那个标签，而不是
# 整段里最先命中的关键词，否则上一篇病程里的“夜间/白天”会被带到别的数值上。
_DYNAMIC_PERIOD_LABELS = (
    (r"起床后(?:清醒|清晨)?|清晨|晨起", "起床后清醒血压平均值"),
    (r"夜间(?:睡眠)?(?:时段)?|睡眠时段", "夜间血压平均值"),
    (r"白天(?:清醒)?(?:时段)?|日间(?:血压)?", "日间血压平均值"),
    (r"24小时|全天|全日", "全天血压平均值"),
)

# “白天血压最大值 144/94mmHg”这类极值同样属于动态血压报告，但不是平均值，
# 单独命名后由报告范围过滤掉。
_DYNAMIC_MAXIMA_LABEL = r"最大(?:值)?|最高(?:值)?|最低(?:值)?|极值"

_DYNAMIC_MAXIMA_TYPES = {
    "起床后清醒血压平均值": "起床后血压最大值",
    "夜间血压平均值": "夜间血压最大值",
    "日间血压平均值": "白天血压最大值",
    "全天血压平均值": "全天血压最大值",
}

_DYNAMIC_LABEL_WINDOW = 40


def dynamic_bp_measurement_type_near(text, position, window=_DYNAMIC_LABEL_WINDOW):
    """Bind a dynamic-BP value to the nearest preceding period label.

    Only the same sentence counts, and only within ``window`` characters of the
    value; anything further away belongs to another record. Returns "" when no
    label is close enough, so the caller keeps the general classification
    instead of inheriting a label from a neighbouring sentence.
    """
    fragment = re.sub(r"\s+", "", str(text or "")[max(0, position - 200):position])
    last_boundary = max(fragment.rfind(mark) for mark in ("。", "；", ";", "\n"))
    if last_boundary >= 0:
        fragment = fragment[last_boundary + 1:]
    fragment = fragment[-window:]

    label_end = -1
    measurement_type = ""
    for pattern, name in _DYNAMIC_PERIOD_LABELS:
        for match in re.finditer(pattern, fragment):
            if match.start() >= label_end:
                label_end = match.end()
                measurement_type = name
    if not measurement_type:
        return ""
    if re.search(_DYNAMIC_MAXIMA_LABEL, fragment[label_end:label_end + 12]):
        return _DYNAMIC_MAXIMA_TYPES.get(measurement_type, measurement_type)
    return measurement_type


# OCR 常把 mmHg 写成 mmHgs/mmHs/mmkHg，单位尾部字母不能卡死整段匹配。
_BP_UNIT = r"(?:mm\s*hg[s]?|mm\s*hs|mm\s*khg)"

_DYNAMIC_HEADER = re.compile(r"动态血压|ABPM", re.I)

_DYNAMIC_HEADER_PERIODS = (
    (r"24\s*小时|全天|全日", "全天血压平均值"),
    (r"白天|日间", "日间血压平均值"),
    (r"夜间|睡眠", "夜间血压平均值"),
)

_DYNAMIC_HEADER_WINDOW = 300


_RECORD_HEADER_AFTER_DATE = re.compile(
    r"^\s*(?:\d{1,2}\s*[:：]\s*\d{2}(?:\s*[:：]\s*\d{2})?\s*)?"
    r"(?:再次?入院记录|出院记录|转入记录|转出记录|会诊记录|手术记录|死亡记录|"
    r"主任医师查房记录|主治医师查房记录|首次病程记录|查房记录|病程记录|"
    r"入院|住院|记录|病史)"
)
_SENTENCE_END_MARKS = "。；;"

# 记录文书标题。动态血压值只在这些文书内部，日期也只能从当前文书里取。
_SECTION_TITLES = (
    "再次入院记录", "入院记录", "出院记录", "转入记录",
    "转出记录", "会诊记录", "手术记录", "死亡记录",
)
_PROGRESS_HEADING_CANDIDATES = tuple(sorted(PROGRESS_NOTE_HEADINGS, key=len, reverse=True))

# 文书抬头字段。它们描述的是整份记录的入院/出院/记录时间，不是动态血压的
# 测量时间，只能作为推定日期。完成时间只在会诊记录里才属于当前文书。
_RECORD_DATE_LABELS = (
    "记录日期", "记录时间", "出院时间", "出院日期",
    "入院时间", "入院日期", "检查时间", "检查日期",
    "报告时间", "报告日期",
)
_CONSULTATION_DATE_LABELS = ("会诊时间", "会诊日期", "完成时间")

# A date that is the value of one of these labels is a record-header field, not
# an examination date printed beside the report. ``完成时间`` is included here
# because outside a consultation it belongs to a quoted consultation record.
_ADMIN_TIME_LABEL_BEFORE_DATE = re.compile(
    r"(?:记录日期|记录时间|出院时间|出院日期|入院时间|入院日期|"
    r"检查时间|检查日期|报告时间|报告日期|会诊时间|会诊日期|完成时间)"
    r"\s*[:：]?\s*$"
)


def nearest_datetime_info(text, position, before=200, after=60):
    """Return ``(value, ocr_repaired)`` for the date closest to ``position``.

    ``extract_datetime`` returns the first date it sees. In a dynamic-BP
    sentence that follows another dated line ("2026-05-11 入院记录 …（2026-05-04
    赞皇县中医院）…") the first one is the wrong anchor; the nearest preceding
    date is the examination date printed next to the report.

    A date bound to a record/progress-note header ("2026-05-0110:40 主任医师
    查房记录") is the note's own date, not an examination date, and a date past a
    sentence-ending mark belongs to another sentence. The window is wide enough
    to reach the printed date from every value in a report that lists the
    whole-day, daytime and nighttime averages in one sentence (test9.pdf: up to
    148 characters). OCR-damaged dates ("2O26-O5-O4") are repaired inside date
    tokens only.
    """
    source = str(text or "")
    window_start = max(0, position - before)
    window = source[window_start:min(len(source), position + after)]
    local_position = position - window_start
    preceding = []
    following = []
    for start, end, parsed, repaired in iter_datetime_tokens(window):
        if end <= local_position:
            trailing = window[end:end + 32]
            trailing = re.sub(r"^[\s\"'“”‘’·、,，:：\-—]+", "", trailing)
            if _RECORD_HEADER_AFTER_DATE.match(trailing):
                continue
            if _ADMIN_TIME_LABEL_BEFORE_DATE.search(window[max(0, start - 16):start]):
                continue
            if any(mark in window[end:local_position] for mark in _SENTENCE_END_MARKS):
                continue
            preceding.append((start, parsed, repaired))
        elif start >= local_position:
            if any(mark in window[local_position:start] for mark in _SENTENCE_END_MARKS):
                continue
            following.append((start, parsed, repaired))
    if preceding:
        _, parsed, repaired = max(preceding)
        return parsed, repaired
    if following:
        _, parsed, repaired = min(following)
        return parsed, repaired
    return "", False


def nearest_datetime(text, position, before=200, after=60):
    """Return the date closest to ``position`` inside the report sentence."""
    return nearest_datetime_info(text, position, before, after)[0]


def dynamic_bp_type_for_position(text, position):
    """Return the measurement type of a dynamic-BP value split across clauses.

    Split averages ("收缩压平均125mmHg……舒张压平均78mmHg") have no slash pair, so
    the period label may sit on the report header of the previous sentence
    ("24小时动态血压监测：…。收缩压平均…"). Bind the near label first; otherwise
    read the closest preceding dynamic-BP header. A header with no period word
    yields 动态血压值, the category for a whole-record value that is not split by
    period.
    """
    label = dynamic_bp_measurement_type_near(text, position)
    if label:
        return label
    before = str(text or "")[:position]
    headers = list(_DYNAMIC_HEADER.finditer(before))
    if not headers:
        return ""
    header = headers[-1]
    if position - header.end() > _DYNAMIC_HEADER_WINDOW:
        return ""
    around = before[max(0, header.start() - 12):header.end() + 20]
    for pattern, name in _DYNAMIC_HEADER_PERIODS:
        if re.search(pattern, around):
            return name
    return "动态血压值"


def _is_progress_note_header(text, start, heading):
    """True for a repeated page banner such as '病程记录姓名：…'."""
    trailing = text[start + len(heading):start + len(heading) + 12]
    return bool(re.match(r"^\s*(?:姓\s*名|性\s*别)", trailing))


def _heading_datetime(text, start, end):
    """Return ``(value, ocr_repaired)`` for the date printed with a heading.

    Most notes print "2026-05-03 09:57 主任医师查房记录" — date before the
    heading. 首次病程记录 prints it after ("首次病程记录\\n2026-05-01 11:25").
    """
    left = max(0, start - 40)
    before = text[left:start]
    best = None
    for token_start, token_end, value, repaired in iter_datetime_tokens(before):
        if start - (left + token_end) <= 24:
            best = (token_start, token_end, value, repaired)
    if best:
        return best[2], best[3]
    after = text[end:min(len(text), end + 40)]
    for token_start, _token_end, value, repaired in iter_datetime_tokens(after):
        if token_start <= 24:
            return value, repaired
    return "", False


def _record_title_hits(text, position):
    """Return ``(start, title)`` for record-document titles before ``position``."""
    hits = []
    for title in _SECTION_TITLES:
        start = 0
        while True:
            index = text.find(title, start, position)
            if index < 0:
                break
            start = index + 1
            if title == "入院记录" and text[max(0, index - 2):index] == "再次":
                continue
            hits.append((index, title))
    hits.sort()
    return hits


def _nearest_record_title_start(text, position):
    hits = _record_title_hits(text, position)
    return hits[-1][0] if hits else -1


def _enclosing_record_section(text, position):
    """Return ``(section_start, title)`` of the record that encloses ``position``.

    A long 出院记录 repeats its title as a page banner ("出院记录\\n(一式两份…")
    and its 入院时间/出院时间 fields sit on the first page, before the last
    banner. Walking back past repeated banners of the same title keeps those
    fields inside the section.
    """
    hits = _record_title_hits(text, position)
    if not hits:
        return -1, ""
    title = hits[-1][1]
    section_start = 0
    for index, hit_title in reversed(hits[:-1]):
        if hit_title != title:
            section_start = index + len(hit_title)
            break
    return section_start, title


def _progress_note_date(text, position):
    """Return ``(value, ocr_repaired)`` for the progress note enclosing ``position``.

    The enclosing note is the latest date-bearing progress heading before the
    value, provided no record-document title (入院记录/出院记录/…) has started
    after it. Page banners and headings without a nearby date (a heading quoted
    in narrative text) are skipped.
    """
    record_title_start = _nearest_record_title_start(text, position)
    best = None
    for heading in _PROGRESS_HEADING_CANDIDATES:
        start = 0
        while True:
            index = text.find(heading, start, position)
            if index < 0:
                break
            start = index + 1
            if index < record_title_start:
                continue
            if _is_progress_note_header(text, index, heading):
                continue
            value, repaired = _heading_datetime(text, index, index + len(heading))
            if not value:
                continue
            if best is None or index > best[0]:
                best = (index, value, repaired)
    if not best:
        return "", False
    return best[1], best[2]


def _record_header_date(text, position):
    """Return ``(value, ocr_repaired, title)`` for a labeled date in the record.

    Only labels before the value and inside the enclosing record are considered;
    the closest one wins. ``完成时间`` belongs to the enclosing record only for
    会诊记录 (other documents use it for a consultation quoted in the text).
    """
    section_start, title = _enclosing_record_section(text, position)
    if section_start < 0:
        return "", False, ""
    window = text[section_start:position]
    labels = list(_RECORD_DATE_LABELS)
    if title == "会诊记录":
        labels.extend(_CONSULTATION_DATE_LABELS)
    candidates = []
    for label in labels:
        for match in re.finditer(rf"{label}\s*[:：]?\s*", window):
            segment_start = match.end()
            value, repaired = extract_datetime_info(window[segment_start:segment_start + 60])
            if not value:
                continue
            absolute = section_start + match.start()
            candidates.append((position - absolute, absolute, label, value, repaired))
    if not candidates:
        return "", False, title
    _, _, label, value, repaired = min(candidates, key=lambda item: item[0])
    return value, repaired, title


def dynamic_bp_date_resolution(text, position):
    """Resolve the measurement date of one dynamic-BP value.

    Priority, following what the paper record actually supports:

    1. the examination date printed beside the report ("(2026-05-04 赞皇县中医院)");
    2. the enclosing progress-note header ("2026-05-03 09:57 主任医师查房记录");
    3. a labeled date of the enclosing record (记录日期/入院时间/出院时间/…);
    4. unknown.

    Repeated page-header dates ("病程记录姓名：…") never anchor a measurement.
    ``date_time`` is a day for sources 2–3 because a 24-hour report shares one
    date across all periods; ``record_time`` keeps the clock for provenance.
    """
    source = str(text or "")
    value, repaired = nearest_datetime_info(source, position)
    if value:
        return {
            "date_time": value,
            "record_time": value,
            "time_source": "dynamic_bp_explicit_nearby_time",
            "ocr_repaired": repaired,
        }
    value, repaired = _progress_note_date(source, position)
    if value:
        return {
            "date_time": value[:10],
            "record_time": value,
            "time_source": "dynamic_bp_progress_note_time",
            "ocr_repaired": repaired,
        }
    value, repaired, _title = _record_header_date(source, position)
    if value:
        return {
            "date_time": value[:10],
            "record_time": value,
            "time_source": "dynamic_bp_record_header_time",
            "ocr_repaired": repaired,
        }
    return {
        "date_time": "",
        "record_time": "",
        "time_source": "dynamic_bp_time_unknown",
        "ocr_repaired": False,
    }


def _dynamic_bp_review_tier(resolution, measurement_type="", value_repaired=False):
    """Return ``(review_status, confidence)`` for one dynamic-BP record.

    "足够确定" means both the period label and the date are known: a report date
    beside the value or a dated progress note that encloses it. A date taken
    from the record header only bounds the measurement to the admission, so it
    stays 推定时间. OCR damage to the date or the value needs manual review.
    """
    source = resolution.get("time_source", "")
    if source == "dynamic_bp_explicit_nearby_time":
        status, confidence = "已确认", 0.95
    elif source == "dynamic_bp_progress_note_time":
        status, confidence = "已确认", 0.90
    elif source == "dynamic_bp_record_header_time":
        status, confidence = "推定时间", 0.75
    else:
        status, confidence = "时间待确认", 0.55
    if not is_kept_bp_measurement_type(measurement_type):
        status, confidence = "待复核", min(confidence, 0.60)
    if resolution.get("ocr_repaired") or value_repaired:
        status = "OCR修正待复核"
        confidence = min(confidence, 0.70)
    return status, confidence


def _dynamic_bp_record_key(record):
    """Dedupe key for one BP record.

    Dynamic reports print every period of the same day in one sentence, and the
    periods can share a value: "24小时动态血压监测：全天血压平均值163/80mmHg，
    日间血压平均值163/80mmHg，夜间血压平均值160/82mmHg". Keying dynamic records by
    value alone dropped the 日间 record as a copy of the 全天 one, so the period
    label has to be part of the key; repeats of the same value with the same
    label (the usual cross-page copy) still collapse.
    """
    bp = record.get("blood_pressure") or {}
    systolic = str(bp.get("systolic", ""))
    diastolic = str(bp.get("diastolic", ""))
    measurement_type = record.get("measurement_type", "")
    is_dynamic = (
        record.get("section") == "动态血压"
        or record.get("stage") == "动态血压"
        or "动态" in str(measurement_type)
        or "平均值" in str(measurement_type)
    )
    if is_dynamic:
        return ("dynamic", systolic, diastolic, measurement_type)
    return (
        "regular",
        systolic,
        diastolic,
        record.get("date_time", ""),
        record.get("stage", ""),
        record.get("section", ""),
        record.get("measurement_type", ""),
        record.get("admission_index", ""),
    )


def _blood_pressure_record_quality(record):
    text = str(record.get("source_text", ""))
    measurement_type = str(record.get("measurement_type", ""))
    review_status = str(record.get("review_status", ""))
    score = float(record.get("confidence") or 0)
    if "mmHg" in text or "mmhg" in text:
        score += 0.15
    if "平均值" in measurement_type or "动态" in measurement_type:
        score += 0.10
    # test9.pdf 的动态血压报告在现病史和辅助检查里各出现一次，只有后者前面带着
    # "(2026-05-04 赞皇县中医院)"这个日期。两份内容一样时保留带明确日期的那份，
    # 否则判重留下的是没有日期的副本，时间只能按后面的记录日期推定。
    if record.get("time_source") == "dynamic_bp_explicit_nearby_time":
        score += 0.25
    if "OCR修正" in review_status:
        score -= 0.20
    return score


def dedupe_blood_pressure_records(records):
    selected = {}
    order = []
    for record in records:
        key = _dynamic_bp_record_key(record)
        if key not in selected:
            selected[key] = record
            order.append(key)
            continue
        if _blood_pressure_record_quality(record) > _blood_pressure_record_quality(selected[key]):
            selected[key] = record
    result = [selected[key] for key in order]
    for index, record in enumerate(result, start=1):
        record["index"] = index
    return result


def _digit_permutation_candidates(value):
    value = str(value or "")
    candidates = {value}
    if len(value) == 3:
        candidates.add(value[0] + value[2] + value[1])
        candidates.add(value[1] + value[0] + value[2])
        candidates.add(value[1:])
        candidates.add(value[:2])
        candidates.add(value[0] + value[2])
    return [item for item in candidates if item.isdigit()]


def repair_spaced_dynamic_bp_pair(systolic, diastolic, existing_pairs):
    systolic_candidates = _digit_permutation_candidates(systolic)
    diastolic_candidates = _digit_permutation_candidates(diastolic)

    for pair in [(s, d) for s in systolic_candidates for d in diastolic_candidates]:
        if pair in existing_pairs:
            return pair

    existing_numeric = [
        (int(s), int(d))
        for s, d in existing_pairs
        if str(s).isdigit() and str(d).isdigit() and valid_bp({"systolic": s, "diastolic": d})
    ]
    if existing_numeric:
        min_sbp = min(s for s, _ in existing_numeric)
        max_sbp = max(s for s, _ in existing_numeric)
        min_dbp = min(d for _, d in existing_numeric)
        max_dbp = max(d for _, d in existing_numeric)
        plausible = []
        for s in systolic_candidates:
            for d in diastolic_candidates:
                bp = {"systolic": s, "diastolic": d}
                if not valid_bp(bp):
                    continue
                si = int(s)
                di = int(d)
                if min_sbp <= si <= max_sbp and min_dbp <= di <= max_dbp:
                    edge_penalty = int(si in (min_sbp, max_sbp)) + int(di in (min_dbp, max_dbp))
                    center_distance = abs(si - ((min_sbp + max_sbp) / 2)) + abs(di - ((min_dbp + max_dbp) / 2))
                    plausible.append((edge_penalty, center_distance, s, d))
        if plausible:
            _, _, repaired_systolic, repaired_diastolic = min(plausible)
            return repaired_systolic, repaired_diastolic

    return str(systolic), str(diastolic)


def extract_blood_pressure_records(text):
    records = []
    pattern = re.compile(
        r"(\d{2,3}(?:\s*-\s*\d{2,3})?\s*[/／\\]\s*\d{2,3}(?:\s*-\s*\d{2,3})?\s*(?:mmHg|mmhg)?)"
    )

    for index, match in enumerate(pattern.finditer(text), start=1):
        start = max(0, match.start() - 100)
        end = min(len(text), match.end() + 100)
        context = clean_value(text[start:end])
        stage_context = bp_stage_context(text, match.start())

        # 没有血压相关词时，可能是日期、编号或其他数值，跳过。
        if not any(keyword in context for keyword in ["血压", "BP", "mmHg", "mmhg", "收缩压", "舒张压"]):
            continue

        nearby = text[max(0, match.start() - 220):match.end() + 80]
        bp = parse_bp(match.group(0))
        if (
            bp.get("systolic") and bp.get("diastolic")
            and int(bp["systolic"].split("-")[-1]) >= 160
            and bp["diastolic"].isdigit() and int(bp["diastolic"]) < 30
            and "血压最高" in nearby and "重度高血压" in text[max(0, match.start() - 1200):match.start()]
        ):
            bp["diastolic"] = f"1{bp['diastolic']}"
            bp["raw"] = f"{bp['systolic']}/{bp['diastolic']}mmHg"
        if not valid_bp(bp):
            continue

        admission_index = nearest_admission_index(text, match.start())
        reference_start = max(0, match.start() - 180)
        for boundary in ("\n", "。", "；", ";"):
            boundary_pos = text.rfind(boundary, reference_start, match.start())
            if boundary_pos >= 0:
                reference_start = max(reference_start, boundary_pos + 1)
        reference_end = min(len(text), match.end() + 140)
        after_boundary_candidates = [
            pos for pos in (
                text.find("\n", match.end(), reference_end),
                text.find("。", match.end(), reference_end),
                text.find("；", match.end(), reference_end),
                text.find(";", match.end(), reference_end),
            )
            if pos >= 0
        ]
        if after_boundary_candidates:
            reference_end = min(after_boundary_candidates) + 1
        reference_context = text[reference_start:reference_end]
        if is_reference_blood_pressure(reference_context):
            continue
        dynamic_context = any(is_dynamic_bp_context(value) for value in (context, stage_context, nearby, reference_context))
        stage = classify_bp_stage(stage_context)
        if stage == "来源待确认":
            stage = classify_bp_stage(nearby)
        if stage == "来源待确认":
            stage = classify_bp_stage(clean_value(text[max(0, match.start() - 120):match.start()]))
        if stage == "来源待确认":
            stage = classify_bp_stage(clean_value(text[max(0, match.start() - 800):match.start()]))
        if stage == "来源待确认" and "入院情况" in text[max(0, match.start() - 1500):match.start()]:
            stage = "入院时"
        if dynamic_context:
            stage = "动态血压"
        local_section = locate_bp_section(text, match.start())
        if local_section in ("入院情况", "入院查体"):
            stage = "入院时"
        if dynamic_context:
            stage = "动态血压"
        section_window = text[max(0, match.start() - 2500):match.start()]
        last_admission = max(section_window.rfind("入院情况"), section_window.rfind("入院查体"))
        last_discharge = max(section_window.rfind("出院情况"), section_window.rfind("出院查体"))
        if (
            last_discharge > last_admission
            and last_discharge >= 0
            and local_section not in ("入院情况", "入院查体")
        ):
            stage = "出院时"
        elif last_admission > last_discharge and last_admission >= 0 and stage == "来源待确认":
            stage = "入院时"
        historical_admission_date, historical_admission_index = _historical_admission_anchor(text, match.start())
        date_time = historical_admission_date or extract_bp_datetime(text, match.start(), stage)
        if not date_time:
            date_time = extract_datetime(text[max(0, match.start() - 220):match.start()])
        record_time = date_time
        date = date_time[:10] if date_time else ""
        if historical_admission_index and not admission_index:
            admission_index = historical_admission_index
        classification_context = _bp_classification_context(text, match.start(), match.end())
        near_measurement_type = dynamic_bp_measurement_type_near(text, match.start()) if dynamic_context else ""
        measurement_type, review_status, confidence = classify_blood_pressure_record(
            bp,
            classification_context,
            stage,
            date_time,
            reference_context=reference_context
        )
        if near_measurement_type:
            measurement_type = near_measurement_type
            review_status = "待复核"
            confidence = min(confidence, 0.70)
        department = nearest_department(text, match.start())
        section = local_section or stage
        if dynamic_context:
            section = "动态血压"
        progress_sections = (
            "病程记录", "首次病程记录", "主治医师查房记录",
            "主任医师查房记录", "查房记录",
        )
        if local_section in progress_sections:
            stage = "病程中"
            section = "病程记录"
        if dynamic_context:
            stage = "动态血压"
            section = "动态血压"
        recent_note_text = text[max(0, match.start() - 2500):match.start()]
        time_source = (
            local_section if local_section in progress_sections
            else "入院段落日期" if historical_admission_date
            else "章节标签/血压前最近时间" if date_time else "未识别"
        )
        if "综合心电监护" in nearby and re.search(
            r"20\d{2}[-/]\d{1,2}[-/]\d{1,2}\s*\d{1,2}:\d{1,2}",
            recent_note_text,
        ):
            stage = "病程中"
            section = "病程记录"
            for heading in ("主任医师查房记录", "主治医师查房记录", "首次病程记录", "查房记录", "病程记录"):
                if heading in recent_note_text:
                    time_source = heading
                    break
        extended_note_text = text[max(0, match.start() - 2500):match.start()]
        if date_time and any(heading in extended_note_text for heading in ("主任医师查房记录", "主治医师查房记录", "首次病程记录")):
            stage = "病程中"
            section = "病程记录"
            heading_hits = [
                (extended_note_text.rfind(heading), heading)
                for heading in ("主任医师查房记录", "主治医师查房记录", "首次病程记录")
                if heading in extended_note_text
            ]
            time_source = max(heading_hits)[1]
        dynamic_resolution = {}
        if dynamic_context:
            stage = "动态血压"
            section = "动态血压"
            dynamic_resolution = dynamic_bp_date_resolution(text, match.start())
            date_time = dynamic_resolution["date_time"]
            date = date_time[:10] if date_time else ""
            record_time = dynamic_resolution["record_time"]
            time_source = dynamic_resolution["time_source"]
            review_status, confidence = _dynamic_bp_review_tier(
                dynamic_resolution,
                measurement_type,
            )
        history_time = resolve_history_bp_time(
            text,
            match.start(),
            match.end(),
            section,
            context,
            record_time,
        )
        history_relative_time = ""
        history_time_text = ""
        # 动态血压的日期由 dynamic_bp_date_resolution 按“报告旁检查日期 > 病程
        # 记录抬头 > 文书抬头字段”定好了，不能再被 resolve_history_bp_time
        # 按所在段落推定的记录日期覆盖。
        if history_time and not dynamic_context:
            date_time = history_time["date_time"]
            date = date_time[:10] if date_time else ""
            time_source = history_time["time_source"]
            history_relative_time = history_time.get("relative_time", "")
            history_time_text = history_time.get("time_text", "")
            record_time = history_time.get("record_time", record_time)
            confidence = min(confidence, history_time.get("confidence", confidence))
            review_status = "推定时间" if date_time else "时间待确认"
        if is_narrative_monitoring_range_without_explicit_bp_time(context, section, time_source):
            date_time = ""
            date = ""
            time_source = "relative_time_expression"
        relative_time = history_relative_time or extract_relative_time_text(context)
        precision = bp_time_precision(date_time, context, section, time_source)
        if history_time:
            precision = history_time.get("time_precision", precision)
        location_confidence = 0.95 if department and section else (0.75 if section else 0.55)

        records.append({
            "index": index,
            "stage": stage,
            "stage_with_date": f"{stage}（{date_time}）" if date_time else stage,
            "date": date,
            "date_time": date_time,
            "record_time": record_time,
            "time_start": "",
            "time_end": "",
            "time_precision": precision,
            "time_text": history_time_text or relative_time,
            "time_source": time_source,
            "event_type": event_type_from_relative_time(relative_time),
            "event_time": date_time if precision == "event" else "",
            "relative_time": relative_time,
            "section": section,
            "department": department,
            "location_confidence": location_confidence,
            "measurement_type": measurement_type,
            "review_status": review_status,
            "confidence": confidence,
            "source_text": match.group(0),
            "admission_index": admission_index,
            "blood_pressure": bp,
            "context": context[:240],
            "source_start": match.start(),
            "source_end": match.end(),
            "is_reference": False,
        })

    # OCR may glue an admission BP together, e.g. "BP111174nmHg" or
    # "测面压111174nmHg" for "BP111/74mmHg".
    collapsed_bp_pattern = re.compile(
        r"(?:BP|血压|测血压|测面压|面压)\s*[:：]?\s*([1-2]\d{2})\d?([3-9]\d)\s*(?:mmHg|mmhg|nmHg|nmg|mHg)?",
        re.I,
    )
    for match in collapsed_bp_pattern.finditer(text):
        bp = {
            "systolic": match.group(1),
            "diastolic": match.group(2),
            "raw": f"{match.group(1)}/{match.group(2)}mmHg",
        }
        if not valid_bp(bp):
            continue
        context = clean_value(text[max(0, match.start() - 160):min(len(text), match.end() + 160)])
        local_start = max(text.rfind(mark, 0, match.start()) for mark in ("。", "；", ";", "\n"))
        local_end_candidates = [
            pos for pos in (
                text.find("。", match.end()),
                text.find("；", match.end()),
                text.find(";", match.end()),
                text.find("\n", match.end()),
            )
            if pos >= 0
        ]
        local_end = min(local_end_candidates) + 1 if local_end_candidates else min(len(text), match.end() + 80)
        local_reference_context = text[local_start + 1:local_end]
        if is_reference_blood_pressure(local_reference_context):
            continue
        if any(
            str(item.get("blood_pressure", {}).get("systolic", "")) == bp["systolic"]
            and str(item.get("blood_pressure", {}).get("diastolic", "")) == bp["diastolic"]
            for item in records
        ):
            continue
        admission_time, time_label = nearest_labeled_datetime(
            text,
            match.start(),
            ("入院时间", "入院日期"),
            before_chars=5000,
            after_chars=500,
        )
        date_time = admission_time
        records.append({
            "index": len(records) + 1,
            "stage": "入院时",
            "stage_with_date": f"入院时（{date_time}）" if date_time else "入院时",
            "date": date_time[:10] if date_time else "",
            "date_time": date_time,
            "record_time": date_time,
            "time_start": "",
            "time_end": "",
            "time_precision": "event" if date_time else "unknown",
            "time_text": "",
            "time_source": time_label or "入院时间",
            "event_type": "admission",
            "event_time": date_time,
            "relative_time": "",
            "section": "入院情况",
            "department": nearest_department(text, match.start()),
            "location_confidence": 0.90,
            "measurement_type": "入院查体血压",
            "review_status": "OCR修正待复核",
            "confidence": 0.82,
            "source_text": match.group(0),
            "admission_index": nearest_admission_index(text, match.start()),
            "blood_pressure": bp,
            "context": context[:240],
            "source_start": match.start(),
            "source_end": match.end(),
            "is_reference": False,
        })

    # 单独的“收缩压约130mmHg”只有一个数值，不能构成完整血压记录。
    # 这类描述只说明既往血压升高线索，不进入血压事实表，避免生成 SBP130mmHg。

    # Some dynamic reports write systolic and diastolic separately rather than
    # as a slash pair. Combine the matching average and range values.
    separate_dynamic = re.compile(
        rf"收缩压平均(?:值)?\s*(\d{{2,3}})\s*{_BP_UNIT}\s*[,，;；]?\s*"
        rf"波动于\s*(\d{{2,3}}\s*-\s*\d{{2,3}})\s*{_BP_UNIT}\s*[,，;；]?\s*"
        rf"舒张压平均(?:值)?\s*(\d{{2,3}})\s*{_BP_UNIT}\s*[,，;；]?\s*"
        rf"波动于\s*(\d{{2,3}}\s*-\s*\d{{2,3}})\s*{_BP_UNIT}",
        re.I,
    )
    existing_pairs = {
        (str(x["blood_pressure"].get("systolic", "")), str(x["blood_pressure"].get("diastolic", "")))
        for x in records
    }
    for match in separate_dynamic.finditer(text):
        average = (match.group(1), match.group(3))
        ranges = (
            re.sub(r"\s+", "", match.group(2)),
            re.sub(r"\s+", "", match.group(4)),
        )
        context_end = min(len(text), match.end() + 160)
        sentence_end = text.find("。", match.end(), context_end)
        if sentence_end >= 0:
            context_end = sentence_end + 1
        context = clean_value(text[max(0, match.start() - 160):context_end])
        if is_reference_blood_pressure(context):
            continue
        dynamic_resolution = dynamic_bp_date_resolution(text, match.start())
        date_time = dynamic_resolution["date_time"]
        record_time = dynamic_resolution["record_time"]
        time_source = dynamic_resolution["time_source"]
        average_type = dynamic_bp_type_for_position(text, match.start(1)) or "动态血压值"
        for pair, measurement_type in ((average, average_type), (ranges, "血压范围")):
            if pair in existing_pairs:
                continue
            review_status, confidence = _dynamic_bp_review_tier(
                dynamic_resolution,
                measurement_type,
            )
            records.append({
                "index": len(records) + 1,
                "stage": "动态血压",
                "stage_with_date": f"动态血压（{date_time}）" if date_time else "动态血压",
                "date": date_time[:10] if date_time else "",
                "date_time": date_time,
                "record_time": record_time,
                "time_source": time_source,
                "section": "动态血压",
                "department": nearest_department(text, match.start()),
                "location_confidence": 0.95,
                "measurement_type": measurement_type,
                "review_status": review_status,
                "confidence": confidence,
                "source_text": f"{pair[0]}/{pair[1]}mmHg",
                "admission_index": nearest_admission_index(text, match.start()),
                "blood_pressure": {"systolic": pair[0], "diastolic": pair[1], "raw": f"{pair[0]}/{pair[1]}mmHg"},
                "context": context[:400],
                "source_start": match.start(),
                "source_end": match.end(),
                "is_reference": False,
            })
            existing_pairs.add(pair)

    # ABPM reports also print the averages as "收缩压平均125mmHg，舒张压平均
    # 78mmHg" (no 波动于 range) or drop 平均 entirely
    # ("动态血压：收缩压115mmHg，舒张压64mmHg"). Fuse the clause into one record,
    # but only when the dynamic-BP wording is in the same sentence, or the values
    # say 平均 and the report header is just before — otherwise a narrative that
    # mentions systolic and diastolic separately would become a measurement.
    split_dynamic = re.compile(
        rf"收缩压(?:平均|均值|平均值)?\s*[:：]?\s*(\d{{2,3}})\s*{_BP_UNIT}"
        rf"[^。；;]{{0,80}}?"
        rf"舒张压(?:平均|均值|平均值)?\s*[:：]?\s*(\d{{2,3}})\s*{_BP_UNIT}",
        re.I,
    )
    for match in split_dynamic.finditer(text):
        sentence_start = max(text.rfind(mark, 0, match.start()) for mark in ("。", "；", ";", "\n"))
        sentence_end_candidates = [
            pos for pos in (
                text.find("。", match.end()),
                text.find("；", match.end()),
                text.find(";", match.end()),
                text.find("\n", match.end()),
            )
            if pos >= 0
        ]
        sentence_end = min(sentence_end_candidates) + 1 if sentence_end_candidates else len(text)
        sentence = clean_value(text[sentence_start + 1:sentence_end])
        window = text[max(0, match.start() - _DYNAMIC_HEADER_WINDOW):match.end()]
        average_wording = "平均" in match.group(0) or "均值" in match.group(0)
        if not is_dynamic_bp_context(sentence) and not (
            average_wording and is_dynamic_bp_context(window)
        ):
            continue
        pair = (match.group(1), match.group(2))
        if pair in existing_pairs:
            continue
        if is_reference_blood_pressure(sentence):
            continue
        dynamic_resolution = dynamic_bp_date_resolution(text, match.start())
        date_time = dynamic_resolution["date_time"]
        record_time = dynamic_resolution["record_time"]
        time_source = dynamic_resolution["time_source"]
        measurement_type = dynamic_bp_type_for_position(text, match.start(1)) or "动态血压值"
        review_status, confidence = _dynamic_bp_review_tier(
            dynamic_resolution,
            measurement_type,
        )
        records.append({
            "index": len(records) + 1,
            "stage": "动态血压",
            "stage_with_date": f"动态血压（{date_time}）" if date_time else "动态血压",
            "date": date_time[:10] if date_time else "",
            "date_time": date_time,
            "record_time": record_time,
            "time_source": time_source,
            "section": "动态血压",
            "department": nearest_department(text, match.start()),
            "location_confidence": 0.85,
            "measurement_type": measurement_type,
            "review_status": review_status,
            "confidence": confidence,
            "source_text": f"{pair[0]}/{pair[1]}mmHg",
            "admission_index": nearest_admission_index(text, match.start()),
            "blood_pressure": {"systolic": pair[0], "diastolic": pair[1], "raw": f"{pair[0]}/{pair[1]}mmHg"},
            "context": sentence[:400],
            "source_start": match.start(),
            "source_end": match.end(),
            "is_reference": False,
        })
        existing_pairs.add(pair)

    # OCR sometimes drops the slash in dynamic-BP averages, for example
    # "收缩压和舒张压均值 151 654" for roughly "151/65". Apply this only in
    # dynamic/average contexts and repair a 3-digit DBP by taking its first two
    # digits when that yields a medically plausible BP.
    spaced_dynamic = re.compile(
        r"(?:动态血压|血压监测|收缩压和舒张压均值|收缩压和舒张压平均值|收缝压和舒张压均值)"
        r"[^。；;\n]{0,80}?(\d{2,3})\s+(\d{2,3})(?=\D)",
        re.I,
    )
    for match in spaced_dynamic.finditer(text):
        systolic, diastolic = repair_spaced_dynamic_bp_pair(
            match.group(1),
            match.group(2),
            existing_pairs,
        )
        bp = {"systolic": systolic, "diastolic": diastolic, "raw": f"{systolic}/{diastolic}mmHg"}
        pair = (systolic, diastolic)
        if pair in existing_pairs or not valid_bp(bp):
            continue
        context_end = min(len(text), match.end() + 180)
        sentence_end = text.find("。", match.end(), context_end)
        if sentence_end >= 0:
            context_end = sentence_end + 1
        context = clean_value(text[max(0, match.start() - 160):context_end])
        if is_reference_blood_pressure(context):
            continue
        dynamic_resolution = dynamic_bp_date_resolution(text, match.start())
        date_time = dynamic_resolution["date_time"]
        record_time = dynamic_resolution["record_time"]
        time_source = dynamic_resolution["time_source"]
        measurement_type = dynamic_bp_measurement_type_near(text, match.start(1)) or "全天血压平均值"
        review_status, confidence = _dynamic_bp_review_tier(
            dynamic_resolution,
            measurement_type,
            value_repaired=True,
        )
        records.append({
            "index": len(records) + 1,
            "stage": "动态血压",
            "stage_with_date": f"动态血压（{date_time}）" if date_time else "动态血压",
            "date": date_time[:10] if date_time else "",
            "date_time": date_time,
            "record_time": record_time,
            "time_source": time_source,
            "section": "动态血压",
            "department": nearest_department(text, match.start()),
            "location_confidence": 0.80,
            "measurement_type": measurement_type,
            "review_status": review_status,
            "confidence": confidence,
            "source_text": match.group(0),
            "admission_index": nearest_admission_index(text, match.start()),
            "blood_pressure": bp,
            "context": context[:400],
            "source_start": match.start(),
            "source_end": match.end(),
            "is_reference": False,
        })
        existing_pairs.add(pair)

    return dedupe_blood_pressure_records(records)
