"""Datetime parsing and the rules that bind a BP to a point in time."""

import re
from datetime import datetime, timedelta

from core.extraction.text import clean_value
from core.domain_rules import PROGRESS_NOTE_HEADINGS


_DATETIME_PATTERNS = [
    r"(20\d{2})[-/]([01]?\d)[-/]([0-3]?\d)"
    r"(?:\s*(\d{1,2})[:：](\d{1,2})(?::(\d{1,2}))?)?",
    r"(20\d{2})\s*[年./-]\s*(\d{1,2})\s*[月./-]\s*(\d{1,2})\s*[日]?"
    r"(?:\s*[时点日]?\s*(\d{1,2})\s*[:：时点]\s*(\d{1,2})\s*[分]?)?",
    r"(?<!\d)(\d{1,2})\s*[月]\s*(\d{1,2})\s*[日]",
]

# A full date token that may contain OCR letter/digit confusions. The repair
# only touches characters inside this token, so BP values and text are untouched.
_OCR_DATE_TOKEN = re.compile(
    r"(?<![\dA-Za-z])"
    r"2[0Oo][0-9OoIl|]{2}\s*[-/.年]\s*[0-9OoIl|]{1,2}\s*[-/.月]\s*[0-9OoIl|]{1,2}\s*[日]?"
    r"(?:\s*[0-9OoIl|]{1,2}\s*[:：时]\s*[0-9OoIl|]{1,2}"
    r"(?:\s*[:：分]\s*[0-9OoIl|]{1,2})?\s*[分]?)?"
)

# A full date (with optional clock) used when locating dates around headings
# and labels. It is deliberately narrower than extract_datetime: no MM月DD日.
_FULL_DATETIME_TOKEN = re.compile(
    r"(?<!\d)20\d{2}\s*[-/.年]\s*\d{1,2}\s*[-/.月]\s*\d{1,2}\s*[日]?"
    r"(?:\s*\d{1,2}\s*[:：时]\s*\d{1,2}(?:\s*[:：分]\s*\d{1,2})?\s*[分]?)?"
)

_OCR_DIGIT_TRANSLATION = str.maketrans({
    "O": "0", "o": "0", "I": "1", "l": "1", "|": "1",
})


def _datetime_match(text):
    """Return the first parseable datetime match and its normalized value."""
    for pattern in _DATETIME_PATTERNS[:2]:
        match = re.search(pattern, text)
        if not match:
            continue
        try:
            date = f"{int(match.group(1)):04d}-{int(match.group(2)):02d}-{int(match.group(3)):02d}"
            if not (match.group(4) and match.group(5)):
                return match, date
            hour = int(match.group(4) or 0)
            minute = int(match.group(5) or 0)
            second = int(match.group(6) or 0) if match.lastindex and match.lastindex >= 6 else 0
            return match, f"{date} {hour:02d}:{minute:02d}:{second:02d}"
        except ValueError:
            continue
    match = re.search(_DATETIME_PATTERNS[2], text)
    if match:
        year_match = re.search(r"20\d{2}", text)
        if year_match:
            return match, f"{year_match.group(0)}-{int(match.group(1)):02d}-{int(match.group(2)):02d}"
    return None, ""


def repair_ocr_date_text(text):
    """Repair O/o/I/l/| inside date tokens only, preserving string length.

    OCR commonly renders ``2026-05-04`` as ``2O26-O5-O4``. Rewriting only
    date-shaped tokens (and only when the repaired token parses) keeps BP
    values such as ``1O2/7O`` and ordinary text untouched. Length is preserved
    so callers can map match positions back to the original text.
    """
    source = str(text or "")
    if not source:
        return "", False
    pieces = []
    last = 0
    changed = False
    for match in _OCR_DATE_TOKEN.finditer(source):
        token = match.group(0)
        repaired = token.translate(_OCR_DIGIT_TRANSLATION)
        if repaired == token:
            continue
        repaired_match, repaired_value = _datetime_match(repaired)
        if not repaired_match or not repaired_value:
            continue
        pieces.append(source[last:match.start()])
        pieces.append(repaired)
        last = match.end()
        changed = True
    if not changed:
        return source, False
    pieces.append(source[last:])
    return "".join(pieces), True


def extract_datetime_info(text):
    """Return ``(value, ocr_repaired)`` for the first usable datetime."""
    source = str(text or "")
    if not source:
        return "", False
    repaired_text, changed = repair_ocr_date_text(source)
    match, value = _datetime_match(repaired_text)
    if not match or not value:
        return "", False
    repaired_token = repaired_text[match.start():match.end()]
    original_token = source[match.start():match.end()]
    return value, bool(changed and repaired_token != original_token)


