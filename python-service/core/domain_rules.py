"""领域规则表，来自 assets/rules/domain_rules.json。

放在 JSON 里的原因：这些是需要随病历书写习惯不断补充的领域知识（病种名称、
术语属性、章节标题），改动它们不应该需要动 Python 代码。

加载在 import 时完成一次。文件缺失或格式错误会立刻抛错并指出路径，
避免带着空词表静默跑完整批处理。
"""

import json
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
RULES_PATH = PROJECT_ROOT / "assets" / "rules" / "domain_rules.json"

_REQUIRED = (
    "medical_keywords", "chunk_medical_keywords", "identity_keywords",
    "semantic_keywords", "progress_note_headings", "protected_qualifiers",
    "attribute_groups", "non_term_phrases", "diagnosis_terms",
    "clinical_finding_terms", "diagnosis_ocr_corrections",
    "term_type_rules", "unmapped_markers", "event_headings",
)


def _load(path=RULES_PATH):
    try:
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise RuntimeError(f"规则文件缺失：{path}")
    except ValueError as exc:
        raise RuntimeError(f"规则文件不是合法 JSON：{path}\n{exc}")

    missing = [key for key in _REQUIRED if key not in payload]
    if missing:
        raise RuntimeError(f"规则文件缺少字段 {missing}：{path}")
    return payload


_RULES = _load()

# 关键词与词表统一用 tuple，避免调用方误改模块级常量。
MEDICAL_KEYWORDS = tuple(_RULES["medical_keywords"])
# Kept separate from MEDICAL_KEYWORDS: this one decides whether a chunk is worth
# processing, while MEDICAL_KEYWORDS scores PDF text quality. Merging them would
# change how text_quality_score ranks text layers against OCR output.
CHUNK_MEDICAL_KEYWORDS = tuple(_RULES["chunk_medical_keywords"])
IDENTITY_KEYWORDS = tuple(_RULES["identity_keywords"])
SEMANTIC_KEYWORDS = tuple(_RULES["semantic_keywords"])
PROGRESS_NOTE_HEADINGS = tuple(_RULES["progress_note_headings"])
PROTECTED_QUALIFIERS = tuple(_RULES["protected_qualifiers"])
NON_TERM_PHRASES = tuple(_RULES["non_term_phrases"])
DIAGNOSIS_TERMS = tuple(_RULES["diagnosis_terms"])
# Organ/function abnormalities that belong in a findings view, not in the
# diagnosis table or the ICD-11 coding queue (e.g. 肝功能异常, 心肌损害).
CLINICAL_FINDING_TERMS = tuple(_RULES["clinical_finding_terms"])
# Rewrites OCR-mangled wording into the spelling DIAGNOSIS_TERMS knows. Applied
# before matching, because a name that differs by one garbled character fails
# the substring lookup and would otherwise fall through to the loose fallback.
# Order is significant: each rule sees the previous rule's output.
DIAGNOSIS_OCR_CORRECTIONS = tuple(
    (rule["pattern"], rule["replacement"])
    for rule in _RULES["diagnosis_ocr_corrections"]
)

ATTRIBUTE_GROUPS = {
    group: tuple(values) for group, values in _RULES["attribute_groups"].items()
}
V1_COVERAGE_TARGETS = _RULES.get("v1_coverage_targets", {})

# 术语类型判定：顺序即优先级，得分相同时靠前的类型胜出，不要重排。
TERM_TYPE_RULES = [
    (kind, tuple(words)) for kind, words in _RULES["term_type_rules"].items()
]
UNMAPPED_MARKERS = {
    kind: tuple(markers) for kind, markers in _RULES["unmapped_markers"].items()
}
# 医疗事件标题，用于在病历里定位章节起点。
EVENT_HEADINGS = tuple(_RULES["event_headings"])
