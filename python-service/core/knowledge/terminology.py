import json
import re
import unicodedata
from dataclasses import dataclass
from difflib import SequenceMatcher
from pathlib import Path

from core.extraction.diagnosis import apply_ocr_corrections
from core.knowledge.icd_api import ICDAPIClient
from core.domain_rules import (
    ATTRIBUTE_GROUPS,
    NON_TERM_PHRASES,
    PROTECTED_QUALIFIERS,
    TERM_TYPE_RULES,
    UNMAPPED_MARKERS,
    V1_COVERAGE_TARGETS,
)


# The terminology library is source data the code depends on, not pipeline
# output, so it lives outside data/ alongside the other reference material.
DEFAULT_KB_PATH = Path(__file__).resolve().parent.parent.parent / "assets" / "terminology" / "concepts.json"
DEFAULT_V1_CATALOG_PATH = (
    Path(__file__).resolve().parent.parent.parent / "assets" / "terminology" / "catalog_v1_priority.json"
)
DEFAULT_V1_UNIT_PATH = (
    Path(__file__).resolve().parent.parent.parent / "assets" / "terminology" / "catalog_v1_units.json"
)


def preprocess_medical_term(value):
    """Conservative, traceable normalization before terminology matching."""
    original = str(value or "").strip()
    normalized = original
    steps = []

    nfkc = unicodedata.normalize("NFKC", normalized)
    if nfkc != normalized:
        normalized = nfkc
        steps.append("unicode_nfkc")

    replacements = [
        (r"(?i)(?<![A-Za-z])(?:II|Ⅱ)\s*型", "2型", "roman_type_2"),
        (r"(?i)(?<![A-Za-z])(?:III|Ⅲ)\s*型", "3型", "roman_type_3"),
        (r"(?i)\bmg\s*[·•]\s*d[lL]\s*(?:[-−]?\s*1|⁻¹)\b", "mg/dL", "unit_mg_dl"),
        (r"(?i)\bmmol\s*/\s*[lL]\b", "mmol/L", "unit_mmol_l"),
    ]
    for pattern, replacement, step in replacements:
        updated = re.sub(pattern, replacement, normalized)
        if updated != normalized:
            normalized = updated
            steps.append(step)

    # Repair OCR character spacing only in unambiguous Chinese or acronym runs.
    updated = re.sub(r"(?<=[\u4e00-\u9fff])\s+(?=[\u4e00-\u9fff])", "", normalized)
    if updated != normalized:
        normalized = updated
        steps.append("join_spaced_chinese")

    def join_acronym(match):
        return re.sub(r"\s+", "", match.group(0))

    updated = re.sub(r"(?<![A-Za-z])(?:[A-Za-z]\s+){1,}[A-Za-z](?![A-Za-z])", join_acronym, normalized)
    if updated != normalized:
        normalized = updated
        steps.append("join_spaced_acronym")

    updated = re.sub(r"[ \t]+", " ", normalized).strip()
    if updated != normalized:
        normalized = updated
        steps.append("collapse_whitespace")

    return {
        "original": original,
        "normalized": normalized,
        "steps": steps,
        "protected_qualifiers": [word for word in PROTECTED_QUALIFIERS if word in normalized]
    }


def normalize_term(value):
    """Build a lookup key; the conservative normalized display value is retained separately."""
    value = preprocess_medical_term(value)["normalized"].lower()
    value = re.sub(r"[\s_·•]+", "", value)
    value = re.sub(r"[，,。；;：:【】\[\]\"'“”‘’]", "", value)
    return value


def decompose_medical_term(value):
    """Split a composite term for retrieval while retaining all attributes."""
    normalized = preprocess_medical_term(value)["normalized"]
    base_term = normalized
    attributes = {}
    # Longer values first prevents “左” from consuming “左侧”. Equal-length hits
    # are ordered by the value itself rather than by set iteration order, which
    # varies between processes and would make identical input produce JSON that
    # differs run to run.
    for group, values in ATTRIBUTE_GROUPS.items():
        hits = [item for item in values if item in normalized]
        if hits:
            longest = sorted(set(hits), key=lambda item: (-len(item), item))
            attributes[group] = longest
            for item in longest:
                base_term = base_term.replace(item, "")
    base_term = re.sub(r"^[的、,，\s]+|[的、,，\s]+$", "", base_term)
    return {
        "original": value,
        "normalized": normalized,
        "base_term": base_term or normalized,
        "attributes": attributes
    }


def infer_term_type(term, context=""):
    text = f"{term} {context}"
    rules = TERM_TYPE_RULES
    scores = {kind: sum(1 for word in words if word in text) for kind, words in rules}
    best = max(scores, key=scores.get)
    return best if scores[best] else "unknown"


