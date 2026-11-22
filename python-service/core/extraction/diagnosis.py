"""Diagnosis and admission-condition extraction, including consultations."""

import re

from core.extraction.blood_pressure import parse_bp, valid_bp
from core.extraction.sections import extract_department, nearest_department, section_text
from core.extraction.text import clean_value
from core.extraction.time_binding import extract_date, extract_datetime
from core.domain_rules import DIAGNOSIS_OCR_CORRECTIONS, DIAGNOSIS_TERMS


def apply_ocr_corrections(text):
    """Rewrite OCR-mangled wording into the spelling the vocabulary knows.

    Deliberately runs *before* diagnosis matching. A name that differs from its
    dictionary form by one garbled character ("低钙血疳" vs "低钙血症") fails the
    substring lookup, so without this step it either falls through to the loose
    fallback or is lost. Rules are order-sensitive; see domain_rules.json.
    """
    text = str(text or "")
    for pattern, replacement in DIAGNOSIS_OCR_CORRECTIONS:
        text = re.sub(pattern, replacement, text)
    return text


def clean_disease_name(name):
    """Reduce a diagnosis fragment to its bare name."""
    name = re.sub(r"\s+", "", str(name))
    name = re.sub(r"^[\d\.、:：]+", "", name)
    name = re.sub(r"^为\d*[,，]?", "", name)
    name = re.split(r"[:：]", name)[0]
    name = re.split(r"[;；。]", name)[0]
    name = re.split(r"治疗经过|诊疗经过|目前情况|转科|出院|建议|根据|考虑|提示", name)[0]
    name = re.sub(r"(上级|主治|给予|处理)$", "", name)
    return name.strip(" ：:，,;；。")


# A diagnosis starts with a noun; a plan starts with what to do next.
_ACTION_PREFIX = re.compile(r"^(?:进一步|完善|建议|必要时|择期|继续|监测|随访|复查|定期)")

# Words that mark surrounding prose rather than a disease name.
_NOISE_WORDS = (
    "患者", "检查", "复查", "血压", "治疗", "诊疗", "情况", "计划",
    "医师", "签名", "建议", "注意", "记录", "病史", "查体", "用药",
    "禁食", "腹软", "心率", "依据", "给予", "处理", "患儿", "体重",
    "BMI", "身长", "正常", "未闻及", "压痛",
)

# Morphemes shared by disease names. Used as the positive requirement below.
_DISEASE_MORPHEMES = (
    "高血压", "异常", "脂肪肝", "血症", "缺乏", "肥胖", "黑棘皮",
    "炎", "病", "症", "综合征", "肥厚",
)


def is_valid_disease_name(name):
    """Tell a disease name apart from leftover prose.

    Used as the *positive* requirement of the diagnosis fallback path, which
    otherwise keeps whatever text happened to survive the section split -- that
    is how "鉴别" and "标准,可" reached the diagnosis table.
    """
    if not name or len(name) > 40:
        return False
    if not re.search(r"[一-鿿]", name):
        return False
    if _ACTION_PREFIX.match(name):
        return False
    if any(word in name for word in _NOISE_WORDS):
        return False
    return any(word in name for word in _DISEASE_MORPHEMES)


def looks_like_noise_fragment(name):
    """Decide whether a stored diagnosis carries no disease signal at all.

    The fact layer keeps every extracted row so the original record stays
    traceable, and marks the ones that are plainly not disease names -- that is
    how "鉴别" and "标准,可" can be excluded by a query instead of being lost.

    Deliberately weaker than is_valid_disease_name(): a fact row usually keeps
    its surrounding clinical prose ("...患儿为16岁男童,以血压升高为主要表现"),
    which the stricter check would reject as noise.
    """
    text = apply_ocr_corrections(name)
    if any(term in text for term in DIAGNOSIS_TERMS):
        return False
    return not any(morpheme in text for morpheme in _DISEASE_MORPHEMES)


def _datetime_after_label(text, label):
    pattern = rf"{label}\s*[:：]?\s*(.{{0,80}})"
    match = re.search(pattern, text, re.S)
    if not match:
        return ""
    return extract_datetime(match.group(1))


def _consultation_time_anchors(text):
    return {
        "request_time": _datetime_after_label(text, "申请时间"),
        "consultation_time": _datetime_after_label(text, "应诊时间"),
        "completion_time": _datetime_after_label(text, "完成时间"),
    }


def _extract_consultation_section(body, headings, stop_headings):
    return section_text(body, headings, stop_headings, max_len=900)


def _extract_suspected_diagnoses(text):
    found = []
    disease_pattern = r"[\u4e00-\u9fff]{0,20}?(?:高血压|肺炎|感染|糖尿病|心肌损害|心力衰竭|屈光不正)"
    for match in re.finditer(r"(考虑|疑似|可能为?|不除外|目前考虑)\s*(" + disease_pattern + r")", text):
        trigger = match.group(1)
        name = clean_value(match.group(2))
        name = re.sub(r"^(?:为|诊断为)", "", name).strip(" ：:；;，,。")
        if name and name not in found:
            found.append((name, trigger, clean_value(match.group(0))))
    return found


def _extract_impression_diagnoses(text):
    impressions = []
    for match in re.finditer(r"(?:印象|诊断|会诊诊断)\s*[:：]\s*([^。；;\n\r]{2,120})", text):
        content = clean_value(match.group(1))
        content = re.split(r"建议|处理|检查|眼压|视力|眼底|会诊医师|完成时间", content, maxsplit=1)[0]
        parts = [clean_value(part) for part in re.split(r"[、,，；;]", content) if clean_value(part)]
        for part in parts:
            if re.search(r"视力|眼压|视盘|边界|出血|渗出|筛查|检查|未见异常", part):
                continue
            if part not in impressions:
                impressions.append((part, clean_value(match.group(0))))
    return impressions


