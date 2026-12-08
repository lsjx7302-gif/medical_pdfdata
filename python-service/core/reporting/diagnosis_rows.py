"""Diagnosis report rows, including OCR-noise and consultation filtering."""

import re
from core.extraction.diagnosis import (
    apply_ocr_corrections,
    clean_disease_name,
    is_clinical_finding,
    is_valid_disease_name,
)
from core.extraction.time_binding import extract_datetime
from core.knowledge.terminology import (
    ICD11_MATCH_MIN_SCORE,
    normalize_term,
    preferred_name_for_surface,
)
from pathlib import Path
from core.reporting.corrections import _resolve_duplicate_result
from core.reporting.labels import _display_identifiers, _normalize_department
from core.reporting.source_keys import dump_fact_ids, report_source_key
from core.domain_rules import DIAGNOSIS_TERMS


ICD11_CODE_COLUMN = "ICD-11编码"
ICD11_TITLE_COLUMN = "ICD-11名称"
ICD11_UNMATCHED = "未匹配"


def _term_keys(*values):
    keys = {normalize_term(value) for value in values if value}
    keys.discard("")
    return keys


def _without_parenthetical(key):
    return re.sub(r"[\(（〔\[【].*?[\)）〕\]】]", "", key or "")


# A report row can merge "高血压" while the terminology layer only kept the
# graded form "高血压 2 级". These qualifiers do not change the disease
# identity, so borrowing the code is safe. Etiological prefixes such as
# "肾性" / "原发性" are deliberately not in this list.
_SAFE_SUFFIX = re.compile(
    r"^(?:病|症|[0-9一二三四五六七八九十]+(?:级|期|度)|轻度|中度|重度)$"
)
_SAFE_PREFIX = re.compile(r"^(?:轻度|中度|重度|双|双眼|左|右|左侧|右侧)$")


def _safe_qualifier_match(part_key, term_key):
    if not part_key or not term_key:
        return False
    if term_key.startswith(part_key):
        return bool(_SAFE_SUFFIX.fullmatch(term_key[len(part_key):]))
    if term_key.endswith(part_key):
        return bool(_SAFE_PREFIX.fullmatch(term_key[:-len(part_key)]))
    if part_key.startswith(term_key):
        return bool(_SAFE_SUFFIX.fullmatch(part_key[len(term_key):]))
    if part_key.endswith(term_key):
        return bool(_SAFE_PREFIX.fullmatch(part_key[:-len(term_key)]))
    return False


def _verified_icd11(keys, selected):
    """Return (code, title) only when the ICD-11 hit is safe to publish.

    Mirrors ``TerminologyService._attach_icd11``: a local score of 0.90+ or an
    exact title/matching label. Low-score results stay in the JSON/database
    evidence but must not be presented as the diagnosis's code.
    """
    selected = selected or {}
    code = str(selected.get("code") or "").strip()
    if not code:
        return None
    try:
        score = float(selected.get("score") or 0)
    except (TypeError, ValueError):
        score = 0.0
    labels = {normalize_term(selected.get("title", ""))}
    labels.update(
        normalize_term(item.get("label", ""))
        for item in selected.get("matching_terms") or []
    )
    labels.discard("")
    if score >= ICD11_MATCH_MIN_SCORE or (keys & labels):
        return code, str(selected.get("title") or "")
    return None


def _icd11_code_index(raw):
    """Map normalized disease names to verified ICD-11 codes.

    ``normalized_terms`` is produced by the terminology service and already
    carries the ICD-11 lookup performed during extraction. The report layer
    only reuses verified hits here; it never invents a code.
    """
    index = {}
    for term in raw.get("normalized_terms") or []:
        if not isinstance(term, dict) or term.get("term_type") != "disease":
            continue
        keys = _term_keys(
            term.get("raw_term"),
            term.get("normalized_term"),
            term.get("match_key"),
        )
        selected = term.get("icd11_selected") or {}
        verified = _verified_icd11(keys, selected)
        if not verified:
            concept = term.get("selected_concept") or {}
            if concept.get("icd11_match_verified") and concept.get("icd11_code"):
                verified = (
                    concept.get("icd11_code"),
                    concept.get("icd11_title") or concept.get("preferred_name", ""),
                )
                selected = {
                    "score": concept.get("icd11_match_score"),
                }
        if not verified or not verified[0]:
            continue
        try:
            score = float(selected.get("score") or 0)
        except (TypeError, ValueError):
            score = 0.0
        for key in keys | {_without_parenthetical(key) for key in keys}:
            if not key:
                continue
            existing = index.get(key)
            if existing is None or score > existing[2]:
                index[key] = (verified[0], verified[1], score)
    return index