@dataclass(frozen=True)
class Candidate:
    concept: dict
    lexical_score: float
    matched_description: dict
    match_method: str


LEARNED_DECISIONS = ("human_approved", "human_corrected", "human_rejected")

# Disease terms must also agree with an external ICD-11 code before they can
# auto-approve. The ICD-API score is a relevance score (exact matches are 1.0),
# so a high cutoff rejects merely topical or wrong-chapter hits. A candidate
# whose title or matched term is exactly the term/concept name also counts,
# because long correct terms can score just below the cutoff.
ICD11_MATCH_MIN_SCORE = 0.90


class TerminologyService:
    """Versioned terminology mapper with explainable scoring and review decisions."""

    def __init__(
        self, knowledge_base=None, knowledge_base_path=DEFAULT_KB_PATH,
        semantic_reranker=None, catalog_paths=None, icd_client=None,
        learned_terms=None
    ):
        if knowledge_base is None:
            with Path(knowledge_base_path).open("r", encoding="utf-8") as stream:
                knowledge_base = json.load(stream)
        if catalog_paths is None and Path(knowledge_base_path) == DEFAULT_KB_PATH:
            catalog_paths = [DEFAULT_V1_CATALOG_PATH, DEFAULT_V1_UNIT_PATH]
        merged_concepts = {
            concept["local_concept_id"]: concept
            for concept in knowledge_base.get("concepts", [])
        }
        for catalog_path in catalog_paths or []:
            path = Path(catalog_path)
            if not path.exists():
                continue
            with path.open("r", encoding="utf-8") as stream:
                catalog = json.load(stream)
            for concept in catalog.get("concepts", []):
                merged_concepts[concept["local_concept_id"]] = concept
        self.version = knowledge_base["version"]
        self.system_versions = knowledge_base.get("system_versions", {})
        self.rules = knowledge_base.get("mapping_rules", [])
        self.concepts = list(merged_concepts.values())
        self._concept_by_id = {
            concept["local_concept_id"]: concept for concept in self.concepts
        }
        self.learned_terms = self._index_learned_terms(learned_terms)
        self.semantic_reranker = semantic_reranker
        self.icd_client = icd_client if icd_client is not None else ICDAPIClient()
        self._terms = []
        self._exact_index = {}
        self._ngram_index = {}
        for concept in self.concepts:
            if not concept.get("local_concept_id"):
                raise ValueError("every concept must have an independent local_concept_id")
            for description in self.concept_descriptions(concept):
                if description.get("status", "active") != "active":
                    continue
                indexed = normalize_term(description["term"])
                position = len(self._terms)
                self._terms.append((indexed, description, concept))
                self._exact_index.setdefault(indexed, set()).add(position)
                for gram in term_ngrams(indexed):
                    self._ngram_index.setdefault(gram, set()).add(position)

    @staticmethod
    def concept_descriptions(concept):
        descriptions = concept.get("descriptions")
        if descriptions:
            return descriptions
        local_id = concept["local_concept_id"]
        generated = [{
            "description_id": f"{local_id}-D001",
            "term": concept["preferred_name"],
            "description_type": "preferred",
            "language": "zh-CN",
            "source": "local",
            "status": "active"
        }]
        aliases = concept.get("aliases", concept.get("synonyms", []))
        for index, alias in enumerate(aliases, start=2):
            if isinstance(alias, dict):
                synonym = alias["term"]
                description_type = alias.get("description_type", "synonym")
                language = alias.get("language")
                source = alias.get("source", "local")
                status = alias.get("status", "active")
            else:
                synonym = alias
                description_type = "synonym"
                language = None
                source = "local"
                status = "active"
            generated.append({
                "description_id": f"{local_id}-D{index:03d}",
                "term": synonym,
                "description_type": description_type,
                "language": language or ("en" if re.search(r"[A-Za-z]", synonym) else "zh-CN"),
                "source": source,
                "status": status
            })
        return generated

    def coverage_report(self):
        counts = {}
        alias_violations = []
        for concept in self.concepts:
            term_type = concept["term_type"]
            counts[term_type] = counts.get(term_type, 0) + 1
            description_count = len(self.concept_descriptions(concept))
            if description_count < 5 or description_count > 20:
                alias_violations.append({
                    "local_concept_id": concept["local_concept_id"],
                    "description_count": description_count
                })
        priority_names = {
            "高血压", "糖尿病", "冠心病", "肺炎", "脑梗死", "慢性肾病", "心力衰竭",
            "白细胞计数", "血红蛋白", "血小板计数", "葡萄糖", "肌酐", "尿素",
            "总胆固醇", "甘油三酯", "低密度脂蛋白", "收缩压", "舒张压", "体温", "心率"
        }
        available_terms = {
            description["term"]
            for concept in self.concepts
            for description in self.concept_descriptions(concept)
        }
        deficits = {}
        for term_type, (minimum, maximum) in V1_COVERAGE_TARGETS.items():
            actual = counts.get(term_type, 0)
            if actual < minimum:
                deficits[term_type] = minimum - actual
            elif maximum is not None and actual > maximum:
                deficits[term_type] = actual - maximum
        return {
            "counts": counts,
            "concept_total": len(self.concepts),
            "targets": V1_COVERAGE_TARGETS,
            "deficits": deficits,
            "alias_violations": alias_violations,
            "missing_priority_terms": sorted(priority_names - available_terms),
            "priority_complete": priority_names <= available_terms,
            "v1_ready": not deficits and not alias_violations and priority_names <= available_terms
        }

    def _apply_rules(self, normalized, term_type):
        value = normalized
        applied = []
        for rule in self.rules:
            if rule.get("term_type") not in (None, "*", term_type):
                continue
            updated = re.sub(rule["pattern"], rule.get("replacement", ""), value)
            removed_protected = [
                word for word in PROTECTED_QUALIFIERS
                if word in value and word not in updated
            ]
            if removed_protected:
                continue
            if updated != value:
                value = updated
                applied.append(rule["id"])
        return value, applied

    def _candidate_from_positions(self, positions, query, term_type, method, exact=False):
        results = {}
        for position in positions:
            indexed, description, concept = self._terms[position]
            if term_type != "unknown" and concept["term_type"] != term_type:
                continue
            if exact:
                score = 1.0
            elif query and (query in indexed or indexed in query):
                score = 0.88
            else:
                score = SequenceMatcher(None, query, indexed).ratio()
            concept_id = concept["local_concept_id"]
            previous = results.get(concept_id)
            candidate = Candidate(concept, score, description, method)
            if previous is None or score > previous.lexical_score:
                results[concept_id] = candidate
        return sorted(results.values(), key=lambda item: item.lexical_score, reverse=True)

    def candidates(self, raw_term, term_type="unknown", limit=10):
        preprocessing = preprocess_medical_term(raw_term)
        normalized = normalize_term(preprocessing["normalized"])
        ruled, applied_rules = self._apply_rules(normalized, term_type)

        # L1: raw text exactly equals the preferred standard description.
        raw = str(raw_term or "").strip()
        positions = {
            position for position, (_, description, _) in enumerate(self._terms)
            if description["description_type"] == "preferred" and description["term"] == raw
        }
        ranked = self._candidate_from_positions(
            positions, raw, term_type, "level_1_preferred_exact", exact=True
        )

        # L2: conservative character/format normalization then preferred-name lookup.
        if not ranked:
            positions = {
                position for position in self._exact_index.get(normalized, set())
                if self._terms[position][1]["description_type"] == "preferred"
            }
            ranked = self._candidate_from_positions(
                positions, normalized, term_type, "level_2_normalized_preferred", exact=True
            )

        # L3: exact synonym, abbreviation, common name, or colloquial description.
        if not ranked:
            positions = {
                position for position in self._exact_index.get(normalized, set())
                if self._terms[position][1]["description_type"] != "preferred"
            }
            ranked = self._candidate_from_positions(
                positions, normalized, term_type, "level_3_alias_exact", exact=True
            )

        decomposition = decompose_medical_term(preprocessing["normalized"])
        # L4: strip only recorded attributes and retrieve by the remaining base concept.
        if not ranked and (decomposition["attributes"] or ruled != normalized):
            base_key = (
                normalize_term(decomposition["base_term"])
                if decomposition["attributes"] else ruled
            )
            positions = self._exact_index.get(base_key, set())
            ranked = self._candidate_from_positions(
                positions, base_key, term_type, "level_4_compositional_rule", exact=True
            )

        # L5: fuzzy retrieval supplies candidates; it is never sufficient by itself
        # for automatic coding.
        if not ranked:
            gram_hits = {}
            for gram in term_ngrams(normalized):
                for position in self._ngram_index.get(gram, ()):
                    gram_hits[position] = gram_hits.get(position, 0) + 1
            # gram_hits inherits its insertion order from set iteration, so ties
            # must be broken by position to keep candidate order reproducible.
            positions = [
                position for position, _ in
                sorted(gram_hits.items(), key=lambda item: (-item[1], item[0]))[:1000]
            ]
            ranked = [
                item for item in self._candidate_from_positions(
                    positions, normalized, term_type, "level_5_fuzzy"
                )
                if item.lexical_score >= 0.55
            ]
        return ranked[:limit], applied_rules, decomposition

    @staticmethod
    def _context_score(concept, context):
        keywords = concept.get("context_keywords", [])
        negative = concept.get("negative_keywords", [])
        if not context:
            return 0.5, [], []
        hits = [word for word in keywords if word in context]
        negative_hits = [word for word in negative if word in context]
        score = 0.5 + min(0.4, len(hits) * 0.12) - min(0.5, len(negative_hits) * 0.2)
        return max(0.0, min(1.0, score)), hits, negative_hits

    def _index_learned_terms(self, learned_terms):
        """Index review outcomes by (term type, normalized term, active version)."""
        index = {}
        for item in learned_terms or []:
            if str(item.get("terminology_version") or "") != str(self.version):
                continue
            if item.get("decision") not in LEARNED_DECISIONS:
                continue
            term = item.get("normalized_term") or item.get("raw_term") or ""
            term_type = item.get("term_type") or "unknown"
            index[(term_type, normalize_term(term))] = item
        return index

    def _learned_mapping(self, raw_term, preprocessing, inferred_type, learned):
        """Build a map_term result from a human review outcome."""
        decision = learned.get("decision")
        concept_id = learned.get("concept_id")
        concept = None
        if decision != "human_rejected":
            if concept_id:
                concept = self._concept_by_id.get(concept_id)
                # 概念已下线、版本不符或类型改变时，旧结论失效，回到正常匹配。
                if not concept or concept.get("term_type") != inferred_type:
                    return None
        selected = None
        icd11 = {"selected": None, "candidates": [], "status": "not_applicable"}
        if concept:
            external_mappings = list(concept.get("external_mappings", []))
            primary_mapping = next(
                (item for item in external_mappings if item.get("preferred")),
                external_mappings[0] if external_mappings else {}
            )
            selected = {
                "local_concept_id": concept["local_concept_id"],
                "concept_id": concept["local_concept_id"],
                "preferred_name": concept["preferred_name"],
                "term_type": concept["term_type"],
                "definition": concept.get("definition", ""),
                "external_mappings": external_mappings,
                "external_codes_verified": bool(external_mappings) and all(
                    item.get("system") and item.get("code") and item.get("version")
                    for item in external_mappings
                ),
                "external_mapping_exact": any(
                    item.get("equivalence") == "equivalent"
                    for item in external_mappings
                ),
                "standard_system": primary_mapping.get("system", ""),
                "standard_code": primary_mapping.get("code", ""),
                "standard_version": primary_mapping.get(
                    "version", self.system_versions.get(primary_mapping.get("system", ""), "")
                ),
                "matched_term": raw_term,
                "matched_description": {
                    "term": raw_term,
                    "description_type": "human_reviewed",
                    "language": "",
                    "source": "terminology_learned",
                    "status": "active"
                },
                "match_method": "human_learned",
                "match_level": 0,
                "lexical_score": 1.0,
                "context_score": 1.0,
                "context_hits": [],
                "negative_context_hits": [],
                "icd11_match_verified": False,
                "icd11_match_score": 0.0,
                "confidence": 1.0
            }
            icd11 = self._lookup_icd11(raw_term, selected, inferred_type)
            self._attach_icd11(selected, icd11.get("selected"))
        return {
            "raw_term": raw_term,
            "normalized_term": preprocessing["normalized"],
            "match_key": normalize_term(preprocessing["normalized"]),
            "preprocessing": preprocessing,
            "term_type": inferred_type,
            "selected_concept": selected,
            "candidates": [],
            "confidence": 1.0,
            "decision": decision,
            "icd11_selected": icd11.get("selected"),
            "icd11_candidates": icd11.get("candidates", []),
            "icd11_lookup": {
                "source": icd11.get("source", "WHO ICD-API local"),
                "base_url": icd11.get("base_url", ""),
                "release_id": icd11.get("release_id", ""),
                "linearization": icd11.get("linearization", ""),
                "language": icd11.get("language", ""),
                "query": icd11.get("query", raw_term),
                "status": icd11.get("status", ""),
                "error": icd11.get("error", "")
            },
            "applied_rules": [],
            "decomposition": {
                "original": raw_term,
                "normalized": preprocessing["normalized"],
                "base_term": preprocessing["normalized"],
                "attributes": {}
            },
            "semantic_reranking": {
                "used": False,
                "constraint": "database_candidates_only",
                "reason": "human_reviewed_term"
            },
            "terminology_version": self.version,
            "learned_from": {
                "reviewer": learned.get("reviewer") or "",
                "comment": learned.get("comment_text") or "",
                "source_review_id": learned.get("source_review_id")
            }
        }

    def map_term(self, raw_term, context="", term_type=None):
        inferred_type = term_type or infer_term_type(raw_term, context)
        # 诊断抽取已经按 DIAGNOSIS_OCR_CORRECTIONS 纠过错，术语匹配也必须用同一
        # 套规则：否则「肥胖疙」「肥胖疳」会被当成不同术语各自排队，人工结论
        # 无法复用。只在疾病类上应用，避免把检验/症状里的同形字改坏。
        match_term = (
            apply_ocr_corrections(raw_term) if inferred_type == "disease" else raw_term
        )
        # Context keywords should see the corrected disease surface too;
        # otherwise "上吐吸道感染" cannot hit the "上呼吸道感染" concept's
        # context keyword even though the term itself was corrected.
        context_for_score = (
            apply_ocr_corrections(context) if inferred_type == "disease" else context
        )
        preprocessing = preprocess_medical_term(match_term)
        if match_term != raw_term:
            preprocessing["steps"].append("diagnosis_ocr_correction")
        learned = self.learned_terms.get(
            (inferred_type, normalize_term(preprocessing["normalized"]))
        )
        if learned:
            learned_result = self._learned_mapping(
                raw_term, preprocessing, inferred_type, learned
            )
            if learned_result:
                return learned_result
        candidates, applied_rules, decomposition = self.candidates(match_term, inferred_type, limit=10)
        evaluated = []
        for candidate in candidates:
            context_score, hits, negative_hits = self._context_score(candidate.concept, context_for_score)
            type_score = 1.0 if inferred_type == candidate.concept["term_type"] else 0.5
            external_mappings = list(candidate.concept.get("external_mappings", []))
            primary_mapping = next(
                (item for item in external_mappings if item.get("preferred")),
                external_mappings[0] if external_mappings else {}
            )
            confidence = (
                candidate.lexical_score * 0.65
                + context_score * 0.25
                + type_score * 0.10
            )
            evaluated.append({
                "local_concept_id": candidate.concept["local_concept_id"],
                # Compatibility alias; its value is now a local ID, never an external code.
                "concept_id": candidate.concept["local_concept_id"],
                "preferred_name": candidate.concept["preferred_name"],
                "term_type": candidate.concept["term_type"],
                "definition": candidate.concept.get("definition", ""),
                "external_mappings": external_mappings,
                "external_codes_verified": bool(external_mappings) and all(
                    item.get("system") and item.get("code") and item.get("version")
                    for item in external_mappings
                ),
                "external_mapping_exact": any(
                    item.get("equivalence") == "equivalent"
                    for item in external_mappings
                ),
                "standard_system": primary_mapping.get("system", ""),
                "standard_code": primary_mapping.get("code", ""),
                "standard_version": primary_mapping.get(
                    "version", self.system_versions.get(primary_mapping.get("system", ""), "")
                ),
                "matched_term": candidate.matched_description["term"],
                "matched_description": candidate.matched_description,
                "match_method": candidate.match_method,
                "match_level": int(candidate.match_method.split("_")[1]),
                "lexical_score": round(candidate.lexical_score, 4),
                "context_score": round(context_score, 4),
                "context_hits": hits,
                "negative_context_hits": negative_hits,
                "icd11_match_verified": False,
                "icd11_match_score": 0.0,
                "confidence": round(confidence, 4),
            })
        evaluated.sort(key=lambda item: item["confidence"], reverse=True)
        semantic_used = False
        semantic_reason = ""
        if self.semantic_reranker and evaluated and evaluated[0]["match_level"] >= 5:
            requested_order = self.semantic_reranker({
                "raw_term": raw_term,
                "context": context,
                "term_type": inferred_type,
                "decomposition": decomposition,
                "candidates": evaluated
            })
            allowed = {item["local_concept_id"]: item for item in evaluated}
            valid_order = [item for item in requested_order if item in allowed]
            if valid_order:
                evaluated = [allowed[item] for item in valid_order] + [
                    item for item in evaluated if item["local_concept_id"] not in valid_order
                ]
                semantic_used = True
            else:
                semantic_reason = "semantic reranker returned no valid database candidate"
        best = evaluated[0] if evaluated else None
        icd11 = self._lookup_icd11(raw_term, best, inferred_type)
        if best:
            self._attach_icd11(best, icd11.get("selected"))
            for candidate in evaluated[1:]:
                candidate_icd11 = self._lookup_icd11(
                    candidate.get("preferred_name", ""), candidate, inferred_type
                )
                self._attach_icd11(candidate, candidate_icd11.get("selected"))
        margin = best["confidence"] - evaluated[1]["confidence"] if len(evaluated) > 1 else (
            best["confidence"] if best else 0
        )
        fuzzy_only = bool(best and best["match_level"] >= 5)
        # 2026-10-29 business decision: ICD-11 is the sole external admission
        # criterion for disease/diagnosis terms. Non-disease terms keep the
        # existing external-code conditions.
        icd11_verified = bool(best and best.get("icd11_match_verified"))
        external_ok = False
        if best:
            if inferred_type == "disease":
                external_ok = icd11_verified
            else:
                external_ok = (
                    best["external_codes_verified"]
                    and best["external_mapping_exact"]
                )
        if (
            best and best["confidence"] >= 0.90 and margin >= 0.08
            and not fuzzy_only and external_ok
        ):
            decision = "auto_approved"
        elif best and best["confidence"] >= 0.72:
            decision = "needs_review"
        elif icd11.get("selected") and icd11["selected"].get("score", 0) >= 0.75:
            decision = "needs_review"
        else:
            decision = "unmapped"
        confidence = best["confidence"] if best else 0.0
        if not best and icd11.get("selected"):
            confidence = round(float(icd11["selected"].get("score", 0)) * 0.90, 4)
        return {
            "raw_term": raw_term,
            "normalized_term": preprocessing["normalized"],
            "match_key": normalize_term(preprocessing["normalized"]),
            "preprocessing": preprocessing,
            "term_type": inferred_type,
            "selected_concept": best if decision != "unmapped" else None,
            "candidates": evaluated,
            "confidence": confidence,
            "decision": decision,
            "icd11_selected": icd11.get("selected"),
            "icd11_candidates": icd11.get("candidates", []),
            "icd11_lookup": {
                "source": icd11.get("source", "WHO ICD-API local"),
                "base_url": icd11.get("base_url", ""),
                "release_id": icd11.get("release_id", ""),
                "linearization": icd11.get("linearization", ""),
                "language": icd11.get("language", ""),
                "query": icd11.get("query", raw_term),
                "status": icd11.get("status", ""),
                "error": icd11.get("error", ""),
            },
            "applied_rules": applied_rules,
            "decomposition": decomposition,
            "semantic_reranking": {
                "used": semantic_used,
                "constraint": "database_candidates_only",
                "reason": semantic_reason
            },
            "terminology_version": self.version,
        }

    @staticmethod
    def _score(value):
        try:
            return float(value or 0)
        except (TypeError, ValueError):
            return 0.0

    def _lookup_icd11(self, raw_term, best, inferred_type):
        if inferred_type != "disease" or not self.icd_client:
            return {"selected": None, "candidates": [], "status": "not_disease"}
        result = self.icd_client.search_diagnosis(raw_term, limit=5)
        selected = result.get("selected") or {}
        selected_score = self._score(selected.get("score"))
        if selected.get("code") and selected_score >= ICD11_MATCH_MIN_SCORE:
            return result
        if not best:
            return result
        # A synonym may be a weak ICD-11 hit while the matched local concept
        # name is an exact hit. Search that name and keep the better result.
        preferred_name = best.get("preferred_name", "")
        if preferred_name and normalize_term(preferred_name) != normalize_term(raw_term):
            fallback = self.icd_client.search_diagnosis(preferred_name, limit=5)
            fallback_selected = fallback.get("selected") or {}
            fallback_score = self._score(fallback_selected.get("score"))
            if (
                fallback_selected.get("code")
                and fallback_score > selected_score
            ):
                return fallback
        return result

    def _attach_icd11(self, candidate, icd11_selected):
        if not candidate or not icd11_selected:
            return
        score = self._score(icd11_selected.get("score"))
        candidate["icd11_code"] = icd11_selected.get("code", "")
        candidate["icd11_title"] = icd11_selected.get("title", "")
        candidate["icd11_uri"] = icd11_selected.get("linearization_uri", "")
        candidate["icd11_foundation_uri"] = icd11_selected.get("foundation_uri", "")
        candidate["icd11_score"] = round(score, 6)
        candidate["icd11_match_score"] = round(score, 6)
        query_keys = {
            normalize_term(candidate.get("matched_term", "")),
            normalize_term(candidate.get("preferred_name", "")),
        }
        labels = [icd11_selected.get("title", "")]
        labels.extend(
            item.get("label", "")
            for item in icd11_selected.get("matching_terms", []) or []
        )
        exact_label = any(
            label and normalize_term(label) in query_keys for label in labels
        )
        candidate["icd11_match_verified"] = bool(
            candidate["icd11_code"]
            and (score >= ICD11_MATCH_MIN_SCORE or exact_label)
        )
        existing = {
            (item.get("system"), item.get("code"), item.get("version"))
            for item in candidate.get("external_mappings", [])
        }
        mapping = {
            "system": "ICD-11-MMS",
            "code": icd11_selected.get("code", ""),
            "version": self.system_versions.get("ICD-11-MMS", "2026-01"),
            "equivalence": "candidate",
            "preferred": False,
            "uri": icd11_selected.get("linearization_uri", ""),
            "title": icd11_selected.get("title", ""),
            "source": "WHO ICD-API local",
            "score": icd11_selected.get("score", 0),
        }
        key = (mapping["system"], mapping["code"], mapping["version"])
        if mapping["code"] and key not in existing:
            candidate.setdefault("external_mappings", []).append(mapping)

    def normalize_extraction(self, raw, include_lab_results=True):
        normalized = []
        seen = set()
        for diagnosis in raw.get("diagnoses", []) or []:
            content = diagnosis.get("content", "") if isinstance(diagnosis, dict) else str(diagnosis)
            for term in split_terms(content):
                if not is_clean_term_candidate(term, "disease"):
                    continue
                result = self.map_term(term, context=content, term_type="disease")
                if result["decision"] == "unmapped" and not is_plausible_unmapped_term(
                    term, "disease"
                ):
                    continue
                marker = ("disease", result["match_key"])
                if marker in seen:
                    continue
                seen.add(marker)
                result["source_field"] = "diagnoses"
                normalized.append(result)
        for symptom in raw.get("symptoms", []) or []:
            if symptom and symptom != "未提及":
                term = clean_term_candidate(symptom)
                if not is_clean_term_candidate(term, "symptom"):
                    continue
                result = self.map_term(term, context=str(symptom), term_type="symptom")
                if result["decision"] == "unmapped" and not is_plausible_unmapped_term(
                    term, "symptom"
                ):
                    continue
                marker = ("symptom", result["match_key"])
                if marker in seen:
                    continue
                seen.add(marker)
                result["source_field"] = "symptoms"
                normalized.append(result)
        if include_lab_results:
            for lab in raw.get("lab_results", []) or []:
                name = lab.get("name", "") if isinstance(lab, dict) else str(lab)
                if name:
                    term = clean_term_candidate(name)
                    if not is_clean_term_candidate(term, "laboratory"):
                        continue
                    result = self.map_term(
                        term, context=json.dumps(lab, ensure_ascii=False), term_type="laboratory"
                    )
                    if result["decision"] == "unmapped" and not is_plausible_unmapped_term(
                        term, "laboratory"
                    ):
                        continue
                    marker = ("laboratory", result["match_key"])
                    if marker in seen:
                        continue
                    seen.add(marker)
                    result["source_field"] = "lab_results"
                    normalized.append(result)
        return normalized


