"""Opt-in, page-level LLM assistance for dynamic blood-pressure reports.

The rule extractor remains the source of truth for values and measurement
types.  This module only proposes missing OCR-damaged records, validates every
proposal against the page text, and merges the accepted candidates into the
existing raw records.  It never writes to the database by itself and never
changes the default pipeline unless explicitly enabled.
"""

import hashlib
import json
import re

from core.extraction.blood_pressure import (
    _bp_classification_context,
    _progress_note_date,
    _record_header_date,
    dynamic_bp_date_resolution,
    dynamic_bp_type_for_position,
    is_kept_bp_measurement_type,
    is_reference_blood_pressure,
    nearest_datetime_info,
    repair_spaced_dynamic_bp_pair,
    valid_bp,
)
from core.extraction.identity import deidentify_medical_text
from core.extraction.llm import ask_siliconflow, extract_llm_text
from core.extraction.sections import nearest_admission_index, nearest_department
from core.extraction.text import clean_json, clean_value, normalize_medical_text
from core.extraction.time_binding import (
    extract_datetime_info,
    iter_datetime_tokens,
)
from core.settings import (
    PROJECT_ROOT,
    bp_llm_cache_enabled,
    bp_llm_disable_thinking,
    bp_llm_enabled,
    bp_llm_max_pages,
    bp_llm_max_tokens,
    get_env,
)


LLM_REVIEW_STATUS = "LLM待复核"
PROMPT_VERSION = "bp-llm-v1"
CACHE_VERSION = 1
CACHE_DIR = PROJECT_ROOT / "data" / "interim" / "cache" / "bp_llm"

_DATE_BASIS_PRIORITY = {
    "explicit_nearby": 3,
    "progress_note": 2,
    "record_header": 1,
}
_BASIS_TIME_SOURCE = {
    "explicit_nearby": "dynamic_bp_explicit_nearby_time",
    "progress_note": "dynamic_bp_progress_note_time",
    "record_header": "dynamic_bp_record_header_time",
}
_BASIS_DECISION = {
    "explicit_nearby": "llm_explicit_nearby",
    "progress_note": "llm_progress_note",
    "record_header": "llm_record_header",
}


def _compact(text):
    compact, _positions = _compact_with_map(text)
    return compact


def _compact_with_map(text):
    """Remove whitespace while keeping a compact-index -> original-index map.

    Full-width slashes are normalized to ``/`` with a same-length replacement,
    so positions remain usable against the original page string.
    """
    compact_chars = []
    positions = []
    for index, char in enumerate(str(text or "")):
        if char.isspace():
            continue
        if char in "／＼":
            char = "/"
        compact_chars.append(char)
        positions.append(index)
    return "".join(compact_chars), positions


def _occurrences(compact, needle):
    if not compact or not needle:
        return []
    found = []
    start = 0
    while True:
        index = compact.find(needle, start)
        if index < 0:
            break
        found.append(index)
        start = index + 1
    return found


def _plain_number(value):
    if isinstance(value, bool):
        return ""
    text = str(value if value is not None else "").strip()
    return text if re.fullmatch(r"\d{2,3}", text) else ""


def _confidence(value, default=0.70):
    try:
        number = float(value)
    except (TypeError, ValueError):
        number = default
    return max(0.0, min(1.0, number))


def _normalize_measurement_type(value):
    """Map a model label onto the four reported dynamic-BP categories."""
    compact = _compact(value)
    if not compact:
        return ""
    if re.search(r"起床|清晨|晨起|最大(?:值)?|最高(?:值)?|最低(?:值)?|极值|范围|单次|实测值|患者实测", compact):
        return ""
    if compact in (
        "动态血压值", "全天血压平均值", "日间血压平均值", "夜间血压平均值",
    ):
        return compact
    if re.search(r"24\s*小时|全天|全日", compact):
        return "全天血压平均值"
    if re.search(r"白天|日间", compact):
        return "日间血压平均值"
    if re.search(r"夜间|睡眠", compact):
        return "夜间血压平均值"
    if re.search(r"动态血压|ABPM", compact, re.I) or "平均" in compact:
        return "动态血压值"
    return ""


def _value_positions_in_source(source_text, systolic, diastolic):
    """Return candidate ``(compact_index, kind, raw_pair)`` for one value.

    ``kind`` is ``pair`` for a slash pair, ``split`` for the separated
    "收缩压…舒张压…" wording, and ``spaced`` for OCR-damaged pairs such as
    ``151 654``.  A spaced pair is only accepted later when the existing
    repair helper turns it into the model's value.
    """
    source = str(source_text or "")
    compact, _source_map = _compact_with_map(source)
    positions = []

    needle = f"{systolic}/{diastolic}"
    for match in re.finditer(re.escape(needle), compact):
        positions.append((match.start(), "pair", None))

    split_pattern = re.compile(
        rf"收缩压(?:平均|均值|平均值)?\s*[:：]?\s*{re.escape(systolic)}"
        rf"[^。\n]{{0,100}}?舒张压(?:平均|均值|平均值)?\s*[:：]?\s*{re.escape(diastolic)}"
    )
    for match in split_pattern.finditer(compact):
        systolic_match = re.search(re.escape(systolic), match.group(0))
        if systolic_match:
            positions.append((match.start() + systolic_match.start(), "split", None))

    spaced_pattern = re.compile(
        r"(?:动态血压|血压监测|收缩压和舒张压均值|收缩压和舒张压平均值|收缝压和舒张压均值)"
        r"[^。；;\n]{0,80}?(\d{2,3})\s+(\d{2,3})(?=\D|$)"
    )
    for match in spaced_pattern.finditer(source):
        raw_pair = (match.group(1), match.group(2))
        prefix = source[:match.start(1)]
        compact_index = len(_compact(prefix))
        positions.append((compact_index, "spaced", raw_pair))

    seen = set()
    unique = []
    for item in sorted(positions, key=lambda value: (value[0], value[1])):
        if item[0] in seen:
            continue
        seen.add(item[0])
        unique.append(item)
    return unique


