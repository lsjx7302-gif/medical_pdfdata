def _is_missing(value):
    return not value or value in ["未提及", "未解析"]


def _dedupe_dicts(items, keys):
    seen = set()
    result = []

    for item in items:
        marker = tuple(
            str(item.get("date", "") if key == "date_time" and not item.get(key) else item.get(key, ""))
            for key in keys
        )
        if marker in seen:
            continue
        seen.add(marker)
        result.append(item)

    return result


def merge_results(results):
    final = {
        "name": "",
        "gender": "",
        "age": "",
        "chief_complaint": "",
        "blood_pressure": {
            "systolic": "",
            "diastolic": "",
            "raw": ""
        },
        "blood_pressure_records": [],
        "admission_conditions": [],
        "symptoms": [],
        "diagnosis": "",
        "diagnoses": [],
        "lab_results": []
    }

    for r in results:
        for key in ["name", "gender", "age", "chief_complaint", "diagnosis"]:
            if _is_missing(final[key]) and not _is_missing(r.get(key)):
                final[key] = r[key]

        bp = r.get("blood_pressure", {})
        if isinstance(bp, dict):
            if not final["blood_pressure"]["systolic"] and bp.get("systolic"):
                final["blood_pressure"]["systolic"] = bp.get("systolic", "")
            if not final["blood_pressure"]["diastolic"] and bp.get("diastolic"):
                final["blood_pressure"]["diastolic"] = bp.get("diastolic", "")
            if not final["blood_pressure"]["raw"] and bp.get("raw"):
                final["blood_pressure"]["raw"] = bp.get("raw", "")

        if isinstance(r.get("blood_pressure_records"), list):
            final["blood_pressure_records"].extend(r["blood_pressure_records"])

        if isinstance(r.get("admission_conditions"), list):
            final["admission_conditions"].extend(r["admission_conditions"])

        if isinstance(r.get("diagnoses"), list):
            final["diagnoses"].extend(r["diagnoses"])

        if isinstance(r.get("symptoms"), list):
            final["symptoms"].extend(r["symptoms"])

        if isinstance(r.get("lab_results"), list):
            final["lab_results"].extend(r["lab_results"])

    final["admission_conditions"] = _dedupe_dicts(
        final["admission_conditions"],
        ["title", "text"]
    )
    final["blood_pressure_records"] = _dedupe_dicts(
        sorted(
            final["blood_pressure_records"],
            key=lambda item: item.get("date_time") or item.get("date") or "9999-99-99"
        ),
        ["blood_pressure", "date_time", "event_type", "section", "source_text"]
    )
    final["diagnoses"] = _dedupe_dicts(
        final["diagnoses"], ["type", "content", "department", "date_time"]
    )
    final["symptoms"] = sorted({item for item in final["symptoms"] if not _is_missing(item)})
    final["lab_results"] = _dedupe_dicts(final["lab_results"], ["name", "value", "unit"])

    if _is_missing(final["diagnosis"]) and final["diagnoses"]:
        final["diagnosis"] = final["diagnoses"][0].get("content", "")

    return final
