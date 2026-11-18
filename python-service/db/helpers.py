import re
from datetime import datetime

from core.knowledge.terminology import TerminologyService


def normalize_mysql_datetime(value):
    """Return a MySQL-safe datetime string or None; never return an empty string."""
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d %H:%M:%S")
    text = str(value).strip()
    if not text:
        return None
    for date_format in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            parsed = datetime.strptime(text, date_format)
            return parsed.strftime("%Y-%m-%d %H:%M:%S")
        except ValueError:
            continue
    return None

def normalize_decimal(value):
    if value in (None, ""):
        return None
    try:
        return round(float(value), 3)
    except (TypeError, ValueError):
        return None

def ensure_icd11_normalized_terms(raw):
    mappings = raw.get("normalized_terms", []) or []
    disease_mappings = [
        mapping for mapping in mappings
        if isinstance(mapping, dict) and mapping.get("term_type") == "disease"
    ]
    if disease_mappings and all("icd11_selected" in mapping for mapping in disease_mappings):
        return mappings
    if not raw.get("diagnoses") and not raw.get("diagnosis"):
        return mappings
    refreshed = TerminologyService().normalize_extraction(raw)
    raw["normalized_terms"] = refreshed
    return refreshed

def extract_first_datetime(text):
    if not text:
        return None

    patterns = [
        r"(\d{4})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*日(?:\s*(\d{1,2})\s*时\s*(\d{1,2})\s*分?)?",
        r"(\d{4})[-/](\d{1,2})[-/](\d{1,2})(?:\s+(\d{1,2}):(\d{1,2})(?::\d{1,2})?)?"
    ]

    for pattern in patterns:
        match = re.search(pattern, text)
        if not match:
            continue

        year, month, day = [int(match.group(i)) for i in range(1, 4)]
        hour = int(match.group(4) or 0)
        minute = int(match.group(5) or 0)
        try:
            return datetime(year, month, day, hour, minute).strftime("%Y-%m-%d %H:%M:%S")
        except ValueError:
            return None

    return None

def pick_related_diagnosis(diagnoses):
    if not diagnoses:
        return ""

    for diagnosis in diagnoses:
        name = diagnosis.get("disease_name", "")
        if "高血压" in name:
            return name

    # Do not attach a blood-pressure reading to an unrelated first diagnosis.
    # Only an explicit hypertension diagnosis is meaningful here.
    return ""

def format_bp_value(bp):
    if not isinstance(bp, dict):
        return ""
    systolic = bp.get("systolic", "")
    diastolic = bp.get("diastolic", "")
    if not systolic or not diastolic:
        return ""
    return f"{systolic}/{diastolic}mmHg"

def max_number(value):
    nums = [int(x) for x in re.findall(r"\d{2,3}", str(value))]
    return max(nums) if nums else 0

def bp_abnormal_level(bp):
    systolic = max_number(bp.get("systolic", ""))
    diastolic = max_number(bp.get("diastolic", ""))

    if systolic >= 180 or diastolic >= 120:
        return "危急"
    if systolic >= 140 or diastolic >= 90:
        return "高"
    if systolic >= 130 or diastolic >= 80:
        return "偏高"
    if systolic < 90 or diastolic < 60:
        return "偏低"
    return "正常"
