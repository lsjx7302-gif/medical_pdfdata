"""Rule-based extraction entry points and LLM merge."""

import json
import re

from core.extraction.blood_pressure import extract_blood_pressure_records, parse_bp, valid_bp
from core.extraction.diagnosis import extract_admission_conditions_by_rules, extract_diagnoses_by_rules
from core.extraction.identity import deidentify_medical_text, extract_hospital_number, extract_patient_name, make_patient_internal_id, mask_hospital_number, mask_patient_name
from core.extraction.sections import nearest_department, section_text
from core.extraction.text import clean_json, clean_name, clean_value, first_match, normalize_medical_text
from core.extraction.time_binding import extract_datetime
from core.extraction.llm import ask_siliconflow, extract_llm_text


MISSING = "未提及"


def _dedupe_diagnoses(items):
    seen = set()
    unique = []
    for item in items:
        key = (
            item.get("content"),
            item.get("type"),
            item.get("department"),
            item.get("date_time"),
            item.get("diagnosis_role"),
        )
        if key in seen:
            continue
        seen.add(key)
        unique.append(item)
    return unique


def _extract_diagnoses(text, pages=None):
    """Extract diagnoses without letting a match cross a page boundary.

    The full text is a newline-joined page list. Diagnosis heading patterns use
    DOTALL, so a "诊断" heading near the bottom of one page used to swallow the
    next page's progress notes. Extracting per page keeps each match inside its
    own page; the page number is retained for evidence and review.
    """
    if not pages:
        return _dedupe_diagnoses(extract_diagnoses_by_rules(text))
    diagnoses = []
    offset = 0
    for page in pages:
        page_text = page.get("text", "")
        if not page_text.strip():
            offset += len(page_text) + 1
            continue
        for item in extract_diagnoses_by_rules(
                page_text, page_number=page.get("page")
        ):
            local_start = item.get("source_start")
            if isinstance(local_start, int):
                global_start = offset + local_start
                item["source_start"] = global_start
                # Page-local heading context may be missing on continuation
                # pages. Fall back to the full text's nearest department/date,
                # otherwise the report layer drops the row as "未识别".
                if not item.get("department"):
                    item["department"] = nearest_department(text, global_start) or ""
                if not item.get("date_time"):
                    nearby = text[max(0, global_start - 500):global_start + 500]
                    item["date_time"] = extract_datetime(nearby) or ""
                    if item["date_time"]:
                        item["date"] = item["date_time"][:10]
            diagnoses.append(item)
        offset += len(page_text) + 1
    return _dedupe_diagnoses(diagnoses)


def extract_by_rules(text, pages=None):
    name = extract_patient_name(text)
    masked_name = mask_patient_name(name)
    hospital_number = extract_hospital_number(text)
    masked_identifier = mask_hospital_number(hospital_number)
    gender = first_match(text, [
        r"性别\s*[:：]?\s*(男|女)",
        r"[，,\s](男|女)[，,\s]"
    ])
    age = first_match(text, [
        r"年龄\s*[:：]?\s*((?:\d{1,3}\s*岁(?:\s*\d{1,2}\s*月)?(?:\s*\d{1,2}\s*天)?|\d{1,2}\s*月(?:\s*\d{1,2}\s*天)?|\d{1,3}\s*天))",
        r"[，,\s]((?:\d{1,3}\s*岁(?:\s*\d{1,2}\s*月)?(?:\s*\d{1,2}\s*天)?|\d{1,2}\s*月(?:\s*\d{1,2}\s*天)?|\d{1,3}\s*天))[，,\s]"
    ])
    age = re.sub(r"\s+", "", age)
    chief_complaint = section_text(
        text,
        ["主诉"],
        ["现病史", "既往史", "入院情况", "体格检查", "辅助检查", "诊断", "入院诊断", "出院诊断"],
    )
    admissions = extract_admission_conditions_by_rules(text)
    blood_pressure_records = extract_blood_pressure_records(text)
    diagnoses = _extract_diagnoses(text, pages)
    blood_pressure = next(
        (item["blood_pressure"] for item in blood_pressure_records
         if item.get("stage") in ["入院时", "入院后"] and valid_bp(item.get("blood_pressure"))),
        next((item["blood_pressure"] for item in admissions if valid_bp(item.get("blood_pressure"))), parse_bp(text)),
    )

    if not valid_bp(blood_pressure):
        blood_pressure = {"systolic": "", "diastolic": "", "raw": ""}

    return {
        "name": masked_name or MISSING,
        "masked_name": masked_name or MISSING,
        "masked_identifier": masked_identifier or MISSING,
        "patient_internal_id": make_patient_internal_id(masked_identifier or hospital_number or clean_name(name)) or MISSING,
        "gender": gender or MISSING,
        "age": age or MISSING,
        "chief_complaint": chief_complaint or MISSING,
        "blood_pressure": blood_pressure,
        "blood_pressure_records": blood_pressure_records,
        "admission_conditions": admissions,
        "symptoms": [],
        "diagnosis": diagnoses[0]["content"] if diagnoses else MISSING,
        "diagnoses": diagnoses,
        "lab_results": []
    }


