"""术语审核队列的分诊与同形异义检查。

审核队列里的 147 行不是同一种问题：有的是本地概念已经匹配上、只差自动通过
门槛，有的是概念库里根本没有这个词，还有的是 OCR 或句子碎片。把它们算成
一个「人工审核量」，会让人误以为需要逐条看 147 次，也会掩盖真正的瓶颈。

这个模块只做分类和检查，不改数据；工具和测试共用同一套判断。
"""

import json
from collections import Counter, defaultdict

from core.knowledge.terminology import normalize_term


AUTO_APPROVE_CONFIDENCE = 0.90
AUTO_APPROVE_MARGIN = 0.08
ICD11_REVIEW_SCORE = 0.75

# 这三个原因说明本地概念本身是对的，只是自动通过条件没满足。它们最值得
# 优先看：不是「认不出」，而是「认出了但不敢自动放行」。
STRONG_BLOCKED_REASONS = (
    "external_code_missing",
    "external_mapping_not_exact",
    "icd11_not_verified",
)

REASON_LABELS = {
    "no_local_concept": "概念库没有该术语（ICD-11 有命中）",
    "no_local_concept_no_icd11": "概念库没有该术语（ICD-11 也无可靠命中）",
    "confidence_below_threshold": "置信度低于 0.90",
    "margin_below_threshold": "与第二候选差距不足 0.08",
    "fuzzy_only": "只靠模糊匹配",
    "external_code_missing": "本地概念没有登记外部编码",
    "external_mapping_not_exact": "外部编码不是 equivalent",
    "icd11_not_verified": "诊断类缺少 ICD-11 佐证",
    "would_auto_approve": "已满足自动通过条件（不应留在队列）",
    "evidence_unreadable": "匹配证据不是合法 JSON",
}


def _as_float(value, default=0.0):
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def parse_evidence(value):
    """Return the evidence dict, or ``None`` when it cannot be parsed."""
    if isinstance(value, dict):
        return value
    try:
        payload = json.loads(value or "{}")
    except (TypeError, ValueError):
        return None
    return payload if isinstance(payload, dict) else None


def pending_reason(row):
    """Name the first auto-approval condition this pending row failed.

    ``row`` comes from ``terminology_mapping``: ``term_type``, ``confidence``
    and ``match_evidence`` are the fields that matter. The order mirrors
    ``TerminologyService.map_term`` so the label points at the real blocker.
    """
    evidence = parse_evidence(row.get("match_evidence"))
    if evidence is None:
        return "evidence_unreadable"
    candidates = evidence.get("candidates") or []
    if not candidates:
        selected = evidence.get("icd11_selected") or {}
        if (
            selected.get("code")
            and _as_float(selected.get("score")) >= ICD11_REVIEW_SCORE
        ):
            return "no_local_concept"
        return "no_local_concept_no_icd11"

    best = candidates[0] or {}
    confidence = _as_float(best.get("confidence"), _as_float(row.get("confidence")))
    # A single candidate has no runner-up to compare against; map_term treats
    # its margin as the confidence itself, and the audit must agree.
    margin = (
        confidence - _as_float(candidates[1].get("confidence"))
        if len(candidates) > 1 else confidence
    )
    if confidence < AUTO_APPROVE_CONFIDENCE:
        return "confidence_below_threshold"
    if margin < AUTO_APPROVE_MARGIN:
        return "margin_below_threshold"
    if int(best.get("match_level") or 0) >= 5:
        return "fuzzy_only"
    if not best.get("external_codes_verified"):
        return "external_code_missing"
    if not best.get("external_mapping_exact"):
        return "external_mapping_not_exact"
    if row.get("term_type") == "disease" and not best.get("icd11_match_verified"):
        return "icd11_not_verified"
    return "would_auto_approve"


def _term_key(row):
    return (
        str(row.get("term_type") or ""),
        normalize_term(row.get("normalized_term") or row.get("raw_term") or ""),
    )


def summarize_pending(rows):
    """Aggregate pending review rows into reasons, distinct terms and duplicates.

    ``duplicate_rows`` counts rows beyond the first for the same normalized
    term. One human conclusion is stored per term, so this is the part of the
    queue that the learned table will cover automatically next time.
    """
    rows = list(rows)
    by_reason = Counter()
    terms_by_reason = defaultdict(set)
    patients_by_term = defaultdict(set)
    strong = {}
    unexpected = []

    for row in rows:
        reason = pending_reason(row)
        key = _term_key(row)
        by_reason[reason] += 1
        terms_by_reason[reason].add(key)
        patients_by_term[key].add(str(row.get("patient_id") or ""))
        if reason == "would_auto_approve":
            unexpected.append({
                "term": key[1],
                "term_type": key[0],
                "concept_id": row.get("concept_id") or "",
                "confidence": _as_float(row.get("confidence")),
            })
        elif reason in STRONG_BLOCKED_REASONS:
            item = strong.setdefault(key, {
                "term": key[1],
                "term_type": key[0],
                "concept_id": row.get("concept_id") or "",
                "confidence": _as_float(row.get("confidence")),
                "reason": reason,
                "patients": set(),
            })
            item["patients"].update(patients_by_term[key])

    strong_items = []
    for item in strong.values():
        item["patient_count"] = len(item["patients"])
        item.pop("patients")
        strong_items.append(item)
    strong_items.sort(
        key=lambda item: (-item["patient_count"], item["term_type"], item["term"])
    )

    return {
        "rows": len(rows),
        "distinct_terms": len(patients_by_term),
        "duplicate_rows": len(rows) - len(patients_by_term),
        "by_reason": dict(sorted(by_reason.items(), key=lambda item: (-item[1], item[0]))),
        "distinct_by_reason": {
            reason: len(keys)
            for reason, keys in sorted(
                terms_by_reason.items(), key=lambda item: (-len(item[1]), item[0])
            )
        },
        "strong_blocked": strong_items,
        "unexpected": unexpected,
    }


