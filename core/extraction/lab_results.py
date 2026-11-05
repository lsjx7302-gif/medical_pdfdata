"""Rule-based extraction of laboratory items from Chinese medical text.

The sample records write lab results as prose rather than tables, for example::

    化验血常规：白细胞 13.1#10「9/L，血红蛋白 102g/L，血小板 340#10 9/L
    复查肾功三项：肌酐 169 4mol/L，尿酸 644 4mol/L，尿素 25.65mmol/L

This module extracts a conservative first version: known item name + value +
unit, with specimen/section context, nearby date, reference range and an
abnormal marker when the text provides one. It does not invent units or
reference ranges.
"""

import re

from core.extraction.text import normalize_medical_text
from core.extraction.time_binding import extract_datetime


# name / aliases / default unit / default specimen / generic blood+urine name.
LAB_ITEMS = [
    {"name": "白细胞计数", "aliases": ["白细胞计数", "白细胞"], "unit": "10^9/L", "specimen": "全血", "generic": "白细胞"},
    {"name": "中性粒细胞百分数", "aliases": ["中性粒细胞百分数", "中性粒细胞百分比", "中性粒细胞"], "unit": "%", "specimen": "全血"},
    {"name": "血红蛋白", "aliases": ["血红蛋白", "血红蛎白", "HGB", "Hb"], "unit": "g/L", "specimen": "全血"},
    {"name": "血小板计数", "aliases": ["血小板计数", "血小板"], "unit": "10^9/L", "specimen": "全血"},
    {"name": "红细胞计数", "aliases": ["红细胞计数", "红细胞"], "unit": "10^12/L", "specimen": "全血", "generic": "红细胞"},
    {"name": "肌酐", "aliases": ["血肌酐", "肌酐", "Cr"], "unit": "μmol/L", "specimen": "血清"},
    {"name": "尿酸", "aliases": ["血尿酸", "尿酸", "UA"], "unit": "μmol/L", "specimen": "血清"},
    {"name": "尿素", "aliases": ["尿素氮", "尿素", "BUN"], "unit": "mmol/L", "specimen": "血清"},
    {"name": "碳酸氢盐", "aliases": ["碳酸氢盐", "碳酸氢根", "碣酸氢盐", "HCO3"], "unit": "mmol/L", "specimen": "血清"},
    {"name": "阴离子间隙", "aliases": ["阴离子间隙", "AG"], "unit": "", "specimen": "血清"},
    {"name": "离子钙", "aliases": ["离子钙", "游离钙"], "unit": "mmol/L", "specimen": "血清"},
    {"name": "丙氨酸氨基转移酶", "aliases": ["丙氨酸氨基转移酶", "谷丙转氨酶", "ALT"], "unit": "U/L", "specimen": "血清"},
    {"name": "天门冬氨酸氨基转移酶", "aliases": ["天门冬氨酸氨基转移酶", "谷草转氨酶", "AST"], "unit": "U/L", "specimen": "血清"},
    {"name": "总胆红素", "aliases": ["总胆红素", "TBIL"], "unit": "μmol/L", "specimen": "血清"},
    {"name": "白蛋白", "aliases": ["白蛋白", "ALB"], "unit": "g/L", "specimen": "血清"},
    {"name": "总蛋白", "aliases": ["总蛋白", "TP"], "unit": "g/L", "specimen": "血清"},
    {"name": "总胆固醇", "aliases": ["总胆固醇", "TC"], "unit": "mmol/L", "specimen": "血清"},
    {"name": "甘油三酯", "aliases": ["甘油三酯", "TG"], "unit": "mmol/L", "specimen": "血清"},
    {"name": "低密度脂蛋白胆固醇", "aliases": ["低密度脂蛋白胆固醇", "低密度脂蛋白", "LDL-C", "LDL"], "unit": "mmol/L", "specimen": "血清"},
    {"name": "高密度脂蛋白胆固醇", "aliases": ["高密度脂蛋白胆固醇", "高密度脂蛋白", "HDL-C", "HDL"], "unit": "mmol/L", "specimen": "血清"},
    {"name": "葡萄糖", "aliases": ["空腹血糖", "血糖", "葡萄糖", "GLU"], "unit": "mmol/L", "specimen": "血清"},
    {"name": "糖化血红蛋白", "aliases": ["糖化血红蛋白", "HbA1c", "A1C"], "unit": "%", "specimen": "全血"},
    {"name": "血清铁", "aliases": ["血清铁", "血铁"], "unit": "μmol/L", "specimen": "血清"},
    {"name": "铁蛋白", "aliases": ["铁蛋白", "SF"], "unit": "ng/mL", "specimen": "血清"},
    {"name": "C反应蛋白", "aliases": ["C反应蛋白", "CRP"], "unit": "mg/L", "specimen": "血清"},
    {"name": "降钙素原", "aliases": ["降钙素原", "PCT"], "unit": "ng/mL", "specimen": "血清"},
    {"name": "肌钙蛋白I", "aliases": ["肌钙蛋白I", "肌钙蛋白", "cTnI"], "unit": "ng/mL", "specimen": "血清"},
    {"name": "肌酸激酶同工酶", "aliases": ["肌酸激酶同工酶", "CK-MB"], "unit": "U/L", "specimen": "血清"},
    {"name": "乳酸脱氢酶", "aliases": ["乳酸脱氢酶", "LDH"], "unit": "U/L", "specimen": "血清"},
    {"name": "凝血酶原时间", "aliases": ["凝血酶原时间", "PT"], "unit": "s", "specimen": "血浆"},
    {"name": "D-二聚体", "aliases": ["D-二聚体", "D二聚体"], "unit": "mg/L", "specimen": "血浆"},
    {"name": "尿蛋白", "aliases": ["尿蛋白", "蛋白"], "unit": "", "specimen": "尿液", "generic": "蛋白"},
    {"name": "尿白细胞", "aliases": ["尿白细胞"], "unit": "/HP", "specimen": "尿液"},
    {"name": "尿红细胞", "aliases": ["尿红细胞"], "unit": "/HPF", "specimen": "尿液"},
    {"name": "白细胞酯酶", "aliases": ["白细胞酯酶"], "unit": "", "specimen": "尿液"},
]

