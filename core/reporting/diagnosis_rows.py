"""Diagnosis report rows, including OCR-noise and consultation filtering."""

import re
from core.extraction.time_binding import extract_datetime
from pathlib import Path
from core.reporting.corrections import _resolve_duplicate_result
from core.reporting.labels import _display_identifiers, _normalize_department


def _doctor_diagnoses(content):
    """Extract explicit disease names from noisy OCR diagnosis text."""
    text = re.sub(r"\s+", "", str(content or ""))
    candidates = [
        "\u9ad8\u8840\u538b", "\u80a5\u80d6\u75c7", "\u80a5\u80d6", "\u8102\u80aa\u809d", "\u809d\u529f\u80fd\u5f02\u5e38",
        "\u9ad8\u8102\u8840\u75c7", "\u8840\u8102\u5f02\u5e38", "\u9ad8\u80f0\u5c9b\u7d20\u8840\u75c7", "\u7ef4\u751f\u7d20D\u7f3a\u4e4f",
        "\u9ed1\u68d8\u76ae\u75c5", "\u5de6\u5fc3\u5ba4\u80a5\u539a", "\u7cd6\u5c3f\u75c5", "\u8102\u4ee3\u8c22\u5f02\u5e38",
        "\u9ad8\u80c6\u56fa\u9187\u8840\u75c7", "\u9ad8\u7518\u6cb9\u4e09\u916f\u8840\u75c7", "\u9ad8\u7518\u6cb9\u4e09\u916a\u8840\u75c7", "\u8102\u80aa\u4ee3\u8c22\u5f02\u5e38",
        "\u77ed\u9635\u5ba4\u6027\u5fc3\u52a8\u8fc7\u901f", "\u513f\u7ae5\u9752\u5c11\u5e74\u4ee3\u8c22\u7efc\u5408\u5f81",
        "\u80f0\u5c9b\u7d20\u62b5\u6297", "\u7cd6\u8010\u91cf\u53d7\u635f",
        "\u6025\u6027\u5fc3\u529b\u8870\u7aed", "\u6162\u6027\u80be\u810f\u75c5", "\u591a\u56ca\u80be",
        "\u80be\u6027\u9ad8\u8840\u538b", "\u80be\u6027\u8d2b\u8840", "\u80be\u52a8\u8109\u72ed\u7a84",
        "\u80ba\u708e", "\u80f8\u8154\u79ef\u6db2", "\u5fc3\u529b\u8870\u7aed", "\u5fc3\u808c\u635f\u5bb3",
        "\u9f3b\u7aa6\u708e", "\u4e0a\u547c\u5438\u9053\u611f\u67d3", "\u652f\u539f\u4f53\u611f\u67d3", "\u6025\u6027\u611f\u67d3\u76f8\u5173\u6027\u8111\u75c5",
        "\u4f4e\u9499\u8840\u75c7", "\u5047\u6027\u7532\u72b6\u65c1\u817a\u529f\u80fd\u51cf\u9000\u75c7", "\u8d2b\u8840", "\u5305\u76ae\u56ca\u80bf", "\u5305\u76ae\u8e47\u80bf", "\u5305\u76ae\u55e3\u80bf", "\u5305\u76ae\u80bf\u7269",
        "双眼屈光不正", "屈光不正"
    ]
    found = [name for name in candidates if name in text]
    if "\u80a5\u80d6\u75c7" in found and "\u80a5\u80d6" in found:
        found.remove("\u80a5\u80d6")
    if "双眼屈光不正" in found and "屈光不正" in found:
        found.remove("屈光不正")
    if re.search(r"\u80a5\u80d6[\u75a0-\u75ff]", text) and "\u80a5\u80d6\u75c7" not in found:
        found.append("\u80a5\u80d6\u75c7")
    if re.search(r"\u8102[\u80a1\u80a2\u80aa][\u809a\u809d]", text) and "\u8102\u80aa\u809d" not in found:
        found.append("\u8102\u80aa\u809d")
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


def result_to_diagnosis_rows(result):
    result = _resolve_duplicate_result(result)
    raw = result.get("raw", {}) or {}
    patient_id, visit_id = _display_identifiers(result, raw)
    candidates_by_department = {}
    for item in raw.get("diagnoses", []) or []:
        item = item if isinstance(item, dict) else {}
        if _is_non_diagnostic_consultation_item(item):
            continue
        department = _normalize_department(item.get("department", ""))
        diagnosis_content = _complete_diagnosis_content(item.get("content", ""))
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
                for source, target in {
                    "包皮嗣肿": "包皮囊肿",
                    "包皮蹇肿": "包皮囊肿",
                    "高甘油三酪血症": "高甘油三酯血症",
                    "低钙血疳": "低钙血症",
                    "假性甲状旁腺功能减退疳": "假性甲状旁腺功能减退症",
                }.items():
                    part = part.replace(source, target)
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
        merged.pop("_score", None)
        rows.append(merged)
    return rows
