"""Diagnosis and admission-condition extraction, including consultations."""

import re

from core.extraction.blood_pressure import parse_bp, valid_bp
from core.extraction.sections import extract_department, nearest_department, section_text
from core.extraction.text import clean_value
from core.extraction.time_binding import extract_date, extract_datetime
from core.domain_rules import (
    CLINICAL_FINDING_TERMS,
    DIAGNOSIS_OCR_CORRECTIONS,
    DIAGNOSIS_TERMS,
)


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
_ACTION_PREFIX = re.compile(
    r"^(?:进一步|完善|建议|必要时|择期|继续|监测|随访|复查|定期|"
    r"给予|转入|转科|申请|拟|待|观察|注意|警惕|行|查)"
)

# Words that mark surrounding prose rather than a disease name. "血压" is
# deliberately absent: it is a noise word inside prose ("血压升高原因") but also
# part of valid disease names ("高血压", "肾性高血压").
_NOISE_WORDS = (
    "患者", "检查", "复查", "治疗", "诊疗", "情况", "计划",
    "医师", "医生", "签名", "建议", "注意", "记录", "病史", "查体",
    "用药", "禁食", "腹软", "心率", "依据", "给予", "处理", "患儿",
    "体重", "BMI", "身长", "正常", "未闻及", "压痛", "待查", "未明确",
    "不明确", "原因", "协助", "协诊", "静点", "口服", "补充",
    "入院", "出院", "标准", "鉴别", "上级", "护理", "饮食", "病情",
    "症状", "体征", "病因", "病历", "病例", "病史", "过敏史",
    "家族史", "既往史", "个人史", "婚育史", "嘱", "动态观察", "抗感染",
)

# Morphemes shared by disease names. Used as the positive requirement below.
_DISEASE_MORPHEMES = (
    "高血压", "异常", "脂肪肝", "血症", "缺乏", "肥胖", "黑棘皮",
    "炎", "病", "症", "综合征", "肥厚",
    "感染", "贫血", "结石", "狭窄", "囊肿", "积液", "溃疡",
    "骨折", "畸形", "损伤", "出血", "梗死", "缺血", "功能不全",
    "减退", "增生", "结节", "息肉", "疝", "瘤", "癌", "中毒", "过敏",
    "紊乱", "失调",
)

# Prose fragments are usually distinguished by sentence punctuation or a
# leading action. Disease names may contain enumeration commas, but not these.
_SENTENCE_PUNCTUATION = re.compile(r"[，。；;：:！？!?.\n\r]")

# A diagnosis must end in a disease-like noun. This is the strongest guard
# against sentences that happen to contain a disease word ("...可导致颅内压
# 增高", "...等均可引起高血压").
_DISEASE_SUFFIX = re.compile(
    r"(?:病|症|炎|感染|贫血|结石|狭窄|肥厚|异常|缺乏|综合征|囊肿|积液|"
    r"溃疡|骨折|畸形|损伤|出血|梗死|缺血|功能不全|不全|减退|增生|结节|"
    r"息肉|疝|瘤|癌|中毒|过敏|紊乱|失调|血栓|栓塞|硬化|纤维化|坏死|"
    r"水肿|休克|衰竭|麻痹|痉挛|脱位|撕裂|破裂|穿孔|梗阻|阻塞|压迫|"
    r"发作|受损|肥胖|病变)$"
)

# Multi-character prose markers. Single characters such as 可/有/无/前/后
# occur inside valid disease names, so they are deliberately not listed.
_PROSE_MARKERS = (
    "导致", "引起", "可能", "未见", "提示", "符合", "明确", "需要",
    "应警惕", "请", "避免", "输注", "纠正", "合并", "以及", "均可",
    "等", "三项", "五项", "检查", "治疗", "给予", "完善",
    "超过", "体型", "体态", "可见", "未触及", "阳性", "不除外", "待排",
    "告知", "多次", "如无", "明显", "表现", "双下肢", "警惕", "患", "及",
    "无异常", "好转", "较前",
)
_TRAILING_PROSE = re.compile(r"(?:可|明确|可能|等|均)$")
_LEADING_JUNK = re.compile(r"^[^一-鿿]+")
_TRAILING_JUNK = re.compile(r"[^一-鿿)）\]】]+$")

# Split a diagnosis section into candidate names. Handles "1. xxx 2、yyy" and
# "甲、乙、丙". The action words cut the trailing treatment/exam prose before
# splitting; otherwise "高血压，给予..." would keep the whole sentence.
_DIAGNOSIS_SPLIT = re.compile(
    r"(?:\d{1,2}\s*[.、．)）]\s*|[、,，;；]\s*|\n+)|"
    r"(?:治疗经过|诊疗经过|目前情况|转科|出院|建议|根据|考虑|提示|"
    r"给予|完善|复查|监测|随访|转入|申请会诊|体格检查|查体|主治|"
    r"医师|医生|签名|动态观察|必要时)"
)