# Deliberately broad plausibility windows; they only reject OCR concatenation
# such as "血红蛋白 1628g/L" (the other copy says 162 g/L), not clinical
# outliers.
PLAUSIBLE_RANGES = {
    "白细胞计数": (0, 200),
    "中性粒细胞百分数": (0, 100),
    "血红蛋白": (10, 300),
    "血小板计数": (1, 2000),
    "红细胞计数": (0.1, 12),
    "肌酐": (1, 5000),
    "尿酸": (1, 3000),
    "尿素": (0.1, 200),
    "碳酸氢盐": (1, 80),
    "阴离子间隙": (-10, 100),
    "离子钙": (0.1, 5),
    "丙氨酸氨基转移酶": (0, 20000),
    "天门冬氨酸氨基转移酶": (0, 20000),
    "总胆红素": (0, 1000),
    "白蛋白": (1, 100),
    "总蛋白": (1, 150),
    "总胆固醇": (0.1, 30),
    "甘油三酯": (0.1, 50),
    "低密度脂蛋白胆固醇": (0.1, 20),
    "高密度脂蛋白胆固醇": (0.1, 10),
    "葡萄糖": (0.1, 60),
    "糖化血红蛋白": (1, 25),
    "血清铁": (0.1, 100),
    "铁蛋白": (0, 10000),
    "C反应蛋白": (0, 500),
    "降钙素原": (0, 1000),
    "肌钙蛋白I": (0, 100),
    "肌酸激酶同工酶": (0, 20000),
    "乳酸脱氢酶": (0, 20000),
    "凝血酶原时间": (1, 200),
    "D-二聚体": (0, 100),
    "尿白细胞": (0, 10000),
    "尿红细胞": (0, 10000),
}

_ALIAS_LOOKUP = {}
for _item in LAB_ITEMS:
    for _alias in _item["aliases"]:
        _ALIAS_LOOKUP[_alias.lower()] = _item
_ALIASES = sorted(_ALIAS_LOOKUP, key=len, reverse=True)
_ALIAS_PATTERN = re.compile(
    r"(" + "|".join(re.escape(x) for x in _ALIASES) + r")",
    re.IGNORECASE,
)