def merge_extraction(rule_data, llm_data):
    data = dict(rule_data)

    # The LLM must never restore or invent a real patient name. The name field
    # comes exclusively from the deterministic local pseudonymization step.
    for key in ["gender", "age", "chief_complaint", "diagnosis"]:
        value = clean_value(llm_data.get(key))
        if value and value != MISSING:
            data[key] = value

    if isinstance(llm_data.get("blood_pressure"), str):
        llm_data["blood_pressure"] = parse_bp(llm_data["blood_pressure"])

    if isinstance(llm_data.get("blood_pressure"), dict):
        bp = llm_data["blood_pressure"]
        if bp.get("systolic") and bp.get("diastolic"):
            data["blood_pressure"] = {
                "systolic": str(bp.get("systolic", "")),
                "diastolic": str(bp.get("diastolic", "")),
                "raw": bp.get("raw", "")
            }

    if isinstance(llm_data.get("admission_conditions"), list) and llm_data["admission_conditions"]:
        data["admission_conditions"] = llm_data["admission_conditions"]

    if isinstance(llm_data.get("blood_pressure_records"), list) and llm_data["blood_pressure_records"]:
        data["blood_pressure_records"] = llm_data["blood_pressure_records"]

    if isinstance(llm_data.get("diagnoses"), list) and llm_data["diagnoses"]:
        data["diagnoses"] = llm_data["diagnoses"]

    for key in ["symptoms", "lab_results"]:
        if isinstance(llm_data.get(key), list) and llm_data[key]:
            data[key] = llm_data[key]

    return data


def has_target_fields(data):
    bp = data.get("blood_pressure", {})
    return any([
        data.get("name") and data["name"] != MISSING,
        data.get("gender") and data["gender"] != MISSING,
        data.get("age") and data["age"] != MISSING,
        data.get("chief_complaint") and data["chief_complaint"] != MISSING,
        isinstance(data.get("admission_conditions"), list) and data["admission_conditions"],
        isinstance(data.get("diagnoses"), list) and data["diagnoses"],
        isinstance(bp, dict) and bp.get("systolic") and bp.get("diastolic"),
    ])




def extract_from_chunk(text_chunk):
    text_chunk = normalize_medical_text(text_chunk)
    rule_data = extract_by_rules(text_chunk)
    llm_text_chunk, _ = deidentify_medical_text(text_chunk)

    # 目标字段已由规则抽到时直接返回，避免每个 chunk 都等待本地大模型。
    if has_target_fields(rule_data):
        return rule_data

    prompt = f"""
你是医疗信息结构化抽取系统（严格模式）。

必须抽取：

【患者信息】
- name
- gender
- age

【临床信息】
- chief_complaint
- blood_pressure
- blood_pressure_records（所有血压记录，标明 stage 和 admission_index）
- admission_conditions（每次入院情况；每一项包含 blood_pressure）
- symptoms
- diagnosis
- diagnoses（诊断情况，如入院诊断、出院诊断、初步诊断）
- lab_results

规则：
1. 有就必须抽取
2. 没有写“未提及”
3. JSON必须合法
4. 血压必须可识别（120/80）
5. 如果有多次“入院情况”，必须分别抽取每次入院情况中的血压
6. 血压必须区分来源阶段：入院时、入院后、治疗后、目前情况、出院时、动态血压、病程中、来源待确认

输出格式：

{{
  "name": "",
  "gender": "",
  "age": "",
  "chief_complaint": "",
  "blood_pressure": {{
    "systolic": "",
    "diastolic": "",
    "raw": ""
  }},
  "blood_pressure_records": [
    {{
      "index": 1,
      "stage": "入院时",
      "admission_index": 1,
      "measurement_type": "患者实测值",
      "time_source": "入院时间",
      "section": "入院情况",
      "confidence": 0.95,
      "review_status": "已确认",
      "source_text": "",
      "blood_pressure": {{
        "systolic": "",
        "diastolic": "",
        "raw": ""
      }},
      "context": ""
    }}
  ],
  "admission_conditions": [
    {{
      "index": 1,
      "title": "",
      "blood_pressure": {{
        "systolic": "",
        "diastolic": "",
        "raw": ""
      }},
      "text": ""
    }}
  ],
  "symptoms": [],
  "diagnosis": "",
  "diagnoses": [
    {{
      "type": "",
      "content": ""
    }}
  ],
  "lab_results": []
}}

隐私要求：病历中的姓名和身份字段已经脱敏；name只能输出脱敏标识，不得还原或猜测真实姓名。

病历：
{llm_text_chunk}
"""

    try:
        result = ask_siliconflow(prompt)
    except Exception as e:
        print("[LLM ERROR]", e)
        return rule_data

    raw = extract_llm_text(result)

    print("\n========== LLM RESULT ==========")
    print("[LLM RESPONSE LENGTH]", len(raw) if raw else 0)

    raw = clean_json(raw)

    if not raw:
        print("[WARN] empty json after clean")
        return rule_data

    try:
        data = json.loads(raw)
    except Exception as e:
        print("[JSON PARSE ERROR]", e)
        return rule_data

    if isinstance(data.get("blood_pressure"), str):
        data["blood_pressure"] = parse_bp(data["blood_pressure"])

    if not isinstance(data.get("blood_pressure"), dict):
        data["blood_pressure"] = {"systolic": "", "diastolic": "", "raw": ""}

    if not data.get("symptoms"):
        data["symptoms"] = [MISSING]

    if not data.get("diagnosis"):
        data["diagnosis"] = MISSING

    return merge_extraction(rule_data, data)