def is_valid_disease_name(name):
    """Tell a disease name apart from leftover prose.

    Used as the *positive* requirement of the diagnosis fallback path, which
    otherwise keeps whatever text happened to survive the section split -- that
    is how "鉴别" and "标准,可" reached the diagnosis table.
    """
    name = normalize_disease_name(name)
    if not name or len(name) > 30:
        return False
    if not re.search(r"[一-鿿]", name):
        return False
    if _ACTION_PREFIX.match(name):
        return False
    if _SENTENCE_PUNCTUATION.search(name):
        return False
    if any(word in name for word in _NOISE_WORDS):
        return False
    if any(marker in name for marker in _PROSE_MARKERS):
        return False

    # Parenthetical stage/position qualifiers are valid ("左心室肥厚(向心性)").
    base = re.sub(r"[\(（].*?[\)）]", "", name).strip()
    if len(base) < 2 or len(base) > 24:
        return False
    if base in DIAGNOSIS_TERMS:
        return True
    # A known term plus a short qualifier ("慢性心力衰竭急性发作", "高血压1级").
    for term in DIAGNOSIS_TERMS:
        if term in base and len(base) - len(term) <= 8:
            extra = base.replace(term, "", 1)
            if re.search(r"\d", extra) and not re.search(r"\d+\s*(?:级|期|度)", extra):
                continue
            return True
    # Unknown names must look like a noun ending in a disease suffix. Reject
    # bare numbers/stages here: they belong to the known-term branch above.
    if re.search(r"\d", base) and not re.search(r"\d+\s*(?:级|期|度)", base):
        return False
    return bool(_DISEASE_SUFFIX.search(base))


def normalize_disease_name(name):
    """Normalize OCR junk and trailing prose away from a candidate name."""
    name = clean_disease_name(name)
    name = _LEADING_JUNK.sub("", name)
    name = _TRAILING_JUNK.sub("", name)
    name = re.sub(r"^(?:符合|合并|伴有|伴|考虑为|考虑|诊断为|拟诊)", "", name)
    name = re.sub(r"(?:明确|可能|待查|待排|可)$", "", name)
    return re.sub(r"\s+", "", name)


def is_clinical_finding(name):
    """True for organ/function descriptions that are not independent diseases.

    These stay in the raw facts for traceability but must not become diagnosis
    report rows or ICD-11 coding tasks (肝功能异常, 心肌损害, 肠道菌群失调...).
    """
    text = normalize_disease_name(name)
    if not text:
        return False
    if text in CLINICAL_FINDING_TERMS:
        return True
    if re.fullmatch(r"(?:肝|肾|心|肺|脑|肠|胃|胰腺)功能(?:异常|损伤|损害)", text):
        return True
    if re.fullmatch(r"(?:心肌|肝脏|肾脏|脑|肺|肠|胃|胰腺)(?:损害|损伤)", text):
        return True
    if re.fullmatch(r"(?:肠道)?菌群失调", text):
        return True
    return False


def clean_diagnosis_content(content):
    """Keep only disease-like parts from a diagnosis section."""
    text = apply_ocr_corrections(clean_value(content))
    if not text:
        return ""
    parts = []
    for part in _DIAGNOSIS_SPLIT.split(text):
        part = normalize_disease_name(part)
        part = re.sub(r"^[?？\s]+|[?？\s]+$", "", part)
        if not part or not is_valid_disease_name(part):
            continue
        if part not in parts:
            parts.append(part)
    return "、".join(parts)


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
        name = clean_diagnosis_content(clean_value(match.group(2)))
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
            cleaned = clean_diagnosis_content(part)
            if cleaned and cleaned not in impressions:
                impressions.append((cleaned, clean_value(match.group(0))))
    return impressions


def extract_diagnoses_by_rules(text, page_number=None):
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
        raw_content = clean_value(match.group(2))
        content = clean_diagnosis_content(raw_content)
        if content:
            nearby = text[max(0, match.start() - 500):match.end() + 500]
            diagnosis = {
                "type": diagnosis_type,
                "content": content[:500],
                "department": nearest_department(text, match.start()) or extract_department(nearby),
                "date": extract_date(nearby),
                "date_time": extract_datetime(nearby),
                "page_number": page_number,
                "source_start": match.start(),
            }
            if raw_content and raw_content != content:
                diagnosis["raw_content"] = raw_content[:500]
            diagnoses.append(diagnosis)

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
                "page_number": page_number,
                "source_start": consult.start(),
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
                "page_number": page_number,
                "source_start": consult.start() + opinion.start(),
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