_NUMBER_RE = re.compile(r"\s*([<>]?)\s*(-?\d+(?:\s*\.\s*\d+)?)")
_QUALITATIVE_RE = re.compile(r"\s*(\+-|\+{1,4}|\d\+)")
_VALUE_GAP_RE = re.compile(r"\s*(?:(?:最低|最高|为|约|值|结果)\s*)*")
_UNIT_RE = re.compile(
    r"^\s*(#?\s*[lI|]?\s*[xX*×]?\s*10\s*[\^]?\s*[\"“”「”]?\s*(?:9|12)\s*/\s*L"
    r"|g\s*/\s*L"
    r"|mg\s*/\s*[dD][lL]"
    r"|mg\s*/\s*L"
    r"|ng\s*/\s*mL"
    r"|mmol\s*/\s*L"
    r"|mmo[1lI]\s*/\s*L"
    r"|[uμh4]\s*mol\s*/\s*L"
    r"|U\s*/\s*L"
    r"|IU\s*/\s*L"
    r"|%"
    r"|s\b"
    r"|/HPF?"
    r"|ml/min/1\.73m2"
    r"|次/分)",
    re.IGNORECASE,
)
_RANGE_RE = re.compile(
    r"\s*[\(（\[]?\s*(-?\d+(?:\.\d+)?)\s*[-~—]\s*(-?\d+(?:\.\d+)?)\s*[\)）\]]?"
)
_MARKER_RE = re.compile(r"\s*(↑|↓|偏高|偏低|[HL])(?![A-Za-z])")
_DATE_TOKEN_RE = re.compile(
    r"20\d{2}\s*[-/.年]\s*\d{1,2}\s*[-/.月]\s*\d{1,2}\s*日?"
)

# Panel headers and record dates are often written a few hundred characters
# before the values (for example "2026-04-27 清河县中医院 高血压五项 : ...").
# 250 characters was too short to reach them. Do not cross a new admission,
# progress-note, discharge or consultation boundary: a date from the previous
# section must not be attached to labs in the next one.
_DATE_LOOKBACK_CHARS = 800
_DATE_BOUNDARY_RE = re.compile(
    r"(第\s*\d+\s*次入院|出院记录|出院诊断|会诊记录|病程记录|查房记录|手术记录)"
)
_DATE_BOUNDARY_SLACK = 20


def _nearest_date(text, start, max_back=_DATE_LOOKBACK_CHARS):
    window_start = max(0, start - max_back)
    window = text[window_start:start]
    matches = list(_DATE_TOKEN_RE.finditer(window))
    for match in reversed(matches):
        between = window[match.end():]
        boundaries = list(_DATE_BOUNDARY_RE.finditer(between))
        # The lab belongs to the last section opened between the date and the
        # lab. If that boundary is right after the date, the date is that
        # section's header ("2026-05-01 10:40 主任医师查房记录"). If it is
        # farther away, the date belongs to an earlier section and must be
        # skipped.
        if boundaries and boundaries[-1].start() > _DATE_BOUNDARY_SLACK:
            continue
        parsed = extract_datetime(match.group(0))
        if parsed:
            return parsed
    return ""


def _clean_number(value):
    return re.sub(r"\s*\.\s*", ".", str(value or "")).strip()


def normalize_lab_unit(unit):
    value = str(unit or "").strip()
    if not value:
        return ""
    compact = re.sub(r"\s+", "", value)
    if re.search(r"10[\^]?[\"“”「”]?(?:9|12)/L", compact):
        return "10^9/L" if "9" in compact else "10^12/L"
    if re.search(r"[uμh4]mol/L", compact, re.IGNORECASE):
        return "μmol/L"
    if re.search(r"mmo[1lI]/L", compact):
        return "mmol/L"
    if re.search(r"mg/dl", compact, re.IGNORECASE):
        return "mg/dL"
    if re.search(r"ng/ml", compact, re.IGNORECASE):
        return "ng/mL"
    if re.search(r"mg/l", compact, re.IGNORECASE):
        return "mg/L"
    if re.search(r"g/l", compact, re.IGNORECASE):
        return "g/L"
    if re.search(r"iu/l", compact, re.IGNORECASE):
        return "IU/L"
    if re.search(r"u/l", compact, re.IGNORECASE):
        return "U/L"
    if compact in {"%", "/HP", "/HPF", "s", "次/分"}:
        return compact
    if compact.lower().startswith("ml/min"):
        return "ml/min/1.73m2"
    return value


def _specimen_for(text, start, item):
    window = text[max(0, start - 60):start]
    tail = window[-40:]
    default = item.get("specimen", "")
    urine_panel = re.search(r"(尿常规|尿液|尿沉渣|尿分析)\s*[:：]", tail)
    stool_panel = re.search(r"(便常规|粪便|大便)\s*[:：]", tail)
    # Cell-count and hemoglobin items belong to whole blood by default.
    if default == "全血":
        if stool_panel:
            return "粪便"
        if urine_panel:
            return "尿液"
        return "全血"
    if default == "血浆":
        return "血浆"
    if default == "尿液":
        return "尿液"
    # Chemistry items are serum unless the immediately preceding panel is a
    # urine panel. Do not let a nearby "血浆" or later "尿液分析" relabel them.
    if urine_panel:
        return "尿液"
    return "血清"


