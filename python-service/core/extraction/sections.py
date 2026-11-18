"""Locating the chapter, department and admission a measurement belongs to."""

import re

from core.extraction.text import clean_value


def extract_department(text):
    if not text:
        return ""
    patterns = [
        r"(?:科室|住院科别|入科|转入|转出|会诊科室|邀请会诊科别|诊疗科室)\s*[:：]?\s*([\u4e00-\u9fff]{2,16}科)"
    ]
    for pattern in patterns:
        match = re.search(pattern, text)
        if match:
            return clean_value(match.group(1))
    return ""


def nearest_department(text, position):
    """Find the latest department heading before a measurement."""
    before = text[:position]
    patterns = [
        r"(?:科室|住院科别|入科|转入|转出|会诊科室|邀请会诊科别|诊疗科室)\s*[:：]?\s*([\u4e00-鿿]{2,16}科)"
    ]
    matches = []
    for pattern in patterns:
        matches.extend(re.finditer(pattern, before))
    if not matches:
        return ""
    matches.sort(key=lambda item: item.start())
    return clean_value(matches[-1].group(1))


def locate_bp_section(text, position):
    before = text[:position]
    headings = [
        "入院情况", "入院查体", "病程记录", "首次病程记录",
        "主治医师查房记录", "主任医师查房记录", "查房记录",
        "现病史", "诊疗经过", "目前情况",
        "出院情况", "出院查体", "转科记录", "辅助检查"
    ]
    found = [(before.rfind(heading), heading) for heading in headings]
    found = [(index, heading) for index, heading in found if index >= 0]
    # Nested headings such as "主治医师查房记录" also match "查房记录".
    # Prefer the complete heading when their ending position is identical.
    return max(found, key=lambda item: (item[0] + len(item[1]), len(item[1])))[1] if found else ""


def classify_bp_stage(context):
    rules = [
        ("动态血压", ["动态血压", "24小时动态血压", "24 小时动态血压"]),
        ("入院后", ["入院后", "入院血压"]),
        ("目前情况", ["目前情况", "目前", "目前血压", "当前血压"]),
        ("治疗后", ["治疗后", "经治疗", "治疗过程中", "用药后", "复查"]),
        ("出院时", ["出院时", "出院情况", "出院前", "出院血压"]),
        ("转科后", ["转科后", "转入后", "转出后", "转科记录"]),
        ("入院时", ["入院时", "入院情况", "入院查体"]),
        ("病程中", ["病程记录", "病程中"]),
    ]

    for stage, keywords in rules:
        if any(keyword in context for keyword in keywords):
            return stage

    return "来源待确认"


def bp_stage_context(text, position):
    before = text[:position]
    boundary = max(before.rfind(mark) for mark in ["。", "；", ";", "\n"])
    if boundary >= 0:
        return clean_value(text[boundary + 1:position])
    return clean_value(text[max(0, position - 80):position])


def nearest_admission_index(text, position):
    header_pattern = r"(?:第?\s*([一二三四五六七八九十\d]+)\s*次)?\s*入院(?:时)?情况"
    matches = list(re.finditer(header_pattern, text[:position]))
    if not matches:
        return None

    last = matches[-1]
    value = last.group(1)
    if not value:
        return len(matches)

    chinese_numbers = {
        "一": 1, "二": 2, "三": 3, "四": 4, "五": 5,
        "六": 6, "七": 7, "八": 8, "九": 9, "十": 10
    }
    if value.isdigit():
        return int(value)
    return chinese_numbers.get(value, len(matches))


def section_text(text, headings, stop_headings, max_len=600):
    heading_pattern = rf"[\[【]?(?:{'|'.join(headings)})[\]】]?"
    stop_pattern = rf"[\[【]?(?:{'|'.join(stop_headings)})[\]】]?"
    numbered_prefix = r"(?:第?\s*[一二三四五六七八九十\d]+\s*次)?\s*"
    pattern = rf"{heading_pattern}\s*[:：]?\s*(.*?)(?=\n?\s*{numbered_prefix}{stop_pattern}\s*[:：]?|$)"
    match = re.search(pattern, text, re.S)
    if not match:
        return ""
    return clean_value(match.group(1))[:max_len]
