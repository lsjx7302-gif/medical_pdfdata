"""Prepare terminology rows for the Java persistence layer.

Python owns the Chinese term cleaning/filtering rules. The stateless payload
ships only terms that are safe to persist, already deduplicated by
(term_type, normalized key, terminology_version).
"""

from core.knowledge.terminology import (
    clean_term_candidate,
    is_clean_term_candidate,
    is_plausible_unmapped_term,
    normalize_term,
)


def persistable_terms(raw_or_terms):
    if isinstance(raw_or_terms, dict):
        mappings = raw_or_terms.get("normalized_terms", []) or []
    else:
        mappings = raw_or_terms or []

    seen = set()
    result = []
    for mapping in mappings:
        if not isinstance(mapping, dict):
            continue
        raw_term = clean_term_candidate(mapping.get("raw_term", ""))
        term_type = mapping.get("term_type", "unknown")
        decision = mapping.get("decision", "unmapped")
        normalized_term = mapping.get("normalized_term") or raw_term
        normalized_key = normalize_term(normalized_term)
        marker = (term_type, normalized_key, mapping.get("terminology_version", ""))
        if marker in seen or not is_clean_term_candidate(raw_term, term_type):
            continue
        if decision == "unmapped" and not is_plausible_unmapped_term(raw_term, term_type):
            continue
        seen.add(marker)
        item = dict(mapping)
        item["raw_term"] = raw_term
        item["normalized_term"] = normalized_term
        result.append(item)
    return result
