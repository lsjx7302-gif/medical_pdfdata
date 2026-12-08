"""Patient identity extraction and de-identification."""

import hashlib
import re

from core.extraction.text import clean_name, clean_value, first_match, normalize_medical_text


def mask_patient_name(value):
    """Mask a patient name for display.

    Source PDFs are often already de-identified as ``\u59d3#\u540d`` (for example
    ``\u5c1a#\u5e06``).  Preserve that visible pattern instead of collapsing it to the
    first character, otherwise the display no longer matches the source PDF.
    Unmasked full names still keep only the first character.
    """
    value = clean_name(value)
    value = value.replace("\uff03", "*").replace("\u00d7", "*").replace("\u2715", "*")
    if not value:
        return ""

    visible = r"[\u4e00-\u9fffA-Za-z]"
    # ``clean_name`` already turns ``#`` into ``*``; OCR sometimes reads the
    # mask as ``4`` (``\u5c1a4\u5e06``), so treat a middle ``4`` as a mask too.
    if re.search(f"{visible}[*4]{visible}", value):
        return re.sub(
            f"(?<={visible})[*4](?={visible})",
            "*",
            value,
        )

    first = re.search(visible, value)
    return f"{first.group(0)}*" if first else ""


def mask_hospital_number(value):
    """Normalize full or already-masked hospital numbers for safe display."""
    value = clean_value(value)
    # Hospital exports may already contain one or two visible digits at each
    # end (8****6 or 12****78). OCR often reads the stars as #/letters.
    already_masked = re.fullmatch(r"(\d{1,2})[^0-9]{2,20}(\d{1,2})", value)
    if already_masked:
        return f"{already_masked.group(1)}****{already_masked.group(2)}"
    digits = re.sub(r"\D", "", value)
    if len(digits) >= 4:
        return f"{digits[:2]}****{digits[-2:]}"
    return ""


def make_patient_internal_id(identity_source):
    """Build a stable opaque patient key without exposing the source value."""
    source = re.sub(r"\s+", "", str(identity_source or "")).upper()
    if not source:
        return ""
    digest = hashlib.sha256(("medical-patient-v1|" + source).encode("utf-8")).hexdigest()
    return f"P-{digest[:10].upper()}"


def make_visit_internal_id(patient_internal_id, visit_source):
    source = f"{patient_internal_id}|{visit_source}"
    digest = hashlib.sha256(("medical-visit-v1|" + source).encode("utf-8")).hexdigest()
    return f"V-{digest[:10].upper()}"


def extract_hospital_number(text):
    if not text:
        return ""
    pattern = re.compile(
        r"(?:住院号|住院号码|病案号|住院编号|病历号|住院证号|住院流水号)"
        r"\s*[:：]?\s*([0-9A-Za-z*#+:：-]{2,32})"
    )
    candidates = []
    for match in pattern.finditer(text):
        value = clean_value(match.group(1))
        value = re.split(r"[\s，,。；;\[\]【】（）()]", value, maxsplit=1)[0]
        masked = mask_hospital_number(value)
        if masked:
            candidates.append((masked, value))
    if not candidates:
        return ""

    counts = {}
    for masked, value in candidates:
        counts[masked] = counts.get(masked, 0) + 1
    best_masked, best_value = max(
        candidates,
        key=lambda item: (
            counts[item[0]],
            bool(re.fullmatch(r"\d{1,2}[^0-9]{2,20}\d{1,2}", item[1])),
            len(re.sub(r"\D", "", item[1])),
        ),
    )
    return best_masked


def extract_patient_name(text):
    return first_match(text, [
        r"(?:患者姓名|姓名)\s*[:：]?\s*(.{1,24}?)(?=性别|出生地|年龄|科室|床号|住院号|\n)",
        r"患者\s*([^\s，,。；;：:\n]{2,8})\s*(?:，|,|\s)+(?:男|女)",
    ])


def deidentify_medical_text(text):
    """Remove direct identity data before any text is sent to the local LLM."""
    text = normalize_medical_text(text)
    hospital_number = extract_hospital_number(text)
    masked_identifier = mask_hospital_number(hospital_number)
    patient_name = clean_name(extract_patient_name(text))
    masked_name = mask_patient_name(patient_name) or "患者*"

    if patient_name:
        text = text.replace(patient_name, masked_name)

    # Hospital/record identifiers use the same stable pseudonym everywhere.
    text = re.sub(
        r"((?:住院号|住院号码|病案号|住院编号|病历号|住院证号|住院流水号)\s*[:：]?\s*)[0-9A-Za-z*#+-]{2,24}",
        lambda m: m.group(1) + (masked_identifier or "[已脱敏]"),
        text,
    )
    text = re.sub(r"(?<!\d)\d{17}[\dXx](?!\d)", "[身份证号已脱敏]", text)
    text = re.sub(r"(?<!\d)1\d{10}(?!\d)", "[手机号已脱敏]", text)
    text = re.sub(
        r"((?:家庭住址|现住址|户籍地址|联系地址|地址)\s*[:：]\s*)[^\n]{2,80}",
        r"\1[地址已脱敏]",
        text,
    )
    return text, masked_identifier or masked_name