def _canonical_name(item, specimen):
    generic = item.get("generic")
    if generic == "白细胞":
        return "尿白细胞" if specimen == "尿液" else "白细胞计数"
    if generic == "红细胞":
        return "尿红细胞" if specimen == "尿液" else "红细胞计数"
    if generic == "蛋白":
        return "尿蛋白" if specimen == "尿液" else ""
    return item["name"]


def _abnormal(value, unit, range_match, marker):
    if marker:
        marker = marker.strip()
        if marker in {"↑", "偏高", "H"}:
            return "↑"
        if marker in {"↓", "偏低", "L"}:
            return "↓"
    if range_match:
        try:
            number = float(value)
            low = float(range_match.group(1))
            high = float(range_match.group(2))
        except (TypeError, ValueError):
            return ""
        if number < low:
            return "↓"
        if number > high:
            return "↑"
        return "正常"
    return ""


def extract_lab_results(text):
    """Extract known laboratory items from normalized medical text."""
    text = normalize_medical_text(text or "")
    results = []
    seen = set()
    for match in _ALIAS_PATTERN.finditer(text):
        alias = match.group(1)
        item = _ALIAS_LOOKUP.get(alias.lower())
        if not item:
            continue
        start = match.start()
        end = match.end()
        rest = text[end:end + 100]
        # Allow "血红蛋白最低 89g/L" / "肌酐为 169 μmol/L" and similar
        # qualifier words between the item name and the value.
        gap = _VALUE_GAP_RE.match(rest)
        value_text = rest[gap.end():]
        qualitative = _QUALITATIVE_RE.match(value_text)
        number = None if qualitative else _NUMBER_RE.match(value_text)
        if not qualitative and not number:
            continue
        specimen = _specimen_for(text, start, item)
        name = _canonical_name(item, specimen)
        if not name:
            continue
        unit_match = None
        if qualitative:
            raw_value = qualitative.group(1)
            value = raw_value
            cursor = gap.end() + qualitative.end()
            unit_match = _UNIT_RE.match(rest[cursor:])
            unit = normalize_lab_unit(unit_match.group(1)) if unit_match else ""
            confidence = 0.75
        else:
            sign = number.group(1)
            value = _clean_number(number.group(2))
            raw_value = sign + value
            cursor = gap.end() + number.end()
            unit_match = _UNIT_RE.match(rest[cursor:])
            unit = normalize_lab_unit(unit_match.group(1)) if unit_match else ""
            raw_value = raw_value + (unit_match.group(1) if unit_match else "")
            confidence = 0.90 if unit else 0.80
        unit_end = cursor + (unit_match.end() if unit_match else 0)
        tail = rest[unit_end:]
        range_match = _RANGE_RE.match(tail)
        # H/L markers inside a unit (g/L, 10^9/L) must not be treated as
        # "high/low"; only look before the unit or immediately after it.
        marker_match = _MARKER_RE.match(tail) or _MARKER_RE.search(
            rest[:cursor]
        )
        marker = marker_match.group(1) if marker_match else ""
        if qualitative:
            if value == "-":
                abnormal = "阴性"
            elif value == "+-":
                abnormal = "弱阳性"
            else:
                abnormal = "阳性"
        else:
            abnormal = _abnormal(value, unit, range_match, marker)
        if not qualitative:
            try:
                numeric = float(value)
            except (TypeError, ValueError):
                continue
            bounds = PLAUSIBLE_RANGES.get(name)
            if bounds and not (bounds[0] <= numeric <= bounds[1]):
                continue
        date_time = _nearest_date(text, start)
        source_start = start
        source_end = end + unit_end
        source_text = text[max(0, start - 30):min(len(text), source_end + 30)]
        key = (name, value, unit, source_start)
        if key in seen:
            continue
        seen.add(key)
        results.append({
            "name": name,
            "raw_value": raw_value,
            "value": value,
            "unit": unit,
            "specimen": specimen,
            "date_time": date_time,
            "time_source": "检验附近日期" if date_time else "",
            "abnormal_flag": abnormal,
            "reference_range": (
                f"{range_match.group(1)}-{range_match.group(2)}" if range_match else ""
            ),
            "source_text": source_text,
            "source_start": source_start,
            "source_end": source_end,
            "confidence": confidence,
        })
    results.sort(key=lambda item: item.get("source_start", 0))
    return results