def split_terms(content):
    content = str(content or "").strip()
    content = re.sub(r"^\s*\d+[.、)]\s*", "", content)
    parts = re.split(r"[;；\n]|(?=\s+\d+[.、)])", content)
    return [part.strip(" ,，。") for part in parts if part.strip(" ,，。")]


def clean_term_candidate(value):
    term = preprocess_medical_term(value)["normalized"].strip()
    # Term fragments often arrive as "病名 。 处理：..." or "4 鼻窦炎".
    # Cut at a sentence end and drop leading list numbers before matching.
    term = re.split(r"[。]", term, maxsplit=1)[0]
    term = re.sub(r"^\s*\d{1,3}\s+", "", term)
    # OCR often leaves a stray Latin letter or bracket before the disease
    # name ("l高血压", "@)心源性高血压", "g@)内分泌疾病").
    term = re.sub(r"^[A-Za-z@()（）「」『』“”'.\s]+(?=[一-鿿])", "", term)
    numbering = r"^(?:\s*(?:\d{1,3}|[一二三四五六七八九十]+)\s*[.．、:：)）]\s*)+"
    previous = None
    while previous != term:
        previous = term
        term = re.sub(numbering, "", term)
    term = re.sub(
        r"^(?:(?:入院|出院|初步|修正|主要)?诊断(?:为)?\s*[:：]?\s*)",
        "",
        term
    )
    # A field separator usually ends the disease name; treatment/lab prose
    # follows after it.
    term = re.split(r"[:：]", term, maxsplit=1)[0]
    # Strip a trailing action/role word that often follows the disease name.
    term = re.sub(r"(?:主治|补充|上级|转入诊疗计划|处理|住)\s*$", "", term)
    term = re.sub(r"^为\s*\d+\s*[,，:：]?\s*", "", term)
    # Signature blocks and admission headers are common OCR tails.
    term = re.split(
        r"(?:主治医师|上级医师|医师签名|医师简名|医师|签名日期|签名|入院记录)",
        term,
        maxsplit=1,
    )[0]
    term = term.split("*", 1)[0]
    # Trailing Latin/OCR debris after a Chinese disease name, e.g.
    # "高血压 1 级 2 FA ok..." or "高血压肾损害 samme ad".
    term = re.sub(r"\s+[A-Za-z0-9@#$%^&*_=+|\\/<>{}\[\].'\"-]{2,}.*$", "", term)
    term = re.sub(r"\s+\d{1,2}\s*$", "", term)
    # An unmatched opening bracket means the OCR fragment was cut mid-way;
    # keep the disease name before it. Balanced brackets are retained.
    for left, right in (
        ("(", ")"), ("（", "）"), ("〔", "〕"), ("[", "]"), ("【", "】"),
        ("《", "》"), ("〈", "〉"), ("「", "」"), ("『", "』"),
    ):
        if term.count(left) > term.count(right):
            term = term.split(left, 1)[0]
        elif term.count(right) > term.count(left):
            term = term.split(right, 1)[0]
    return term.strip(" \t\r\n,，。；;：、.?？′″")


