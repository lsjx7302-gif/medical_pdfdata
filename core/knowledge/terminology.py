import json
import re
import unicodedata
from dataclasses import dataclass
from difflib import SequenceMatcher
from pathlib import Path

from core.knowledge.icd_api import ICDAPIClient


# The terminology library is source data the code depends on, not pipeline
# output, so it lives outside data/ alongside the other reference material.
DEFAULT_KB_PATH = Path(__file__).resolve().parent.parent.parent / "assets" / "terminology" / "concepts.json"
DEFAULT_V1_CATALOG_PATH = (
    Path(__file__).resolve().parent.parent.parent / "assets" / "terminology" / "catalog_v1_priority.json"
)
DEFAULT_V1_UNIT_PATH = (
    Path(__file__).resolve().parent.parent.parent / "assets" / "terminology" / "catalog_v1_units.json"
)

PROTECTED_QUALIFIERS = (
    "左", "右", "急性", "慢性", "原发性", "继发性", "有", "无",
    "血清", "血浆", "全血", "空腹", "餐后", "定性", "定量",
    "疑似", "确诊", "排除", "术前", "术后", "上升", "下降"
)

ATTRIBUTE_GROUPS = {
    "laterality": ("左侧", "右侧", "左", "右"),
    "course": ("急性", "慢性"),
    "etiology": ("原发性", "继发性"),
    "assertion": ("疑似", "确诊", "排除", "有", "无"),
    "specimen": ("血清", "血浆", "全血"),
    "fasting_state": ("空腹", "餐后"),
    "measurement_method": ("定性", "定量"),
    "procedure_timing": ("术前", "术后"),
    "trend": ("上升", "下降"),
}

NON_TERM_PHRASES = (
    "治疗经过", "诊疗经过", "医嘱", "建议", "转科目的", "转科计划",
    "目前情况", "病程记录", "知情同意", "医生签名", "医师签名",
    "给予", "进一步治疗", "出院指导", "注意事项"
)

V1_COVERAGE_TARGETS = {
    "disease": (50, 100),
    "laboratory": (100, 300),
    "symptom": (50, 100),
    "vital_sign": (4, None),
    "unit": (20, 50),
}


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
    rules = [
        ("laboratory", ("检验", "检查", "化验", "血清", "血浆", "尿", "浓度", "计数", "阳性", "阴性")),
        ("symptom", ("主诉", "症状", "疼痛", "乏力", "头晕", "咳嗽", "发热", "恶心")),
        ("disease", ("诊断", "疾病", "病史", "考虑", "高血压", "糖尿病", "冠心病")),
        ("procedure", ("手术", "术式", "治疗", "切除", "介入")),
        ("medication", ("用药", "药物", "片", "胶囊", "注射液")),
    ]
    scores = {kind: sum(1 for word in words if word in text) for kind, words in rules}
    best = max(scores, key=scores.get)
    return best if scores[best] else "unknown"


@dataclass(frozen=True)
class Candidate:
    concept: dict
    lexical_score: float
    matched_description: dict
    match_method: str


class TerminologyService:
    """Versioned terminology mapper with explainable scoring and review decisions."""

    def __init__(
        self, knowledge_base=None, knowledge_base_path=DEFAULT_KB_PATH,
        semantic_reranker=None, catalog_paths=None, icd_client=None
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

    def map_term(self, raw_term, context="", term_type=None):
        preprocessing = preprocess_medical_term(raw_term)
        inferred_type = term_type or infer_term_type(raw_term, context)
        candidates, applied_rules, decomposition = self.candidates(raw_term, inferred_type, limit=10)
        evaluated = []
        for candidate in candidates:
            context_score, hits, negative_hits = self._context_score(candidate.concept, context)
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
        if (
            best and best["confidence"] >= 0.90 and margin >= 0.08
            and not fuzzy_only and best["external_codes_verified"]
            and best["external_mapping_exact"]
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
            "match_key": normalize_term(raw_term),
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

    def _lookup_icd11(self, raw_term, best, inferred_type):
        if inferred_type != "disease" or not self.icd_client:
            return {"selected": None, "candidates": [], "status": "not_disease"}
        result = self.icd_client.search_diagnosis(raw_term, limit=5)
        if result.get("selected") or not best:
            return result
        preferred_name = best.get("preferred_name", "")
        if preferred_name and normalize_term(preferred_name) != normalize_term(raw_term):
            fallback = self.icd_client.search_diagnosis(preferred_name, limit=5)
            if fallback.get("selected"):
                return fallback
        return result

    def _attach_icd11(self, candidate, icd11_selected):
        if not candidate or not icd11_selected:
            return
        candidate["icd11_code"] = icd11_selected.get("code", "")
        candidate["icd11_title"] = icd11_selected.get("title", "")
        candidate["icd11_uri"] = icd11_selected.get("linearization_uri", "")
        candidate["icd11_foundation_uri"] = icd11_selected.get("foundation_uri", "")
        candidate["icd11_score"] = icd11_selected.get("score", 0)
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

    def normalize_extraction(self, raw):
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
    return term.strip(" \t\r\n,，。；;:：、()（）[]【】")


def is_clean_term_candidate(value, term_type="disease"):
    term = clean_term_candidate(value)
    if not term:
        return False
    maximum = {"disease": 40, "symptom": 30, "laboratory": 40}.get(term_type, 50)
    if len(term) > maximum:
        return False
    if "\ufffd" in term or term.count("?") >= 2:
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
    markers = {
        "disease": (
            "病", "炎", "症", "癌", "瘤", "感染", "梗死", "衰竭", "不全",
            "异常", "缺乏", "损伤", "中毒", "综合征", "高血压", "糖尿病",
            "肥胖", "贫血", "哮喘", "癫痫", "房颤", "早搏"
        ),
        "symptom": (
            "痛", "热", "咳", "喘", "晕", "乏力", "恶心", "呕吐", "水肿",
            "麻木", "困难", "不适", "出血", "心悸"
        ),
        "laboratory": (
            "计数", "蛋白", "酶", "糖", "肌酐", "尿素", "胆固醇", "甘油三酯",
            "细胞", "抗体", "抗原", "因子", "离子", "浓度", "活性"
        )
    }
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