def _lookup_icd11(part, index, icd_client=None):
    keys = _term_keys(apply_ocr_corrections(part))
    keys |= {_without_parenthetical(key) for key in keys}
    keys.discard("")
    for key in sorted(keys, key=lambda item: (-len(item), item)):
        hit = index.get(key)
        if hit:
            return hit[0], hit[1]
    part_key = _without_parenthetical(normalize_term(apply_ocr_corrections(part)))
    qualifier_hits = [
        (len(key), key, hit)
        for key, hit in index.items()
        if _safe_qualifier_match(part_key, key)
    ]
    if qualifier_hits:
        qualifier_hits.sort(key=lambda item: (-item[0], item[1], item[2][0]))
        return qualifier_hits[0][2][0], qualifier_hits[0][2][1]
    if not icd_client or not getattr(icd_client, "enabled", True) or len(part) < 2:
        return None
    try:
        result = icd_client.search_diagnosis(part, limit=5)
    except Exception:
        return None
    candidates = list(result.get("candidates") or [])
    if result.get("selected") and result["selected"] not in candidates:
        candidates.insert(0, result["selected"])
    for candidate in candidates:
        verified = _verified_icd11(keys, candidate)
        if verified:
            return verified
    preferred = preferred_name_for_surface(part)
    if preferred and normalize_term(preferred) not in keys:
        preferred_keys = _term_keys(preferred)
        try:
            result = icd_client.search_diagnosis(preferred, limit=5)
        except Exception:
            return None
        candidates = list(result.get("candidates") or [])
        if result.get("selected") and result["selected"] not in candidates:
            candidates.insert(0, result["selected"])
        for candidate in candidates:
            verified = _verified_icd11(preferred_keys, candidate)
            if verified:
                return verified
    return None


def _icd11_columns(content, index, icd_client=None):
    """Build aligned code/title strings for a merged diagnosis row list."""
    parts = [part.strip() for part in str(content or "").split("、") if part.strip()]
    if not parts:
        return "", ""
    codes = []
    titles = []
    for part in parts:
        hit = _lookup_icd11(part, index, icd_client)
        if hit:
            codes.append(hit[0])
            # ICD titles may themselves contain the enumeration comma; replace
            # it so the title column stays positionally aligned with the codes.
            titles.append((hit[1] or ICD11_UNMATCHED).replace("、", "，"))
        else:
            codes.append(ICD11_UNMATCHED)
            titles.append(ICD11_UNMATCHED)
    if not any(code != ICD11_UNMATCHED for code in codes):
        return "", ""
    return "、".join(codes), "、".join(titles)


def _doctor_diagnoses(content):
    """Extract explicit disease names from noisy OCR diagnosis text."""
    text = re.sub(r"\s+", "", apply_ocr_corrections(content))
    candidates = DIAGNOSIS_TERMS
    found = [name for name in candidates if name in text]
    if "\u80a5\u80d6\u75c7" in found and "\u80a5\u80d6" in found:
        found.remove("\u80a5\u80d6")
    if "双眼屈光不正" in found and "屈光不正" in found:
        found.remove("屈光不正")
    return "、".join(dict.fromkeys(found))


def _looks_like_ocr_noise(text):
    compact = re.sub(r"\s+", "", str(text or ""))
    if not compact:
        return True
    chinese = len(re.findall(r"[\u4e00-\u9fff]", compact))
    noisy = len(re.findall(r"[`~!@#$%^&*_+=|\\<>{}\[\]《》〈〉『』【】\"“”'′″…]", compact))
    if noisy >= 6 and noisy > chinese * 0.12:
        return True
    if re.search(r"(签名|医师|医生|主任|主治).{0,20}(签名|日期|薯名|畜壬名)", compact):
        return True
    return False