def _extract_datetime_plain(text):
    """Extract the first usable date/time without OCR repair."""
    if not text:
        return ""
    patterns = [
        r"(20\d{2})[-/]([01]?\d)[-/]([0-3]?\d)"
        r"(?:\s*(\d{1,2})[:：](\d{1,2})(?::(\d{1,2}))?)?",
        r"(20\d{2})\s*[\u5e74./-]\s*(\d{1,2})\s*[\u6708./-]\s*(\d{1,2})\s*[\u65e5]?"
        r"(?:\s*[\u65f6\u70b9\u65e5]?\s*(\d{1,2})\s*[:：\u65f6\u70b9]\s*(\d{1,2})\s*[\u5206]?)?",
        r"(?<!\d)(\d{1,2})\s*[\u6708]\s*(\d{1,2})\s*[\u65e5]"
    ]
    for pattern in patterns[:2]:
        match = re.search(pattern, text)
        if match:
            try:
                date = f"{int(match.group(1)):04d}-{int(match.group(2)):02d}-{int(match.group(3)):02d}"
                if not (match.group(4) and match.group(5)):
                    return date
                hour = int(match.group(4) or 0)
                minute = int(match.group(5) or 0)
                second = int(match.group(6) or 0) if match.lastindex and match.lastindex >= 6 else 0
                return f"{date} {hour:02d}:{minute:02d}:{second:02d}"
            except ValueError:
                pass
    match = re.search(patterns[2], text)
    if match:
        year_match = re.search(r"20\d{2}", text)
        if year_match:
            return f"{year_match.group(0)}-{int(match.group(1)):02d}-{int(match.group(2)):02d}"
    return ""


def extract_datetime(text):
    """Extract the first usable date/time and return YYYY-MM-DD HH:MM:SS."""
    return extract_datetime_info(text)[0]


def iter_datetime_tokens(text):
    """Yield ``(start, end, value, ocr_repaired)`` for full dated tokens.

    Positions refer to the original string because OCR repair is
    length-preserving. Used to pick the date closest to a heading or label;
    ``extract_datetime`` alone would always return the first one.
    """
    source = str(text or "")
    if not source:
        return
    repaired_text, _ = repair_ocr_date_text(source)
    for match in _FULL_DATETIME_TOKEN.finditer(repaired_text):
        token = repaired_text[match.start():match.end()]
        _, value = _datetime_match(token)
        if not value:
            continue
        original_token = source[match.start():match.end()]
        yield match.start(), match.end(), value, token != original_token


def extract_relative_time_text(context):
    compact = re.sub(r"\s+", "", str(context or ""))
    patterns = [
        r"((?:入院前|发病前|就诊前|来院前)?\d+\s*(?:天|日|小时|h|H|分钟|分)前)",
        r"((?:今|当)日|今天|昨日|昨天|前日|前天)",
        r"(入院后|住院期间|院内|治疗期间|转入后|转科后|转出后|术后第\d+天|术后|今晨|昨日|复查时)",
        r"(入院时|转入时|转科时|出院时|术前|术中|术后)",
    ]
    for pattern in patterns:
        match = re.search(pattern, compact)
        if match:
            return match.group(1)
    return ""


def _parse_datetime_value(value):
    value = str(value or "").strip()
    for date_format in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            return datetime.strptime(value, date_format)
        except ValueError:
            continue
    return None


def _format_day(value):
    return value.strftime("%Y-%m-%d") if value else ""


def _sentence_around(text, position, end_position=None, max_left=180, max_right=100):
    left = max(0, position - max_left)
    right = min(len(text), (end_position or position) + max_right)
    for boundary in ("\n", "。", "；", ";"):
        boundary_pos = text.rfind(boundary, left, position)
        if boundary_pos >= 0:
            left = max(left, boundary_pos + 1)
    return clean_value(text[left:right])


def _is_history_section(section, context):
    text = f"{section} {context}"
    return any(label in text for label in ("现病史", "病史"))


def _is_long_history_bp(sentence):
    compact = re.sub(r"\s+", "", str(sentence or ""))
    return bool(re.search(
        r"(?:高血压|血压升高|血压高|琛€鍘嬪崌楂|楂樿鍘)[^。；;]{0,20}"
        r"(?:病史|既往|多年|数年|\d+\s*年|长期|反复|平素)",
        compact,
    ))