def extract_diagnoses_by_rules(text):
    diagnoses = []
    headings = ["入院诊断", "出院诊断", "初步诊断", "修正诊断", "诊断"]
    stop_headings = [
        "主诉", "现病史", "既往史", "入院情况", "治疗经过", "出院情况",
        "医师签名", "医生签名", "辅助检查", "体格检查", "病程记录",
        "入院诊断", "出院诊断", "初步诊断", "修正诊断", "诊断"
    ]
    numbered_prefix = r"(?:第?\s*[一二三四五六七八九十\d]+\s*次)?\s*"
    heading_pattern = rf"[\[【]?({'|'.join(headings)})[\]】]?"
    stop_pattern = rf"[\[【]?(?:{'|'.join(stop_headings)})[\]】]?"
    pattern = rf"{heading_pattern}\s*[:：]?\s*(.*?)(?=\n?\s*{numbered_prefix}{stop_pattern}\s*[:：]?|$)"

    for match in re.finditer(pattern, text, re.S):
        diagnosis_type = clean_value(match.group(1))
        content = clean_value(match.group(2))
        if content:
            nearby = text[max(0, match.start() - 500):match.end() + 500]
            diagnoses.append({
                "type": diagnosis_type,
                "content": content[:500],
                "department": nearest_department(text, match.start()) or extract_department(nearby),
                "date": extract_date(nearby),
                "date_time": extract_datetime(nearby)
            })

    # Consultation notes are diagnoses too. The invited department is the
    # specialist department responsible for the opinion, so use it instead
    # of the department of the requesting doctor.
    consult_pattern = (
        r"邀请会诊科别\s*[:：]?\s*(?P<department>[\u4e00-鿿]{1,16}科)"
        r"(?P<body>.*?)(?=邀请会诊科别\s*[:：]?|$)"
    )
    opinion_pattern = (
        r"会诊意见\s*[:：]?\s*(?P<content>.*?)(?="
        r"会诊医生所在科别|应诊时间|完成时间|会诊医师|邀请会诊科别|$)"
    )
    for consult in re.finditer(consult_pattern, text, re.S):
        body = consult.group("body")
        nearby = text[max(0, consult.start() - 300):consult.end() + 1200]
        anchors = _consultation_time_anchors(nearby)
        invited_department = clean_value(consult.group("department"))
        request_department = extract_department(nearby) or nearest_department(text, consult.start())
        stop_sections = ["申请会诊的理由和目的", "会诊意见", "会诊医生所在科别", "应诊时间", "完成时间", "邀请会诊科别"]
        illness_text = _extract_consultation_section(body, ["病情及诊疗情况"], stop_sections)
        reason_text = _extract_consultation_section(body, ["申请会诊的理由和目的", "会诊目的"], ["会诊意见", "会诊医生所在科别", "应诊时间", "完成时间", "邀请会诊科别"])
        for name, trigger, evidence in _extract_suspected_diagnoses(illness_text):
            diagnoses.append({
                "type": "疑似诊断",
                "diagnosis_role": "suspected",
                "certainty": "suspected",
                "certainty_text": trigger,
                "source_section": "病情及诊疗情况",
                "time_source": "申请时间",
                "event_type": "consultation_request",
                "content": name[:200],
                "evidence": evidence or illness_text[:300],
                "consultation_reason": reason_text,
                "department": request_department or "未识别",
                "date": anchors["request_time"][:10] if anchors["request_time"] else extract_date(nearby),
                "date_time": anchors["request_time"] or extract_datetime(nearby),
            })

        opinion = re.search(opinion_pattern, body, re.S)
        if not opinion:
            continue
        content = clean_value(opinion.group("content"))
        for name, evidence in _extract_impression_diagnoses(content):
            diagnoses.append({
                "type": "会诊诊断",
                "diagnosis_role": "consultation_diagnosis",
                "certainty": "confirmed",
                "certainty_text": "明确",
                "source_section": "会诊意见",
                "time_source": "完成时间" if anchors["completion_time"] else "应诊时间",
                "event_type": "consultation_completion",
                "content": name[:200],
                "evidence": evidence,
                "department": invited_department,
                "date": (anchors["completion_time"] or anchors["consultation_time"])[:10],
                "date_time": anchors["completion_time"] or anchors["consultation_time"],
            })

    return diagnoses


def extract_admission_conditions_by_rules(text):
    admissions = []
    header_pattern = r"(?:第?\s*[一二三四五六七八九十\d]+\s*次)?\s*入院(?:时)?情况"
    stop_pattern = (
        r"主诉|现病史|既往史|体格检查|辅助检查|诊断|入院诊断|出院诊断|"
        r"治疗经过|出院情况|病程记录|医师签名|医生签名"
    )

    matches = list(re.finditer(header_pattern, text))
    for index, match in enumerate(matches, start=1):
        next_start = matches[index].start() if index < len(matches) else len(text)
        section = text[match.end():next_start]
        stop = re.search(rf"\n?\s*(?:{stop_pattern})\s*[:：]?", section)
        if stop:
            section = section[:stop.start()]

        admissions.append({
            "index": index,
            "title": clean_value(match.group(0)),
            "blood_pressure": parse_bp(section),
            "text": clean_value(section)[:500]
        })

    if not admissions:
        for index, match in enumerate(re.finditer(r".{0,60}(?:血\s*压|BP).{0,60}", text, re.S), start=1):
            segment = clean_value(match.group(0))
            bp = parse_bp(segment)
            if valid_bp(bp):
                admissions.append({
                    "index": index,
                    "title": "血压记录",
                    "blood_pressure": bp,
                    "text": segment
                })

    return admissions