def _complete_diagnosis_content(content):
    text = " ".join(str(content or "").split()).strip(" ：:；;，,")
    if not text:
        return ""
    # Consent/economics forms are not diagnosis sections. Keep this narrow:
    # critical-illness notices can follow a real diagnosis and must not drop
    # the whole item.
    if re.search(r"(告知同意书|自费药品|医用耗材)", text):
        return ""
    if re.search(r"(敬阅病史|眼部检查|视力|眼压|眼底照相|屈光筛查)", text) and not _doctor_diagnoses(text):
        return ""
    if _looks_like_ocr_noise(text) and not _doctor_diagnoses(text):
        return ""
    named = _doctor_diagnoses(text)
    if named:
        return named
    # Diagnosis matches often include the following treatment, examination,
    # consultation, or signature section. Keep the diagnosis part only.
    text = re.split(
        r"(?:诊疗经过|治疗经过|转入诊疗计划|转科目的|治疗计划|治疗方案|目前情况|"
        r"申请会诊|会诊意见|会诊医生所在科别|用药|医嘱|给予|建议|处理|"
        r"检查结果|实验室检查|辅助检查|专科查体|查体|患儿于|入院后|"
        r"化验检查|肾功三项|血常规|医生签名|医师签名|主治医师|主治|"
        r"住院记录|入院记录)",
        text,
        maxsplit=1,
    )[0]
    text = text.strip(" ：:；;，,")
    text = re.sub(r"^(?:为|考虑为|诊断为|诊断：|诊断:)", "", text).strip(" ：:；;，,")

    text = re.sub(r"\s+", "", text).strip(" ：:；;，,。.")
    if len(text) > 180:
        text = text[:180].rstrip(" ：:；;，,。.")
    if not re.search(r"[\u4e00-\u9fff]", text):
        return ""
    if re.search(r"^(上级|主治|医师|医生|签名|日期|和治疗|转科|转院|特别提示|患者或|家长要求|注意事项|请贵科)", text):
        return ""
    # Everything above only rejects known junk; this is the positive
    # requirement. Without it the fallback kept whatever prose survived the
    # split, which is how "鉴别" and "标准,可" reached the diagnosis table.
    if not is_valid_disease_name(clean_disease_name(text)):
        return ""
    return text


def _diagnosis_role(item, content):
    role = str(item.get("diagnosis_role", "") or "").strip()
    if role:
        return role
    item_type = str(item.get("type", "") or "")
    text = re.sub(r"\s+", "", str(content or item.get("content", "")))
    if re.search(r"疑似|考虑|可能|不除外", item_type + text):
        return "suspected"
    if re.search(r"会诊诊断|会诊意见|印象", item_type + text):
        return "consultation_diagnosis"
    return "confirmed"


def _diagnosis_certainty(item, content):
    certainty = str(item.get("certainty", "") or "").strip()
    if certainty:
        return certainty
    text = re.sub(r"\s+", "", str(content or item.get("content", "")))
    if re.search(r"考虑|疑似|可能|不除外", text) or item.get("type") == "疑似诊断":
        return "suspected"
    return "confirmed"


def _diagnosis_time(item):
    return item.get("date_time") or extract_datetime(item.get("content", ""))


def _is_non_diagnostic_consultation_item(item):
    if item.get("diagnosis_role") or item.get("certainty") in ("suspected", "confirmed"):
        return False
    source = str(item.get("source_section", "") or item.get("type", ""))
    text = re.sub(r"\s+", "", str(item.get("content", "")))
    if source in ("申请会诊的理由和目的", "会诊目的"):
        return True
    if re.search(r"行.*筛查|眼压|视力|视盘|边界清|出血|渗出|眼底检查|屈光筛查", text) and not re.search(r"印象|诊断|考虑|疑似|不除外", text):
        return True
    if source == "病情及诊疗情况" and not re.search(r"考虑|疑似|可能|不除外", text):
        return True
    return False