def _relative_time_value(relative_text, record_time):
    record_dt = _parse_datetime_value(record_time)
    if not relative_text or not record_dt:
        return "", "unknown"
    compact = re.sub(r"\s+", "", relative_text)
    if compact in ("今日", "今天", "当日", "今晨"):
        return _format_day(record_dt), "day"
    if compact in ("昨日", "昨天"):
        return _format_day(record_dt - timedelta(days=1)), "day"
    if compact in ("前日", "前天"):
        return _format_day(record_dt - timedelta(days=2)), "day"
    match = re.search(r"(\d+)(天|日|小时|h|H|分钟|分)前", compact)
    if not match:
        return "", "unknown"
    amount = int(match.group(1))
    unit = match.group(2)
    if unit in ("天", "日"):
        return _format_day(record_dt - timedelta(days=amount)), "day"
    if unit in ("小时", "h", "H"):
        if re.search(r"\d{1,2}:\d{2}", str(record_time)):
            return (record_dt - timedelta(hours=amount)).strftime("%Y-%m-%d %H:%M:%S"), "minute"
        return _format_day(record_dt), "day"
    if unit in ("分钟", "分") and re.search(r"\d{1,2}:\d{2}", str(record_time)):
        return (record_dt - timedelta(minutes=amount)).strftime("%Y-%m-%d %H:%M:%S"), "minute"
    return "", "unknown"


def resolve_history_bp_time(text, position, end_position, section, context, record_time):
    if not _is_history_section(section, context):
        return None
    sentence = _sentence_around(text, position, end_position=end_position)
    relative_time = extract_relative_time_text(sentence)
    if _is_long_history_bp(sentence) and not relative_time:
        return {
            "date_time": "",
            "time_precision": "unknown",
            "time_source": "history_without_measurement_time",
            "relative_time": "",
            "time_text": "",
            "record_time": record_time,
            "confidence": 0.45,
        }
    if relative_time:
        resolved, precision = _relative_time_value(relative_time, record_time)
        return {
            "date_time": resolved,
            "time_precision": precision if resolved else "unknown",
            "time_source": "relative_time_in_history",
            "relative_time": relative_time,
            "time_text": relative_time,
            "record_time": record_time,
            "confidence": 0.90 if resolved else 0.70,
        }
    record_dt = _parse_datetime_value(record_time)
    if record_dt:
        return {
            "date_time": _format_day(record_dt),
            "time_precision": "day",
            "time_source": "record_date_inferred",
            "relative_time": "",
            "time_text": "",
            "record_time": record_time,
            "confidence": 0.60,
        }
    return {
        "date_time": "",
        "time_precision": "unknown",
        "time_source": "history_without_measurement_time",
        "relative_time": "",
        "time_text": "",
        "record_time": record_time,
        "confidence": 0.50,
    }


def event_type_from_relative_time(relative_time):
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


def extract_date(text):
    value = extract_datetime(text)
    return value[:10] if value else ""


def _is_labeled_administrative_time(text, start):
    """True when a clock is an admission/discharge/transfer timestamp, not a note time."""
    prefix = re.sub(r"\s+", "", text[max(0, start - 24):start])
    return bool(re.search(r"((?:入)?院|出院|转入|转出|转科|出生|手术|打印|签字|记录)时间[:：]?$", prefix))


def _historical_admission_anchor(text, position):
    """Return the date of the nearest historical '第N次入院' section before BP."""
    before = text[max(0, position - 3500):position]
    pattern = re.compile(
        r"(20\d{2}\s*[-年/\.]\s*\d{1,2}\s*[-月/\.]\s*\d{1,2}\s*日?)"
        r"\s*(?:第\s*)?([一二三四五六七八九十\d]+)\s*次\s*入院"
    )
    matches = list(pattern.finditer(before))
    if not matches:
        return "", None
    match = matches[-1]
    date_value = extract_datetime(match.group(1))
    if not date_value:
        return "", None
    value = match.group(2)
    chinese_numbers = {
        "一": 1, "二": 2, "三": 3, "四": 4, "五": 5,
        "六": 6, "七": 7, "八": 8, "九": 9, "十": 10,
    }
    admission_index = int(value) if str(value).isdigit() else chinese_numbers.get(value)
    return date_value[:10], admission_index


