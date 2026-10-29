"""Blood-pressure copy detection shared by the fact and report layers.

The two layers must agree on what counts as a copied narrative: the fact table
keeps the row and marks ``is_duplicate``, while the report layer drops it when
a non-copied occurrence with the same value and measurement site exists.
Keeping the predicate here avoids importing report code into the fact layer.
"""

import re


def is_copied_narrative(item):
    """Detect BP values copied into summaries rather than measured in that note."""
    if item.get("section") in ("入院情况", "入院查体") or item.get("stage") == "入院时":
        return False
    time_source = str(item.get("time_source", ""))
    text = " ".join(str(item.get(key, "")) for key in (
        "section", "stage", "time_source", "context"
    ))
    compact = re.sub(r"\s+", "", text)
    summary_copy = bool(re.search(
        r"入院诊断|出院诊断|诊断依据|诊疗经过|治疗经过|"
        r"(?:入)?院时间|出院时间|转入时间|转出时间|"
        r"入院情况|入院。?查体|主因.{0,40}入院",
        compact,
    ))
    baseline_exam_copy = (
        time_source != "首次病程记录"
        and bool(re.search(r"既往体健.{0,120}(体格检查|查体)|身高.{0,50}BMI.{0,120}四肢血压", compact))
    )
    # The admission record ends with the guardian's signature followed by the
    # physical-exam vitals. Section detection can label that block 现病史, so a
    # BP there looks like a second measurement when it is the admission exam
    # copied verbatim. Match the signature + vitals run itself, which also
    # survives OCR damage such as "体%检查" or a garbled pulse label.
    signature_vitals_copy = bool(re.search(r"签字.{0,40}体温.{0,60}血压", compact))
    return summary_copy or baseline_exam_copy or signature_vitals_copy


def measurement_site(item):
    """Return a four-limb BP site when the value is explicitly site-labelled."""
    bp = item.get("blood_pressure", {}) or {}
    systolic = re.escape(re.sub(r"\s+", "", str(bp.get("systolic", ""))))
    diastolic = re.escape(re.sub(r"\s+", "", str(bp.get("diastolic", ""))))
    if not systolic or not diastolic:
        return ""
    text = re.sub(r"\s+", "", str(item.get("context", "")))
    pair = rf"{systolic}[/／]{diastolic}"
    aliases = (
        ("左上", "左上"), ("左上肢", "左上"),
        ("左下", "左下"), ("左下肢", "左下"),
        ("右上", "右上"), ("右上肢", "右上"),
        ("右下", "右下"), ("右下肢", "右下"),
    )
    for label, normalized in aliases:
        if re.search(rf"{label}[^,，;；。]{{0,12}}?{pair}", text):
            return normalized
    return ""


def copy_key(item):
    """Value + site key used to decide whether a copy has a real counterpart."""
    bp = item.get("blood_pressure", {}) or {}
    return (
        str(bp.get("systolic", "")),
        str(bp.get("diastolic", "")),
        measurement_site(item),
    )