def repeated_terms(rows, limit=10):
    """Return terms ordered by how many patients share the same surface form."""
    grouped = {}
    for row in rows:
        key = _term_key(row)
        item = grouped.setdefault(key, {
            "term": key[1],
            "term_type": key[0],
            "rows": 0,
            "patients": set(),
            "reason": pending_reason(row),
        })
        item["rows"] += 1
        item["patients"].add(str(row.get("patient_id") or ""))
    items = []
    for item in grouped.values():
        item["patient_count"] = len(item["patients"])
        item.pop("patients")
        items.append(item)
    items.sort(key=lambda item: (-item["patient_count"], -item["rows"], item["term"]))
    return items[:limit] if limit else items


def audit_learned_conflicts(learned_rows, concept_terms, mapping_rows):
    """Find rejections that may shadow a real concept or another meaning.

    A human conclusion is keyed by ``(term_type, normalized term)``. That is
    deliberately narrow, but it still applies to every future patient. This
    audit flags the cases where the key is too broad in practice:

    * ``rejected_shadows_concept``: the rejected surface is an active concept
      name in the same term type — likely a wrong rejection, or a homograph
      the reviewer had context for.
    * ``rejected_reused_across_patients``: the same surface was seen in more
      than one patient, so a context-specific rejection now travels.
    * ``rejected_surface_in_other_type``: the same surface also appears as a
      different term type, whose conclusions are stored separately.
    * ``conflicting_learned_decisions``: the same key has both a rejection and
      an approval/correction (should be impossible under the unique key).
    """
    concept_index = defaultdict(list)
    for item in concept_terms:
        surface = normalize_term(
            item.get("normalized_term") or item.get("term") or ""
        )
        if surface:
            concept_index[(str(item.get("term_type") or ""), surface)].append(item)

    mappings_by_surface = defaultdict(lambda: {"patients": set(), "types": set()})
    decisions_by_surface = defaultdict(set)
    for row in mapping_rows:
        surface = normalize_term(
            row.get("normalized_term") or row.get("raw_term") or ""
        )
        if not surface:
            continue
        entry = mappings_by_surface[surface]
        entry["patients"].add(str(row.get("patient_id") or ""))
        entry["types"].add(str(row.get("term_type") or ""))
        if row.get("decision"):
            decisions_by_surface[surface].add(str(row.get("decision")))

    decisions_by_key = defaultdict(set)
    for entry in learned_rows:
        surface = normalize_term(
            entry.get("normalized_term") or entry.get("raw_term") or ""
        )
        term_type = str(entry.get("term_type") or "")
        if surface:
            decisions_by_key[(term_type, surface)].add(str(entry.get("decision") or ""))

    findings = []
    seen = set()
    for entry in learned_rows:
        if entry.get("decision") != "human_rejected":
            continue
        surface = normalize_term(
            entry.get("normalized_term") or entry.get("raw_term") or ""
        )
        term_type = str(entry.get("term_type") or "")
        if not surface:
            continue

        for concept in concept_index.get((term_type, surface), []):
            marker = ("rejected_shadows_concept", term_type, surface, concept.get("concept_id"))
            if marker in seen:
                continue
            seen.add(marker)
            findings.append({
                "kind": "rejected_shadows_concept",
                "term": surface,
                "term_type": term_type,
                "detail": (
                    f"「{surface}」被标为不应映射，但概念库里有同名条目："
                    f"{concept.get('concept_id', '')} "
                    f"{concept.get('preferred_name', '')}"
                ),
            })

        info = mappings_by_surface.get(surface)
        patients = {item for item in (info or {}).get("patients", set()) if item}
        if len(patients) > 1:
            marker = ("rejected_reused_across_patients", term_type, surface)
            if marker not in seen:
                seen.add(marker)
                findings.append({
                    "kind": "rejected_reused_across_patients",
                    "term": surface,
                    "term_type": term_type,
                    "detail": (
                        f"「{surface}」的拒绝结论会套到 {len(patients)} 个患者，"
                        "需要确认它不是只在原语境下成立"
                    ),
                })

        other_types = {
            item for item in (info or {}).get("types", set())
            if item and item != term_type
        }
        if other_types:
            marker = ("rejected_surface_in_other_type", term_type, surface)
            if marker not in seen:
                seen.add(marker)
                findings.append({
                    "kind": "rejected_surface_in_other_type",
                    "term": surface,
                    "term_type": term_type,
                    "detail": (
                        f"「{surface}」在 {term_type} 下被拒绝，但同一字面还出现在 "
                        f"{'、'.join(sorted(other_types))}；不同类型的结论互不影响"
                    ),
                })

    for (term_type, surface), decisions in decisions_by_key.items():
        if "human_rejected" in decisions and (
            {"human_approved", "human_corrected"} & decisions
        ):
            findings.append({
                "kind": "conflicting_learned_decisions",
                "term": surface,
                "term_type": term_type,
                "detail": (
                    f"「{surface}」同时存在拒绝和通过/修正结论："
                    f"{'、'.join(sorted(decisions))}"
                ),
            })

    findings.sort(key=lambda item: (item["kind"], item["term_type"], item["term"]))
    return findings