def _source_window(page_view, start, end):
    return _bp_classification_context(page_view, start, end, before=220, after=160)


def _local_reference_check(page_view, source_text):
    """True when at least one occurrence of the evidence is a measured value."""
    page_compact, page_map = _compact_with_map(page_view)
    source_compact, _source_map = _compact_with_map(source_text)
    if not source_compact:
        return False
    for occurrence in _occurrences(page_compact, source_compact):
        start = page_map[occurrence]
        end = page_map[occurrence + len(source_compact) - 1] + 1
        if not is_reference_blood_pressure(_source_window(page_view, start, end)):
            return True
    return False


def build_bp_prompt(page_text, page_number):
    """Build the page-local prompt after removing direct identity data."""
    page_view, _ = deidentify_medical_text(normalize_medical_text(page_text))
    return f"""你是病历结构化抽取器。下面是病历第 {page_number} 页的 OCR 文本（已脱敏）。
只抽取动态血压报告中的以下四类值：
1. 动态血压值（未分时段的整份报告值）
2. 全天血压平均值（24小时/全天/全日）
3. 日间血压平均值（白天/日间）
4. 夜间血压平均值（夜间/睡眠）

必须排除：单次实测血压、入院查体、四肢血压、血压范围/波动范围、建议值/目标血压、起床后清醒血压、白天或夜间最大值/最高值/最低值/极值、其他检查的数值。

日期规则：
- 只接受本页原文中、位于血压值之前、距离血压值不超过约 260 字、且能明确属于这份动态血压报告的完整 20xx 年日期。
- 优先报告旁括号/检查日期（如“（2026-05-04 某医院）”），其次紧邻血压值的查房/病程记录标题日期。
- 禁止使用：医师签名/签字/审核/打印日期、会诊日期、页眉或住院号附近的日期、心电图/超声/CT/化验等其他检查日期、页脚日期。
- 不要根据医学常识补日期；找不到就输出空字符串和 unknown。

只输出一个 JSON 对象，不要 Markdown、不要解释，结构如下：
{{
  "records": [
    {{
      "measurement_type": "全天血压平均值",
      "systolic": "130",
      "diastolic": "84",
      "date_text": "2026-05-04",
      "date_source_text": "页内原文日期片段，例如 (2026-05-04 某医院)",
      "date_basis": "explicit_nearby",
      "source_text": "页内包含该血压值的原文片段",
      "confidence": 0.9
    }}
  ],
  "dates_seen": ["页内见到的日期，仅作排障"]
}}
要求：
- systolic/diastolic 必须是原文中实际出现的 2-3 位数字，不要输出范围，不要按常识修改。
- source_text 必须是本页原文片段，且包含这两个数字；同一句有多个值时，只能引用对应数值附近的内容。
- date_basis 只能是 explicit_nearby、progress_note、record_header、unknown。
- 没有符合条件的记录时输出 {{"records":[],"dates_seen":[]}}。

页面文本：
{page_view}
"""


def _payload_from_text(text):
    if not isinstance(text, str) or not text.strip():
        return None
    cleaned = clean_json(text)
    if not cleaned:
        return None
    try:
        data = json.loads(cleaned)
    except (TypeError, ValueError):
        return None
    if not isinstance(data, dict) or not isinstance(data.get("records"), list):
        return None
    return data


def parse_bp_llm_response(raw):
    """Accept an OpenAI response, a ``{"response": "..."}`` wrapper, or JSON."""
    if isinstance(raw, str):
        return _payload_from_text(raw)
    if isinstance(raw, dict):
        if isinstance(raw.get("records"), list):
            return raw
        response = raw.get("response")
        if isinstance(response, dict) and isinstance(response.get("records"), list):
            return response
        text = extract_llm_text(raw)
        if isinstance(text, str):
            parsed = _payload_from_text(text)
            if parsed is not None:
                return parsed
        if isinstance(response, str):
            return _payload_from_text(response)
    return None


def _cache_key(page_view):
    model = get_env("SILICONFLOW_MODEL", "Qwen/Qwen3.6-35B-A3B")
    material = f"{CACHE_VERSION}|{PROMPT_VERSION}|{model}|{page_view}"
    return hashlib.sha256(material.encode("utf-8")).hexdigest()


def _read_cached_payload(key):
    if not bp_llm_cache_enabled():
        return None
    path = CACHE_DIR / f"{key}.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if data.get("cache_version") != CACHE_VERSION:
        return None
    if data.get("prompt_version") != PROMPT_VERSION:
        return None
    content = data.get("content")
    if not isinstance(content, str) or not content.strip():
        return None
    return _payload_from_text(content)