def result_to_diagnosis_rows(result, icd_client=None):
    result = _resolve_duplicate_result(result)
    raw = result.get("raw", {}) or {}
    patient_id, visit_id = _display_identifiers(result, raw)
    icd_index = _icd11_code_index(raw)
    candidates_by_department = {}
    for item in raw.get("diagnoses", []) or []:
        item = item if isinstance(item, dict) else {}
        if item.get("_manual_suppressed"):
            continue
        if _is_non_diagnostic_consultation_item(item):
            continue
        department = _normalize_department(item.get("department", ""))
        diagnosis_content = _complete_diagnosis_content(item.get("content", ""))
        # Findings such as \u809d\u529f\u80fd\u5f02\u5e38/\u5fc3\u808c\u635f\u5bb3/\u80a0\u9053\u83cc\u7fa4\u5931\u8c03 are kept in the
        # fact archive but must not become diagnosis rows or ICD-11 tasks.
        parts = [
            part.strip() for part in diagnosis_content.split("\u3001")
            if part.strip()
        ]
        diagnosis_content = "\u3001".join(
            part for part in parts if not is_clinical_finding(part)
        )
        if not department or department == "\u672a\u8bc6\u522b" or not diagnosis_content:
            continue
        role = _diagnosis_role(item, diagnosis_content)
        certainty = _diagnosis_certainty(item, item.get("content", ""))
        row = {
            "\u6587\u4ef6\u540d": result.get("file_name", Path(result.get("pdf_path", "")).name),
            "患者内部编号": patient_id,
            "本次住院编号": visit_id,
            "脱敏住院号": raw.get("masked_identifier") if raw.get("masked_identifier") not in (None, "", "未提及") else "未提及",
            "脱敏姓名": raw.get("masked_name") or raw.get("name", ""),
            "\u8bca\u65ad\u79d1\u5ba4": department,
            "\u8bca\u65ad\u5185\u5bb9": diagnosis_content,
            "诊断类型": role,
            "确定性": certainty,
            "确定性触发词": item.get("certainty_text", ""),
            "时间来源": item.get("time_source", ""),
            "来源段落": item.get("source_section", item.get("type", "")),
            "诊断依据": item.get("evidence", item.get("content", "")),
            "事件类型": item.get("event_type", ""),
            "\u5177\u4f53\u65e5\u671f\u65f6\u95f4": _diagnosis_time(item),
            "source_fact_id": item.get("diagnosis_id", ""),
        }
        # Prefer a concise list of explicit disease names over a longer
        # consultation/examination fragment. Length is only the tie-breaker.
        named_count = len(_doctor_diagnoses(item.get("content", "")).split("、"))
        score = (named_count > 0, named_count, len(row["\u8bca\u65ad\u5185\u5bb9"]))
        row["_score"] = score
        if role in ("suspected", "consultation_diagnosis"):
            bucket_key = (department, role, certainty, row.get("来源段落", ""))
        else:
            bucket_key = (department, role, certainty)
        bucket = candidates_by_department.setdefault(bucket_key, [])
        if not any(existing["诊断内容"] == diagnosis_content for existing in bucket):
            bucket.append(row)

    # Merge all valid diagnoses from the same department into one union row.
    rows = []
    for bucket in candidates_by_department.values():
        bucket.sort(key=lambda item: (item.get("具体日期时间", "") or "9999-99-99"))
        merged = bucket[0].copy()
        merged_parts = []
        for item in bucket:
            parts = [part.strip() for part in item["诊断内容"].split("、") if part.strip()]
            if not parts:
                parts = [item["诊断内容"].strip()]
            for part in parts:
                part = re.sub(r"^\d+[.、．]\s*", "", part)
                part = apply_ocr_corrections(part)
                if part not in merged_parts:
                    merged_parts.append(part)
        # Prefer the longest form when both "肥胖" and "肥胖症" occur.
        for short in ("肥胖", "包皮肿物"):
            longer = [part for part in merged_parts if part.startswith(short) and len(part) > len(short)]
            if longer and short in merged_parts:
                merged_parts.remove(short)
        merged["诊断内容"] = "、".join(merged_parts)
        merged["具体日期时间"] = next(
            (item.get("具体日期时间") for item in bucket if item.get("具体日期时间")),
            "",
        )
        for field in ("诊断类型", "确定性", "确定性触发词", "时间来源", "来源段落", "诊断依据", "事件类型"):
            merged[field] = next((item.get(field, "") for item in bucket if item.get(field, "")), "")
        fact_ids = [
            item.get("source_fact_id") for item in bucket
            if item.get("source_fact_id")
        ]
        primary_fact_id = fact_ids[0] if fact_ids else ""
        merged["source_fact_id"] = primary_fact_id
        merged["source_fact_ids_json"] = dump_fact_ids(fact_ids)
        merged["source_key"] = report_source_key(visit_id, primary_fact_id)
        merged[ICD11_CODE_COLUMN], merged[ICD11_TITLE_COLUMN] = _icd11_columns(
            merged["诊断内容"], icd_index, icd_client
        )
        merged.pop("_score", None)
        rows.append(merged)
    return rows
