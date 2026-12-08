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
    {"name": "阴离子间隙", "aliases": ["阴离子间隙", "AG"], "unit": "mmol/L", "specimen": "血清"},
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
    # Differential / red-cell indices.
    {"name": "淋巴细胞百分数", "aliases": ["淋巴细胞百分数", "淋巴细胞百分比"], "unit": "%", "specimen": "全血"},
    {"name": "中性粒细胞绝对值", "aliases": ["中性粒细胞绝对值"], "unit": "10^9/L", "specimen": "全血"},
    {"name": "淋巴细胞绝对值", "aliases": ["淋巴细胞绝对值"], "unit": "10^9/L", "specimen": "全血"},
    {"name": "红细胞压积", "aliases": ["红细胞压积", "血细胞比容", "HCT"], "unit": "%", "specimen": "全血"},
    {"name": "平均红细胞体积", "aliases": ["平均红细胞体积", "MCV"], "unit": "fL", "specimen": "全血"},
    {"name": "平均红细胞血红蛋白量", "aliases": ["平均红细胞血红蛋白量", "MCH"], "unit": "pg", "specimen": "全血"},
    {"name": "平均红细胞血红蛋白浓度", "aliases": ["平均红细胞血红蛋白浓度", "MCHC"], "unit": "g/L", "specimen": "全血"},
    # Liver / muscle / cardiac.
    {"name": "谷氨酰转肽酶", "aliases": ["谷氨酰转肽酶", "γ-谷氨酰转肽酶", "y-谷氨酰转肽酶", "r-谷氨酰转肽酶", "GGT"], "unit": "U/L", "specimen": "血清"},
    {"name": "碱性磷酸酶", "aliases": ["碱性磷酸酶", "ALP"], "unit": "U/L", "specimen": "血清"},
    {"name": "直接胆红素", "aliases": ["直接胆红素", "DBIL"], "unit": "μmol/L", "specimen": "血清"},
    {"name": "肌酸激酶", "aliases": ["肌酸激酶", "CK"], "unit": "U/L", "specimen": "血清"},
    {"name": "B型钠尿肽", "aliases": ["B型钠尿肽", "B 型钠尿肽", "B型钠尿肽定量测定", "脑钠肽", "脑钠肽定量测定", "BNP", "NT-proBNP"], "unit": "pg/mL", "specimen": "血清"},
    {"name": "肌红蛋白", "aliases": ["肌红蛋白"], "unit": "ng/mL", "specimen": "血清"},
    # Thyroid.
    {"name": "促甲状腺激素", "aliases": ["促甲状腺激素", "促甲状腺素", "TSH"], "unit": "μIU/mL", "specimen": "血清"},
    {"name": "游离三碘甲状原氨酸", "aliases": ["游离三碘甲状原氨酸", "游离T3", "FT3"], "unit": "pg/mL", "specimen": "血清"},
    {"name": "游离甲状腺素", "aliases": ["游离甲状腺素", "游离T4", "FT4"], "unit": "pg/dL", "specimen": "血清"},
    {"name": "三碘甲状原氨酸", "aliases": ["三碘甲状原氨酸", "总T3", "TT3"], "unit": "ng/mL", "specimen": "血清"},
    {"name": "甲状腺素", "aliases": ["甲状腺素", "总T4", "TT4"], "unit": "μg/dL", "specimen": "血清"},
    # Adrenal / renin-angiotensin.
    {"name": "促肾上腺皮质激素", "aliases": ["促肾上腺皮质激素", "促肾上腺皮质激素测定", "ACTH"], "unit": "pg/mL", "specimen": "血浆"},
    {"name": "皮质醇", "aliases": ["皮质醇", "皮质醇测定"], "unit": "ng/dL", "specimen": "血清"},
    {"name": "醛固酮", "aliases": ["醛固酮", "醛固酮测定"], "unit": "ng/dL", "specimen": "血清"},
    {"name": "肾素", "aliases": ["肾素", "肾素活性"], "unit": "μIU/mL", "specimen": "血浆"},
    {"name": "血管紧张素II", "aliases": ["血管紧张素II", "血管紧张素 II", "AngII"], "unit": "pg/dL", "specimen": "血浆"},
    # Diabetes / insulin resistance.
    {"name": "胰岛素", "aliases": ["胰岛素", "空腹胰岛素"], "unit": "μU/mL", "specimen": "血清"},
    {"name": "C肽", "aliases": ["C肽", "C 肽", "C-肽"], "unit": "ng/mL", "specimen": "血清"},
    # Inflammation / iron / lipids / complement / coagulation.
    {"name": "血沉", "aliases": ["血沉", "红细胞沉降率", "ESR"], "unit": "mm/h", "specimen": "全血"},
    {"name": "同型半胱氨酸", "aliases": ["同型半胱氨酸", "血同型半胱氨酸", "同型半胱氨酸测定", "HCY"], "unit": "μmol/L", "specimen": "血清"},
    {"name": "总铁结合力", "aliases": ["总铁结合力", "TIBC"], "unit": "μmol/L", "specimen": "血清"},
    {"name": "载脂蛋白A1", "aliases": ["载脂蛋白A1", "载脂蛋白AI", "载脂蛋白 A1", "载脂蛋白 Al", "ApoA1", "ApoAI"], "unit": "g/L", "specimen": "血清"},
    {"name": "载脂蛋白B", "aliases": ["载脂蛋白B", "载脂蛋白 B", "ApoB"], "unit": "g/L", "specimen": "血清"},
    {"name": "补体C3", "aliases": ["补体C3", "补体 C3"], "unit": "g/L", "specimen": "血清"},
    {"name": "补体C4", "aliases": ["补体C4", "补体 C4"], "unit": "g/L", "specimen": "血清"},
    {"name": "纤维蛋白原", "aliases": ["纤维蛋白原", "FIB"], "unit": "g/L", "specimen": "血浆"},
    {"name": "25-羟基维生素D", "aliases": ["25-羟基维生素D", "25-羟维生素D", "25-0H维生素D", "25-OH维生素D", "维生素 D"], "unit": "ng/mL", "specimen": "血清"},
    {"name": "甲状旁腺激素", "aliases": ["甲状旁腺激素", "甲状旁腺激素测定", "PTH"], "unit": "pg/mL", "specimen": "血清"},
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
    "淋巴细胞百分数": (0, 100),
    "中性粒细胞绝对值": (0, 200),
    "淋巴细胞绝对值": (0, 200),
    "红细胞压积": (0, 100),
    "平均红细胞体积": (0, 300),
    "平均红细胞血红蛋白量": (0, 100),
    "平均红细胞血红蛋白浓度": (0, 1000),
    "谷氨酰转肽酶": (0, 20000),
    "碱性磷酸酶": (0, 20000),
    "直接胆红素": (0, 1000),
    "肌酸激酶": (0, 100000),
    "B型钠尿肽": (0, 100000),
    "肌红蛋白": (0, 100000),
    "促甲状腺激素": (0, 1000),
    "游离三碘甲状原氨酸": (0, 100),
    "游离甲状腺素": (0, 100),
    "三碘甲状原氨酸": (0, 1000),
    "甲状腺素": (0, 1000),
    "促肾上腺皮质激素": (0, 10000),
    "皮质醇": (0, 10000),
    "醛固酮": (0, 100000),
    "肾素": (0, 100000),
    "血管紧张素II": (0, 100000),
    "胰岛素": (0, 100000),
    "C肽": (0, 10000),
    "血沉": (0, 300),
    "同型半胱氨酸": (0, 1000),
    "总铁结合力": (0, 500),
    "载脂蛋白A1": (0, 20),
    "载脂蛋白B": (0, 20),
    "补体C3": (0, 20),
    "补体C4": (0, 20),
    "纤维蛋白原": (0, 20),
    "25-羟基维生素D": (0, 1000),
    "甲状旁腺激素": (0, 10000),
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
# Only skip words that can label a sampling time/position. Do not skip an
# arbitrary parenthetical: OCR often leaves broken brackets around a time range
# such as "(08:00-16:00-00:00》", and swallowing part of it would parse a bogus
# value ("00") as the lab result.
_QUALIFIER = r"(?:空腹|餐后|随机|立位|卧位|坐位|晨|夜间|睡前|半\s*小\s*时|(?:0?\.5|\d)\s*小\s*时|[A-Za-z]{1,6})"
_VALUE_GAP_RE = re.compile(
    r"\s*(?:(?:最低|最高|为|约|值|结果)\s*)*"
    r"(?:[\(（]\s*" + _QUALIFIER + r"\s*[\)）》]?\s*)?"
    r"(?:(?:最低|最高|为|约|值|结果)\s*)*"
)
_UNIT_RE = re.compile(
    r"^\s*[.,;:]*\s*(#?\s*[lI|]?\s*[xX*×]?\s*10\s*[\^]?\s*[\"“”「”]?\s*(?:9|12)\s*/\s*L"
    r"|[li]?\s*pg\s*/\s*mL"
    r"|p[ge]\s*/\s*d[1lLq]l?"
    r"|[li]?ng\s*/\s*d[1lLq]l?"
    r"|[uμh]\s*IU\s*/\s*mL"
    r"|[Il]?\s*mIU\s*/\s*L"
    r"|[uμh4n]\s*U\s*/\s*mL"
    r"|[li]?\s*pmol\s*/\s*L"
    r"|nm[o0][1lL]*\s*/\s*L"
    r"|g\s*/\s*L"
    r"|g\s*/\s*dL"
    r"|mg\s*/\s*[dD][lL]"
    r"|mg\s*/\s*L"
    r"|ng\s*/\s*mL"
    r"|mmol\s*/\s*L"
    r"|mmo[1lI]\s*/\s*L"
    r"|[uμh4]\s*mol\s*/\s*L"
    r"|U\s*/\s*L"
    r"|IU\s*/\s*L"
    r"|mm\s*/\s*h"
    r"|L\s*/\s*L"
    r"|f[lL]\b"
    r"|pg\b"
    r"|[Ww]?%"
    r"|\$"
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


_LABELED_DATE_RE = re.compile(
    r"(入院时间|入院日期|出院时间|出院日期|申请时间|完成时间|应诊时间|会诊时间)"
    r"\s*[:：]?\s*(" + _DATE_TOKEN_RE.pattern + r")"
)
_EVENT_DATE_LABELS = {
    "admission_record": ("入院时间", "入院日期"),
    "discharge_record": ("出院时间", "出院日期"),
    "consultation_request": ("申请时间",),
    "consultation_completion": ("完成时间", "应诊时间", "会诊时间"),
}


def labeled_event_date(text, position, event_type, max_back=3000, max_forward=800):
    """Find a labeled header date near an event when event_start_time is empty.

    The label depends on the event type: admission uses 入院时间, discharge uses
    出院时间, consultation uses 申请时间 / 完成时间. Backward labels win over
    forward ones; the nearest backward match is used.
    """
    labels = _EVENT_DATE_LABELS.get(event_type)
    if not labels or position is None:
        return ""
    window_start = max(0, position - max_back)
    window = text[window_start:position]
    matches = [
        match for match in _LABELED_DATE_RE.finditer(window)
        if match.group(1) in labels
    ]
    if matches:
        parsed = extract_datetime(matches[-1].group(2))
        if parsed:
            return parsed
    forward = text[position:position + max_forward]
    for match in _LABELED_DATE_RE.finditer(forward):
        if match.group(1) in labels:
            parsed = extract_datetime(match.group(2))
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
    if re.search(r"[li]?pg/ml", compact, re.IGNORECASE):
        return "pg/mL"
    if re.search(r"p[ge]/d[1lLq]l?", compact, re.IGNORECASE):
        return "pg/dL"
    if re.search(r"[li]?ng/d[1lLq]l?", compact, re.IGNORECASE):
        return "ng/dL"
    if re.search(r"[uμh]iu/ml", compact, re.IGNORECASE):
        return "μIU/mL"
    if re.search(r"[il]?miu/l", compact, re.IGNORECASE):
        return "mIU/L"
    if re.search(r"[uμh4n]u/ml", compact, re.IGNORECASE):
        return "μU/mL"
    if re.search(r"[li]?pmol/l", compact, re.IGNORECASE):
        return "pmol/L"
    if re.search(r"nm[o0][1lL]*/l", compact, re.IGNORECASE):
        return "nmol/L"
    if re.search(r"[uμh4]mol/L", compact, re.IGNORECASE):
        return "μmol/L"
    if re.search(r"mmo[1lI]/L", compact):
        return "mmol/L"
    if re.search(r"[uμ]g/dl", compact, re.IGNORECASE):
        return "μg/dL"
    if re.search(r"mg/dl", compact, re.IGNORECASE):
        return "mg/dL"
    if re.search(r"ng/ml", compact, re.IGNORECASE):
        return "ng/mL"
    if re.search(r"mg/l", compact, re.IGNORECASE):
        return "mg/L"
    if re.search(r"g/dl", compact, re.IGNORECASE):
        return "g/dL"
    if re.search(r"g/l", compact, re.IGNORECASE):
        return "g/L"
    if re.search(r"iu/l", compact, re.IGNORECASE):
        return "IU/L"
    if re.search(r"u/l", compact, re.IGNORECASE):
        return "U/L"
    if re.search(r"mm/h", compact, re.IGNORECASE):
        return "mm/h"
    if compact.lower() == "fl":
        return "fL"
    if compact.lower() == "pg":
        return "pg"
    if compact.lower() == "l/l":
        return "L/L"
    if compact == "$" or re.fullmatch(r"[Ww]?%", compact):
        return "%"
    if compact in {"/HP", "/HPF", "s", "次/分"}:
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


def _page_spans(pages):
    """Return (start, end, page_number, page_text) for a newline-joined page list."""
    spans = []
    offset = 0
    for page in pages or []:
        page_text = page.get("text", "")
        spans.append((offset, offset + len(page_text), page.get("page"), page_text))
        offset += len(page_text) + 1
    return spans


def _locate_page(spans, position):
    for start, end, page_number, page_text in spans:
        if start <= position <= end:
            return start, page_number, page_text
    return None


def extract_lab_results(text, pages=None):
    """Extract known laboratory items from normalized medical text."""
    text = normalize_medical_text(text or "")
    spans = _page_spans(pages)
    results = []
    seen = set()
    for match in _ALIAS_PATTERN.finditer(text):
        alias = match.group(1)
        item = _ALIAS_LOOKUP.get(alias.lower())
        if not item:
            continue
        start = match.start()
        end = match.end()
        # "蛋白" is a generic urine alias; it must not match the tail of a
        # different analyte such as "尿 a1 微球蛋白" (which has its own unit).
        if alias == "蛋白" and text[max(0, start - 2):start] in {"微球", "球"}:
            continue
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
        # "醛固酮 / 肾素 ( 立位 ) 0.11" is the ARR ratio, not a renin result.
        if name == "肾素" and text[max(0, start - 8):start].replace(" ", "").endswith("/"):
            continue
        # OCR sometimes splits "游离甲状腺素" into "HS\n甲状腺素"; the bare
        # alias must not become a second total-T4 result.
        if name in {"甲状腺素", "三碘甲状原氨酸"}:
            prefix = text[max(0, start - 4):start]
            if "游离" in prefix or prefix.strip().endswith(("HS", "hs")):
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
        # Bare pg/fL only belong to red-cell indices. Anywhere else they are
        # usually a truncated pg/mL / fL unit from OCR, not a real unit.
        if unit in {"pg", "fL"} and name not in {"平均红细胞血红蛋白量", "平均红细胞体积"}:
            continue
        unit_source = "原文" if unit else ""
        if not unit and qualitative:
            # "+-"/"3+" results have no unit by design. Label the value type so
            # the review queue does not ask a human to supply a non-existent
            # unit for urine protein, leukocyte esterase, etc.
            unit = "定性"
            unit_source = "定性值"
        if not unit and item.get("unit"):
            # The item dictionary carries the unit used by the source hospital.
            # Keep the provenance explicit and lower confidence so an inferred
            # unit never looks like text that was actually read from the PDF.
            unit = item["unit"]
            unit_source = "默认词表"
            confidence = min(confidence, 0.75)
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
        page_number = None
        if spans:
            located = _locate_page(spans, start)
            if located:
                page_start, page_number, page_text = located
                page_date = _nearest_date(
                    page_text, max(0, start - page_start), max_back=len(page_text)
                )
                if page_date:
                    date_time = page_date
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
            "unit_source": unit_source,
            "specimen": specimen,
            "date_time": date_time,
            "page_number": page_number,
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