def is_clean_term_candidate(value, term_type="disease"):
    term = clean_term_candidate(value)
    if not term:
        return False
    maximum = {"disease": 40, "symptom": 30, "laboratory": 40}.get(term_type, 50)
    if len(term) > maximum:
        return False
    if "\ufffd" in term or term.count("?") >= 2:
        return False
    # Bare lab/panel words are not disease concepts.
    if term_type == "disease" and term in {
        "\u809d\u529f\u80fd", "\u80be\u529f\u80fd", "\u7535\u89e3\u8d28", "\u80f0\u5c9b\u7d20", "\u8840\u8102", "\u8840\u7cd6",
        "\u75c5\u6bd2", "\u7ef4\u751f\u7d20",
    }:
        return False
    # Enumeration fragments are usually lab panels or multiple diagnoses;
    # the report layer splits disease names separately.
    if "\u3001" in term:
        return False
    if any(phrase in term for phrase in NON_TERM_PHRASES):
        return False
    if len(re.findall(r"[,，。；;:：]", term)) > 2:
        return False
    if re.search(r"\b(?:20\d{2}|BMI|kg/m2)\b", term, re.I):
        return False
    return bool(re.search(r"[\u4e00-\u9fffA-Za-z]", term))


def is_plausible_unmapped_term(value, term_type="disease"):
    term = clean_term_candidate(value)
    if not is_clean_term_candidate(term, term_type):
        return False
    if re.fullmatch(r"[A-Z][A-Z0-9+\-/]{1,11}", term):
        return True
    markers = UNMAPPED_MARKERS
    return any(marker in term for marker in markers.get(term_type, ()))