def _write_cached_payload(key, content):
    if not bp_llm_cache_enabled():
        return
    if not isinstance(content, str) or not content.strip():
        return
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    payload = {
        "cache_version": CACHE_VERSION,
        "prompt_version": PROMPT_VERSION,
        "content": content,
    }
    (CACHE_DIR / f"{key}.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def _response_finish_reason(response):
    if not isinstance(response, dict):
        return ""
    choices = response.get("choices") or []
    if choices and isinstance(choices[0], dict):
        return str(choices[0].get("finish_reason") or "")
    return ""


def _unsupported_thinking_error(exc):
    response = getattr(exc, "response", None)
    status = getattr(response, "status_code", None)
    if status in (400, 422):
        return True
    text = f"{exc} {getattr(response, 'text', '')}".lower()
    return "enable_thinking" in text or "unknown field" in text


def ask_bp_llm(page_text, page_number, use_cache=True):
    """Ask one page and return ``(payload, meta)``; errors never escape."""
    page_view, _ = deidentify_medical_text(normalize_medical_text(page_text))
    key = _cache_key(page_view)
    meta = {
        "api_calls": 0,
        "retries": 0,
        "cache_hits": 0,
        "error": "",
    }
    if use_cache:
        cached = _read_cached_payload(key)
        if cached is not None:
            meta["cache_hits"] = 1
            return cached, meta

    prompt = build_bp_prompt(page_view, page_number)
    last_error = ""
    for attempt in range(2):
        kwargs = {
            "max_tokens": bp_llm_max_tokens(),
            "temperature": 0.0,
        }
        if bp_llm_disable_thinking():
            kwargs["enable_thinking"] = False
        try:
            try:
                response = ask_siliconflow(prompt, **kwargs)
            except Exception as exc:
                if "enable_thinking" not in kwargs or not _unsupported_thinking_error(exc):
                    raise
                kwargs.pop("enable_thinking", None)
                response = ask_siliconflow(prompt, **kwargs)
        except Exception as exc:
            meta["error"] = str(exc)[:500]
            meta["api_calls"] += 1
            return None, meta

        meta["api_calls"] += 1
        payload = parse_bp_llm_response(response)
        truncated = _response_finish_reason(response) == "length"
        if payload is not None and (not truncated or attempt == 1):
            content = extract_llm_text(response)
            if not isinstance(content, str) or not content.strip():
                content = json.dumps(payload, ensure_ascii=False)
            if use_cache:
                _write_cached_payload(key, content)
            meta["retries"] = attempt
            return payload, meta
        last_error = "truncated_json" if truncated else "invalid_json"
        if attempt == 0:
            meta["retries"] = 1

    meta["error"] = last_error or "empty_response"
    return None, meta


def _has_dynamic_evidence(norm_text):
    compact = _compact(norm_text)
    if re.search(r"动态血压|ABPM", compact, re.I):
        return True
    return bool(
        re.search(r"24\s*小时", compact)
        and re.search(r"全天|日间|白天|夜间|睡眠", compact)
    )


def _has_bp_evidence(norm_text):
    compact = _compact(norm_text)
    if re.search(r"\d{2,3}\s*/\s*\d{2,3}", compact):
        return True
    if re.search(
        r"收缩压(?:平均|均值|平均值)?[^。\n]{0,100}舒张压(?:平均|均值|平均值)?\s*[:：]?\s*\d{2,3}",
        compact,
    ):
        return True
    if re.search(
        r"(?:动态血压|血压监测|收缩压和舒张压|收缩压和舒张压均值|收缩压和舒张压平均值)"
        r"[^。；;\n]{0,80}\d{2,3}\s+\d{2,3}",
        norm_text,
    ):
        return True
    return False


def _page_score(norm_text):
    compact = _compact(norm_text)
    score = 0
    if re.search(r"动态血压|ABPM", compact, re.I):
        score += 6
    if re.search(r"24\s*小时", compact):
        score += 2
    labels = re.findall(
        r"24\s*小时|全天|全日|白天(?:清醒)?|日间|夜间(?:睡眠)?|睡眠时段|起床后",
        compact,
    )
    score += min(len(labels), 6)
    pairs = re.findall(r"\d{2,3}\s*/\s*\d{2,3}", compact)
    score += min(len(pairs) * 2, 12)
    if re.search(
        r"收缩压(?:平均|均值|平均值)?[^。\n]{0,100}舒张压(?:平均|均值|平均值)?",
        compact,
    ):
        score += 4
    if re.search(r"20\d{2}\s*[-/.年]\s*\d{1,2}\s*[-/.月]\s*\d{1,2}", compact):
        score += 2
    return score


def select_dynamic_bp_pages(document, max_pages=None):
    """Select report-like pages by dynamic-BP evidence, not by bad OCR."""
    pages = (document or {}).get("pages") or []
    limit = bp_llm_max_pages() if max_pages is None else int(max_pages)
    if limit <= 0:
        return []

    candidates = []
    seen = set()
    for fallback_index, page in enumerate(pages, start=1):
        if not isinstance(page, dict):
            continue
        text = normalize_medical_text(page.get("text", ""))
        compact = _compact(text)
        if not compact or not _has_dynamic_evidence(text) or not _has_bp_evidence(text):
            continue
        if compact in seen:
            continue
        seen.add(compact)
        page_number = page.get("page") or fallback_index
        candidates.append({
            "page": page_number,
            "text": text,
            "score": _page_score(text),
        })

    def sort_key(item):
        page_number = item.get("page")
        if not isinstance(page_number, int):
            page_number = 10 ** 9
        return (-item["score"], page_number)

    candidates.sort(key=sort_key)
    return candidates[:limit]


def validate_bp_llm_record(record, page_view):
    """Validate one model record against the deidentified page text."""
    if isinstance(record, str):
        match = re.search(r"(\d{2,3})\s*[/／\\]\s*(\d{2,3})", record)
        if not match:
            return None
        record = {
            "measurement_type": "",
            "systolic": match.group(1),
            "diastolic": match.group(2),
            "source_text": record,
            "confidence": 0.65,
        }
    if not isinstance(record, dict):
        return None

    systolic = _plain_number(record.get("systolic"))
    diastolic = _plain_number(record.get("diastolic"))
    if not systolic or not diastolic:
        return None
    bp = {"systolic": systolic, "diastolic": diastolic}
    if not valid_bp(bp):
        return None

    measurement_type = _normalize_measurement_type(record.get("measurement_type"))
    if not is_kept_bp_measurement_type(measurement_type):
        return None

    source_text = clean_value(record.get("source_text"))
    if not source_text:
        return None
    page_compact, _page_map = _compact_with_map(page_view)
    source_compact, _source_map = _compact_with_map(source_text)
    if not source_compact or source_compact not in page_compact:
        return None
    if not _value_positions_in_source(source_text, systolic, diastolic):
        return None
    if not _local_reference_check(page_view, source_text):
        return None

    return {
        "measurement_type": measurement_type,
        "systolic": systolic,
        "diastolic": diastolic,
        "source_text": source_text,
        "date_text": str(record.get("date_text") or "").strip(),
        "date_source_text": str(record.get("date_source_text") or "").strip(),
        "date_basis": str(record.get("date_basis") or "").strip(),
        "confidence": _confidence(record.get("confidence")),
    }


def _looks_like_explicit_date(page_view, start, end, bp_position):
    if end > bp_position:
        return False
    if bp_position - end > 260:
        return False
    gap = page_view[end:bp_position]
    if any(mark in gap for mark in ("。", "；", ";", "\n")):
        return False

    before = page_view[max(0, start - 24):start]
    if re.search(
        r"(?:记录日期|记录时间|入院时间|入院日期|出院时间|出院日期|检查时间|检查日期|"
        r"报告时间|报告日期|会诊时间|会诊日期|完成时间)\s*[:：]?\s*$",
        before,
    ):
        return False
    pre_context = page_view[max(0, start - 80):start]
    if re.search(r"姓名|住院号|病案号", pre_context) and not re.search(
        r"动态血压|检查|报告", pre_context
    ):
        return False

    after = page_view[end:end + 40]
    after = re.sub(r"^[\s\"'“”‘’·、,，:：\-—]+", "", after)
    if re.match(
        r"(?:再次?入院记录|出院记录|转入记录|转出记录|会诊记录|手术记录|死亡记录|"
        r"主任医师查房记录|主治医师查房记录|首次病程记录|查房记录|病程记录|入院|住院)",
        after,
    ):
        return False

    context = page_view[max(0, start - 20):min(len(page_view), end + 30)]
    return bool(re.search(r"[（(]|[）)]|医院|检查|报告|动态血压|监测|门诊|入院", context))


def resolve_llm_date(page_view, record, bp_position):
    """Validate a model date and re-derive its basis from page evidence."""
    if bp_position is None or bp_position < 0:
        return {}
    date_text = str(record.get("date_text") or "").strip()
    parsed, parsed_repaired = extract_datetime_info(date_text)
    if not re.match(r"^20\d{2}-\d{2}-\d{2}", parsed):
        return {}
    day = parsed[:10]

    evidence = str(record.get("date_source_text") or "").strip()
    if not evidence:
        return {}
    evidence_compact, _evidence_map = _compact_with_map(evidence)
    page_compact, page_map = _compact_with_map(page_view)
    if not evidence_compact or evidence_compact not in page_compact:
        return {}

    matching_tokens = [
        token for token in iter_datetime_tokens(evidence)
        if token[2][:10] == day
    ]
    if not matching_tokens:
        return {}

    occurrences = [
        occurrence for occurrence in _occurrences(page_compact, evidence_compact)
        if page_map[occurrence] < bp_position
    ]
    if not occurrences:
        return {}

    progress_value, progress_repaired = _progress_note_date(page_view, bp_position)
    header_value, header_repaired, _title = _record_header_date(page_view, bp_position)
    nearest_value, nearest_repaired = nearest_datetime_info(page_view, bp_position)

    bases = []
    for occurrence in occurrences:
        start = page_map[occurrence]
        end = page_map[occurrence + len(evidence_compact) - 1] + 1
        if end > bp_position:
            continue
        window = page_view[max(0, start - 80):min(len(page_view), end + 100)]
        if re.search(
            r"医师签名|医师签字|签名|签字|会诊时间|会诊日期|会诊医师|审核|打印|"
            r"报告医师|申请时间|完成时间",
            window,
        ):
            continue
        if re.search(
            r"(?:CT|MRI|超声|心电图|X线|检验|化验|血常规|生化|尿常规)\s*(?:检查)?\s*$",
            page_view[max(0, start - 24):start],
        ):
            continue

        if (
            nearest_value
            and nearest_value[:10] == day
            and _looks_like_explicit_date(page_view, start, end, bp_position)
        ):
            bases.append(("explicit_nearby", nearest_repaired))
        if progress_value and progress_value[:10] == day:
            bases.append(("progress_note", progress_repaired))
        if header_value and header_value[:10] == day:
            bases.append(("record_header", header_repaired))

    if not bases:
        return {}
    basis, repaired = max(bases, key=lambda item: _DATE_BASIS_PRIORITY.get(item[0], 0))
    token_repaired = any(token[3] for token in matching_tokens)
    return {
        "date_time": day,
        "record_time": parsed,
        "time_source": _BASIS_TIME_SOURCE[basis],
        "basis": basis,
        "date_decision": _BASIS_DECISION[basis],
        "date_source_text": evidence,
        "ocr_repaired": bool(parsed_repaired or repaired or token_repaired),
    }


def _date_evidence_bonus(page_compact, page_map, record, position):
    """Prefer the copy of a repeated report that has the model's date nearby."""
    evidence = record.get("date_source_text") or ""
    evidence_compact, _evidence_map = _compact_with_map(evidence)
    if not evidence_compact:
        return 0
    for occurrence in _occurrences(page_compact, evidence_compact):
        start = page_map[occurrence]
        end = page_map[occurrence + len(evidence_compact) - 1] + 1
        if end <= position and position - end <= 260:
            return 6
    return 0


def locate_record_position(page_view, record, used_offsets, existing_pairs=None):
    """Find the page offset of the value, consuming duplicate occurrences."""
    page_compact, page_map = _compact_with_map(page_view)
    source_text = record.get("source_text", "")
    source_compact, _source_map = _compact_with_map(source_text)
    if not source_compact:
        return None

    systolic = str(record.get("systolic", ""))
    diastolic = str(record.get("diastolic", ""))
    value_positions = _value_positions_in_source(source_text, systolic, diastolic)
    if not value_positions:
        return None
    occurrences = _occurrences(page_compact, source_compact)
    if not occurrences:
        return None

    best = None
    for occurrence in occurrences:
        for local_index, kind, raw_pair in value_positions:
            page_index = occurrence + local_index
            if page_index >= len(page_map):
                continue
            original_position = page_map[page_index]
            if original_position in used_offsets:
                continue

            value_repaired = False
            if kind == "spaced":
                if not existing_pairs or not raw_pair:
                    continue
                repaired_pair = repair_spaced_dynamic_bp_pair(
                    raw_pair[0], raw_pair[1], existing_pairs
                )
                if repaired_pair != (systolic, diastolic):
                    continue
                value_repaired = True

            rule_type = dynamic_bp_type_for_position(page_view, original_position)
            if rule_type and not is_kept_bp_measurement_type(rule_type):
                continue
            if rule_type == record.get("measurement_type"):
                score = 12
            elif rule_type:
                score = 4
            else:
                score = 1
            score += _date_evidence_bonus(
                page_compact, page_map, record, original_position
            )
            candidate = (
                score,
                -original_position,
                original_position,
                value_repaired,
                rule_type,
            )
            if best is None or candidate[:2] > best[:2]:
                best = candidate

    if best is None:
        return None
    _score, _negative_position, position, value_repaired, rule_type = best
    used_offsets.add(position)
    return {
        "position": position,
        "value_repaired": value_repaired,
        "rule_type": rule_type,
    }


def _global_source_bounds(normalized_text, source_text):
    global_compact, global_map = _compact_with_map(normalized_text)
    source_compact, _source_map = _compact_with_map(source_text)
    if not global_compact or not source_compact:
        return None, None
    occurrences = _occurrences(global_compact, source_compact)
    if len(occurrences) != 1:
        return None, None
    start = global_map[occurrences[0]]
    end = global_map[occurrences[0] + len(source_compact) - 1] + 1
    return start, end


def _global_value_bounds(normalized_text, page_view, position, systolic, diastolic):
    """Map a page-local value position onto the normalized full text.

    ``source_text`` may cover a whole sentence with multiple values, so using
    its start for every record would give the same offset to the 全天 and 日间
    copies. Mapping the value itself keeps duplicate periods distinct.
    """
    page_compact, _page_map = _compact_with_map(page_view)
    global_compact, global_map = _compact_with_map(normalized_text)
    pair = f"{systolic}/{diastolic}"
    local_index = len(_compact(page_view[:position]))
    if not page_compact.startswith(pair, local_index):
        return None, None
    page_occurrences = _occurrences(global_compact, page_compact)
    if not page_occurrences:
        return None, None
    global_index = page_occurrences[0] + local_index
    if global_compact[global_index:global_index + len(pair)] != pair:
        return None, None
    return (
        global_map[global_index],
        global_map[global_index + len(pair) - 1] + 1,
    )


def _model_name():
    return get_env("SILICONFLOW_MODEL", "Qwen/Qwen3.6-35B-A3B")


def build_llm_bp_records(page, payload, rule_records=None, normalized_text="", existing_pairs=None):
    """Validate/locate every model record for one page and build raw records."""
    page = page or {}
    page_number = page.get("page")
    page_view, _ = deidentify_medical_text(
        normalize_medical_text(page.get("text", ""))
    )
    records = payload.get("records", []) if isinstance(payload, dict) else []
    if existing_pairs is None:
        existing_pairs = _existing_pairs(rule_records or [])

    used_offsets = set()
    accepted = []
    rejected = []
    for raw_record in records:
        candidate = validate_bp_llm_record(raw_record, page_view)
        if candidate is None:
            rejected.append({
                "page": page_number,
                "reason": "invalid_record",
                "source_text": str(raw_record)[:160],
            })
            continue

        located = locate_record_position(
            page_view, candidate, used_offsets, existing_pairs
        )
        if located is None:
            rejected.append({
                "page": page_number,
                "reason": "source_not_located",
                "source_text": candidate["source_text"][:160],
            })
            continue

        position = located["position"]
        rule_type = located["rule_type"]
        if rule_type and not is_kept_bp_measurement_type(rule_type):
            rejected.append({
                "page": page_number,
                "reason": "out_of_scope_type",
                "source_text": candidate["source_text"][:160],
            })
            continue
        measurement_type = rule_type or candidate["measurement_type"]
        if not is_kept_bp_measurement_type(measurement_type):
            rejected.append({
                "page": page_number,
                "reason": "out_of_scope_type",
                "source_text": candidate["source_text"][:160],
            })
            continue

        rule_resolution = dynamic_bp_date_resolution(page_view, position)
        llm_date = resolve_llm_date(page_view, candidate, position)
        rule_date = rule_resolution.get("date_time", "") or ""
        use_llm_date = False
        if llm_date:
            basis = llm_date.get("basis")
            if basis in ("explicit_nearby", "progress_note"):
                use_llm_date = True
            elif basis == "record_header" and not rule_date:
                use_llm_date = True
        if use_llm_date:
            date_time = llm_date["date_time"]
            record_time = llm_date["record_time"]
            time_source = llm_date["time_source"]
            date_decision = llm_date["date_decision"]
        elif rule_date:
            date_time = rule_date
            record_time = rule_resolution.get("record_time", "")
            time_source = rule_resolution.get("time_source", "")
            date_decision = "rule"
        else:
            date_time = ""
            record_time = ""
            time_source = "dynamic_bp_time_unknown"
            date_decision = "none"

        date_conflict = bool(
            rule_date and date_time and rule_date[:10] != date_time[:10]
        )
        confidence = min(candidate.get("confidence", 0.70), 0.70)
        if located.get("value_repaired"):
            confidence = min(confidence, 0.60)
        source_start, source_end = _global_value_bounds(
            normalized_text,
            page_view,
            position,
            candidate["systolic"],
            candidate["diastolic"],
        )
        if source_start is None:
            source_start, source_end = _global_source_bounds(
                normalized_text, candidate["source_text"]
            )
        context = _source_window(page_view, position, position + 1)[:400]
        stage_with_date = f"动态血压（{date_time}）" if date_time else "动态血压"
        llm_meta = {
            "matched": False,
            "page_number": page_number,
            "llm_model": _model_name(),
            "llm_source_text": candidate["source_text"],
            "date_basis": llm_date.get("basis", "") if llm_date else "",
            "rule_date_candidate": rule_date,
            "date_decision": date_decision,
            "date_conflict": date_conflict,
            "value_repaired": bool(located.get("value_repaired")),
            "position_mapped": True,
        }
        accepted.append({
            "index": 0,
            "stage": "动态血压",
            "stage_with_date": stage_with_date,
            "date": date_time[:10] if date_time else "",
            "date_time": date_time,
            "record_time": record_time,
            "time_start": "",
            "time_end": "",
            "time_precision": "day" if date_time else "unknown",
            "time_text": "",
            "time_source": time_source,
            "event_type": "hospitalization",
            "event_time": "",
            "relative_time": "",
            "section": "动态血压",
            "department": nearest_department(page_view, position),
            "location_confidence": 0.70,
            "measurement_type": measurement_type,
            "review_status": LLM_REVIEW_STATUS,
            "confidence": confidence,
            "source_text": candidate["source_text"],
            "admission_index": nearest_admission_index(page_view, position),
            "blood_pressure": {
                "systolic": candidate["systolic"],
                "diastolic": candidate["diastolic"],
                "raw": f"{candidate['systolic']}/{candidate['diastolic']}mmHg",
            },
            "context": context,
            "source_start": source_start,
            "source_end": source_end,
            "is_reference": False,
            "page_number": page_number,
            "extraction_source": "llm",
            "llm_extraction": llm_meta,
        })
    return accepted, rejected, page_view


def _apparent_type_parts(measurement_type):
    compact = _compact(measurement_type)
    return [part for part in re.split(r"[、,，/]", compact) if part]


def _types_match(rule_type, llm_type):
    if not llm_type:
        return False
    if rule_type == llm_type:
        return True
    return llm_type in _apparent_type_parts(rule_type)


def _existing_pairs(records):
    pairs = set()
    for record in records or []:
        if not isinstance(record, dict):
            continue
        bp = record.get("blood_pressure") or {}
        systolic = str(bp.get("systolic", ""))
        diastolic = str(bp.get("diastolic", ""))
        if systolic and diastolic:
            pairs.add((systolic, diastolic))
    return pairs


def _candidate_quality(record):
    meta = record.get("llm_extraction") or {}
    basis = meta.get("date_basis") or ""
    score = _DATE_BASIS_PRIORITY.get(basis, 0)
    score += _confidence(record.get("confidence"), 0.0)
    if "mmHg" in str(record.get("source_text", "")):
        score += 0.20
    if meta.get("value_repaired"):
        score -= 0.20
    return score


def _dedupe_llm_candidates(records):
    selected = {}
    order = []
    for record in records:
        bp = record.get("blood_pressure") or {}
        key = (
            str(bp.get("systolic", "")),
            str(bp.get("diastolic", "")),
            str(record.get("measurement_type", "")),
        )
        if key not in selected:
            selected[key] = record
            order.append(key)
        elif _candidate_quality(record) > _candidate_quality(selected[key]):
            selected[key] = record
    return [selected[key] for key in order]


def _rule_page_number(record, rule_page_numbers):
    if record.get("_rule_page_number") is not None:
        return record.get("_rule_page_number")
    if rule_page_numbers:
        page = rule_page_numbers.get(id(record))
        if page is not None:
            return page
    return record.get("page_number")


def _find_value_conflict(candidate, rules, rule_page_numbers):
    candidate_bp = candidate.get("blood_pressure") or {}
    candidate_pair = (
        str(candidate_bp.get("systolic", "")),
        str(candidate_bp.get("diastolic", "")),
    )
    candidate_page = candidate.get("page_number")
    if candidate_page is None:
        return None
    for rule in rules:
        page = _rule_page_number(rule, rule_page_numbers)
        if page is None or page != candidate_page:
            continue
        if not _types_match(rule.get("measurement_type", ""), candidate.get("measurement_type", "")):
            continue
        bp = rule.get("blood_pressure") or {}
        rule_pair = (
            str(bp.get("systolic", "")),
            str(bp.get("diastolic", "")),
        )
        if rule_pair != candidate_pair:
            return rule
    return None


def merge_bp_records(rule_records, llm_records, rule_page_numbers=None):
    """Merge validated LLM candidates without renumbering rule records."""
    rules = []
    for record in rule_records or []:
        if not isinstance(record, dict):
            continue
        copied = dict(record)
        page_number = _rule_page_number(record, rule_page_numbers)
        if page_number is not None:
            copied["_rule_page_number"] = page_number
        rules.append(copied)
    candidates = _dedupe_llm_candidates([
        record for record in (llm_records or []) if isinstance(record, dict)
    ])
    stats = {
        "records_added": 0,
        "records_matched": 0,
        "date_overrides": 0,
        "value_conflicts": 0,
        "value_conflicts_detail": [],
    }
    used_candidates = set()

    for rule_index, rule in enumerate(rules):
        rule_bp = rule.get("blood_pressure") or {}
        rule_pair = (
            str(rule_bp.get("systolic", "")),
            str(rule_bp.get("diastolic", "")),
        )
        match_index = None
        for candidate_index, candidate in enumerate(candidates):
            if candidate_index in used_candidates:
                continue
            candidate_bp = candidate.get("blood_pressure") or {}
            candidate_pair = (
                str(candidate_bp.get("systolic", "")),
                str(candidate_bp.get("diastolic", "")),
            )
            if candidate_pair != rule_pair:
                continue
            if not _types_match(
                rule.get("measurement_type", ""),
                candidate.get("measurement_type", ""),
            ):
                continue
            match_index = candidate_index
            break
        if match_index is None:
            continue

        used_candidates.add(match_index)
        candidate = candidates[match_index]
        updated = dict(rule)
        updated_meta = dict(updated.get("llm_extraction") or {})
        candidate_meta = dict(candidate.get("llm_extraction") or {})
        candidate_meta["matched"] = True
        candidate_meta["pages"] = [candidate.get("page_number")]
        updated_meta.update(candidate_meta)
        updated["llm_extraction"] = updated_meta
        if updated_meta:
            updated["extraction_source"] = "rule+llm"
        if updated.get("page_number") in (None, "") and candidate.get("page_number"):
            updated["page_number"] = candidate.get("page_number")

        rule_date = str(updated.get("date_time") or updated.get("date") or "")
        candidate_date = str(candidate.get("date_time") or "")
        decision = str(candidate_meta.get("date_decision") or "")
        use_llm_date = bool(
            candidate_date
            and decision.startswith("llm_")
            and decision != "llm_record_header"
        )
        if decision == "llm_record_header" and candidate_date and not rule_date:
            use_llm_date = True
        if use_llm_date and rule_date and rule_date[:10] == candidate_date[:10]:
            use_llm_date = False
        if use_llm_date:
            updated["date_time"] = candidate_date
            updated["date"] = candidate_date[:10]
            updated["record_time"] = candidate.get("record_time", "")
            updated["time_source"] = candidate.get("time_source", "")
            updated["time_precision"] = "day"
            updated["stage_with_date"] = f"动态血压（{candidate_date}）"
            updated["review_status"] = LLM_REVIEW_STATUS
            updated["confidence"] = min(
                _confidence(updated.get("confidence"), 0.70), 0.70
            )
            updated["event_time"] = ""
            stats["date_overrides"] += 1
        if rule_date and candidate_date and rule_date[:10] != candidate_date[:10]:
            updated_meta["date_conflict"] = True
            updated_meta["rule_date_candidate"] = rule_date
        rules[rule_index] = updated
        stats["records_matched"] += 1

    next_index = 0
    for rule in rules:
        try:
            next_index = max(next_index, int(rule.get("index") or 0))
        except (TypeError, ValueError):
            continue
    next_index += 1

    for candidate_index, candidate in enumerate(candidates):
        if candidate_index in used_candidates:
            continue
        conflict = _find_value_conflict(candidate, rules, rule_page_numbers)
        if conflict is not None:
            stats["value_conflicts"] += 1
            stats["value_conflicts_detail"].append({
                "page_number": candidate.get("page_number"),
                "measurement_type": candidate.get("measurement_type", ""),
                "llm_value": candidate.get("source_text", ""),
                "rule_value": conflict.get("source_text", ""),
            })
            continue
        appended = dict(candidate)
        appended["index"] = next_index
        next_index += 1
        rules.append(appended)
        stats["records_added"] += 1

    for record in rules:
        record.pop("_rule_page_number", None)
    return rules, stats


def _page_ranges(document, normalized_text):
    """Map each page's compact text onto global positions, best effort."""
    pages = (document or {}).get("pages") or []
    global_compact, global_map = _compact_with_map(normalized_text)
    ranges = []
    cursor = 0
    for fallback_index, page in enumerate(pages, start=1):
        if not isinstance(page, dict):
            continue
        page_compact = _compact(normalize_medical_text(page.get("text", "")))
        if not page_compact:
            continue
        index = global_compact.find(page_compact, cursor)
        if index < 0:
            index = global_compact.find(page_compact)
        if index < 0:
            continue
        start = global_map[index]
        end = global_map[index + len(page_compact) - 1] + 1
        ranges.append((page.get("page") or fallback_index, start, end))
        cursor = index + len(page_compact)
    return ranges


def _page_number_for_position(ranges, position):
    if position is None:
        return None
    try:
        value = int(position)
    except (TypeError, ValueError):
        return None
    for page_number, start, end in ranges:
        if start <= value < end:
            return page_number
    return None


def _new_stats():
    return {
        "selected_pages": [],
        "processed_pages": 0,
        "api_calls": 0,
        "retries": 0,
        "cache_hits": 0,
        "records_returned": 0,
        "records_valid": 0,
        "records_added": 0,
        "records_matched": 0,
        "records_rejected": 0,
        "date_overrides": 0,
        "value_conflicts": 0,
        "value_conflicts_detail": [],
        "errors": [],
        "rejected": [],
    }


def enrich_dynamic_bp_records(
    document,
    normalized_text,
    raw,
    enabled=None,
    max_pages=None,
    use_cache=True,
):
    """Pipeline entry point: no-op unless the opt-in BP LLM assist is on."""
    if not bp_llm_enabled(enabled):
        return raw
    if not isinstance(raw, dict):
        return raw

    stats = _new_stats()
    raw["llm_bp_extraction"] = stats
    try:
        pages = select_dynamic_bp_pages(document, max_pages=max_pages)
        stats["selected_pages"] = [
            {"page": page.get("page"), "score": page.get("score", 0)}
            for page in pages
        ]
        rule_records = [
            record for record in (raw.get("blood_pressure_records") or [])
            if isinstance(record, dict)
        ]
        ranges = _page_ranges(document, normalized_text)
        rule_page_numbers = {}
        for record in rule_records:
            page_number = record.get("page_number")
            if page_number in (None, ""):
                page_number = _page_number_for_position(ranges, record.get("source_start"))
            if page_number not in (None, ""):
                rule_page_numbers[id(record)] = page_number
        existing_pairs = _existing_pairs(rule_records)

        llm_records = []
        for page in pages:
            stats["processed_pages"] += 1
            try:
                page_view, _ = deidentify_medical_text(
                    normalize_medical_text(page.get("text", ""))
                )
                payload, meta = ask_bp_llm(
                    page_view, page.get("page"), use_cache=use_cache
                )
                stats["api_calls"] += int(meta.get("api_calls") or 0)
                stats["retries"] += int(meta.get("retries") or 0)
                stats["cache_hits"] += int(meta.get("cache_hits") or 0)
                if meta.get("error"):
                    stats["errors"].append(
                        f"page {page.get('page')}: {meta['error']}"
                    )
                if payload is None:
                    continue
                records = payload.get("records") or []
                stats["records_returned"] += len(records)
                accepted, rejected, _page_view = build_llm_bp_records(
                    page,
                    payload,
                    rule_records=rule_records,
                    normalized_text=normalized_text,
                    existing_pairs=existing_pairs,
                )
                llm_records.extend(accepted)
                stats["records_valid"] += len(accepted)
                stats["records_rejected"] += len(rejected)
                stats["rejected"].extend(rejected[:20])
            except Exception as exc:
                stats["errors"].append(f"page {page.get('page')}: {exc}")

        merged, merge_stats = merge_bp_records(
            rule_records, llm_records, rule_page_numbers=rule_page_numbers
        )
        raw["blood_pressure_records"] = merged
        for key in (
            "records_added", "records_matched", "date_overrides",
            "value_conflicts", "value_conflicts_detail",
        ):
            stats[key] = merge_stats.get(key, stats.get(key))
    except Exception as exc:
        stats["errors"].append(str(exc))
    return raw