def extract_bp_datetime(text, position, stage):
    """Choose a timestamp belonging to the BP section, not a later timestamp."""
    before = text[:position]

    # A BP inside a progress/rounding note belongs to that note's header time.
    # The timestamp may appear immediately before or after the heading.
    heading_positions = []
    for heading in PROGRESS_NOTE_HEADINGS:
        heading_pos = before.rfind(heading)
        if heading_pos >= 0:
            heading_positions.append(heading_pos)
    if heading_positions:
        heading_pos = max(heading_positions)
        recent_start = max(0, position - 700)
        clock_pattern = re.compile(
            r"20\d{2}[-/]\d{1,2}[-/]\d{1,2}\s*\d{1,2}:\d{1,2}(?::\d{1,2})?"
            r"|20\d{2}\s*年\s*\d{1,2}\s*月\s*\d{1,2}\s*日?\s*"
            r"\d{1,2}\s*(?:时|:)\s*\d{1,2}\s*分?"
        )
        recent_clocks = [
            clock for clock in clock_pattern.finditer(text, recent_start, position)
            if recent_start + clock.start() > heading_pos
            and not _is_labeled_administrative_time(text, recent_start + clock.start())
        ]
        # Use an independent clock inside the progress note, but do not let
        # "入院时间/转入时间" mentioned in the narrative override the note header.
        if recent_clocks:
            latest_clock = recent_clocks[-1]
            value = extract_datetime(latest_clock.group(0))
            if value:
                return value
        # The progress-note header is usually just before the heading. Keep
        # this window tight so later narrative times are not accidentally used.
        header_window = text[max(0, heading_pos - 120):min(len(text), heading_pos + 120)]
        header_time = extract_datetime(header_window)
        if header_time:
            return header_time

    labels = []
    if stage in ["入院后", "治疗后"]:
        labels.extend([r"转出时间", r"转科时间", r"转入时间"])
    if stage in ["入院时", "入院后"]:
        labels.extend([r"入院时间", r"入院日期"])
    elif stage == "出院时":
        labels = [r"出院时间", r"出院日期"]

    date_pattern = (
        r"(20\d{2}[-/]\d{1,2}[-/]\d{1,2}(?:\s+\d{1,2}:\d{1,2}(?::\d{1,2})?)?"
        r"|20\d{2}\s*[\u5e74./-]\s*\d{1,2}\s*[\u6708./-]\s*\d{1,2}\s*[\u65e5]?"
        r"(?:\s*\d{1,2}\s*[\u65f6\u70b9:]\s*\d{1,2}\s*[\u5206]?)?)"
    )
    for label in labels:
        matches = list(re.finditer(label + r".{0,40}?" + date_pattern, before, re.S))
        if matches:
            value = extract_datetime(matches[-1].group(1))
            if value:
                return value

    candidates = []
    for pattern in [
        r"20\d{2}[-/]\d{1,2}[-/]\d{1,2}(?:\s+\d{1,2}:\d{1,2}(?::\d{1,2})?)?",
        r"20\d{2}\s*[\u5e74./-]\s*\d{1,2}\s*[\u6708./-]\s*\d{1,2}\s*[\u65e5]?(?:\s*\d{1,2}\s*[\u65f6\u70b9:]\s*\d{1,2}\s*[\u5206]?)?"
    ]:
        candidates.extend(re.finditer(pattern, before, re.S))
    if candidates:
        candidates.sort(key=lambda item: item.start())
        return extract_datetime(candidates[-1].group(0))
    return ""


def nearest_labeled_datetime(text, position, labels, before_chars=3000, after_chars=1200):
    """Find the closest labeled datetime around a position."""
    source = str(text or "")
    left = max(0, position - before_chars)
    right = min(len(source), position + after_chars)
    window = source[left:right]
    candidates = []
    for label in labels:
        pattern = rf"{label}\s*[:：]?\s*(.{{0,80}})"
        for match in re.finditer(pattern, window, re.S):
            value = extract_datetime(match.group(1))
            if value:
                absolute = left + match.start()
                candidates.append((abs(absolute - position), absolute, label, value))
    if not candidates:
        return "", ""
    _, _, label, value = min(candidates, key=lambda item: item[0])
    return value, label


def inferred_year_from_relative_years(relative_text, record_time):
    """Turn "N年前" into a year, anchored on the record date.

    NOT WIRED UP YET - nothing calls this. It is the only implementation of
    year-precision history times ("高血压病史10年前" -> 2016); _relative_time_value
    covers 天/日/小时/分钟前 but not 年. Kept deliberately so the capability is
    not lost; report_to_bp_rows already has a "year": "精确到年份" display mapping
    waiting for it. Wire it into resolve_history_bp_time to activate.
    """
    match = re.search(r"(\d+)\s*年\s*前", str(relative_text or ""))
    anchor = _parse_datetime_value(record_time)
    if not match or not anchor:
        return ""
    return f"{anchor.year - int(match.group(1)):04d}"