# Override the legacy splitter above with numbering-aware, Unicode-safe behavior.
def split_terms(content):
    content = str(content or "").strip()
    parts = re.split(
        r"[;；\n]+|(?=(?:^|\s)(?:\d{1,3}|[一二三四五六七八九十]+)[.．、)）]\s*)",
        content
    )
    cleaned = [clean_term_candidate(part) for part in parts]
    return [term for term in cleaned if term]


def term_ngrams(value, size=2):
    value = normalize_term(value)
    if len(value) <= size:
        return {value} if value else set()
    return {value[index:index + size] for index in range(len(value) - size + 1)}


_SURFACE_PREFERRED_INDEX = {}


def preferred_name_for_surface(value, term_type="disease"):
    """Resolve an alias/surface form to the local concept's preferred name.

    The report layer uses this when a diagnosis name was dropped from
    ``normalized_terms`` but still exists in the concept library. Querying
    ICD-11 with the preferred name (for example ``肥胖`` -> ``肥胖症``) is
    more reliable than querying the raw fragment.
    """
    if term_type not in _SURFACE_PREFERRED_INDEX:
        service = TerminologyService(icd_client=False)
        index = {}
        for concept in service.concepts:
            if concept.get("term_type") != term_type:
                continue
            preferred = str(concept.get("preferred_name") or "")
            if not preferred:
                continue
            for description in service.concept_descriptions(concept):
                key = normalize_term(description.get("term", ""))
                if key:
                    index.setdefault(key, preferred)
        _SURFACE_PREFERRED_INDEX[term_type] = index
    return _SURFACE_PREFERRED_INDEX[term_type].get(normalize_term(value))
