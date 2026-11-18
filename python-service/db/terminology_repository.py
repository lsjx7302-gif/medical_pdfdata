import json

from core.knowledge.terminology import (
    TerminologyService,
    clean_term_candidate,
    is_clean_term_candidate,
    is_plausible_unmapped_term,
    normalize_term,
)


class TerminologyRepositoryMixin:
    def sync_terminology(self, service):
        self.cursor.execute(
            """INSERT INTO terminology_version (version_id, system_versions, status)
               VALUES (%s, %s, 'active')
               ON DUPLICATE KEY UPDATE system_versions=VALUES(system_versions), status='active'""",
            (service.version, json.dumps(service.system_versions, ensure_ascii=False))
        )
        for concept in service.concepts:
            self.cursor.execute(
                """INSERT INTO terminology_concept
                   (concept_id, term_type, preferred_name, definition_text, terminology_version)
                   VALUES (%s, %s, %s, %s, %s)
                   ON DUPLICATE KEY UPDATE
                     term_type=VALUES(term_type), preferred_name=VALUES(preferred_name),
                     definition_text=VALUES(definition_text),
                     terminology_version=VALUES(terminology_version), active=1""",
                (
                    concept["local_concept_id"], concept["term_type"], concept["preferred_name"],
                    concept.get("definition", ""),
                    service.version
                )
            )
            for code in concept.get("external_mappings", []):
                self.cursor.execute(
                    """INSERT INTO terminology_concept_code
                       (concept_id, terminology_version, code_system, code_value,
                        code_version, equivalence, preferred)
                       VALUES (%s, %s, %s, %s, %s, %s, %s)
                       ON DUPLICATE KEY UPDATE
                         equivalence=VALUES(equivalence), preferred=VALUES(preferred)""",
                    (
                        concept["local_concept_id"], service.version,
                        code["system"], code["code"],
                        code.get("version", service.system_versions.get(code["system"], "")),
                        code.get("equivalence", "related"), int(bool(code.get("preferred")))
                    )
                )
            for description in service.concept_descriptions(concept):
                self.cursor.execute(
                    """INSERT INTO terminology_description
                       (description_id, concept_id, terminology_version, term_text,
                        normalized_term, description_type, language_code, source_name, status)
                       VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                       ON DUPLICATE KEY UPDATE
                         concept_id=VALUES(concept_id), term_text=VALUES(term_text),
                         normalized_term=VALUES(normalized_term),
                         description_type=VALUES(description_type),
                         language_code=VALUES(language_code), source_name=VALUES(source_name),
                         status=VALUES(status)""",
                    (
                        description["description_id"], concept["local_concept_id"], service.version,
                        description["term"], normalize_term(description["term"]),
                        description.get("description_type", "synonym"),
                        description.get("language", "zh-CN"),
                        description.get("source", "local"),
                        description.get("status", "active")
                    )
                )
        for rule in service.rules:
            self.cursor.execute(
                """INSERT INTO terminology_rule
                   (rule_id, term_type, pattern_text, replacement_text, terminology_version)
                   VALUES (%s, %s, %s, %s, %s)
                   ON DUPLICATE KEY UPDATE
                     term_type=VALUES(term_type), pattern_text=VALUES(pattern_text),
                     replacement_text=VALUES(replacement_text),
                     terminology_version=VALUES(terminology_version), active=1""",
                (
                    rule["id"], rule.get("term_type"), rule["pattern"],
                    rule.get("replacement", ""), service.version
                )
            )
        self.conn.commit()

    def insert_terminology_mappings(self, patient_id, mappings):
        seen = set()
        for mapping in mappings or []:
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
            selected = mapping.get("selected_concept") or {}
            icd11 = mapping.get("icd11_selected") or {}
            evidence = {
                "candidates": mapping.get("candidates", []),
                "applied_rules": mapping.get("applied_rules", []),
                "icd11_selected": mapping.get("icd11_selected"),
                "icd11_candidates": mapping.get("icd11_candidates", []),
                "icd11_lookup": mapping.get("icd11_lookup", {}),
                "icd11_match_verified": selected.get("icd11_match_verified"),
                "icd11_match_score": selected.get("icd11_match_score"),
                "learned_from": mapping.get("learned_from"),
            }

            self.cursor.execute(
                """SELECT mapping_id, decision FROM terminology_mapping
                   WHERE patient_id=%s AND term_type=%s AND normalized_term=%s
                     AND terminology_version=%s
                   ORDER BY mapping_id DESC LIMIT 1""",
                (
                    patient_id, term_type, normalized_term,
                    mapping.get("terminology_version", "")
                )
            )
            existing_mapping = self.cursor.fetchone()
            if existing_mapping:
                mapping_id, existing_decision = existing_mapping
                # A rerun after the concept library grows can upgrade an old
                # needs_review/unmapped row to auto_approved. Refresh that row
                # and close its stale pending review; never overwrite a human
                # decision.
                if (
                    not str(existing_decision or "").startswith("human_")
                    and decision == "auto_approved"
                    and existing_decision != "auto_approved"
                ):
                    self.update_terminology_mapping_result(
                        mapping_id, mapping, raw_term, evidence
                    )
                    self.supersede_pending_reviews_for_mapping(
                        mapping_id, "重跑后该术语已满足自动通过条件"
                    )
                elif term_type == "disease" and icd11.get("code"):
                    self.update_terminology_mapping_icd11(mapping_id, mapping)
                if term_type == "disease" and icd11.get("code"):
                    self.insert_diagnosis_code_mapping(
                        patient_id, mapping, mapping_id
                    )
                continue

            self.cursor.execute(
                """INSERT INTO terminology_mapping
                   (patient_id, source_field, raw_term, normalized_term, term_type,
                    concept_id, confidence, decision, match_evidence, terminology_version,
                    icd11_code, icd11_title, icd11_uri, icd11_release_id)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
                (
                    patient_id, mapping.get("source_field"), raw_term,
                    normalized_term, term_type,
                    selected.get("local_concept_id") or selected.get("concept_id"),
                    mapping.get("confidence", 0),
                    decision,
                    json.dumps(evidence, ensure_ascii=False),
                    mapping.get("terminology_version", ""),
                    icd11.get("code"),
                    icd11.get("title"),
                    icd11.get("linearization_uri"),
                    (mapping.get("icd11_lookup") or {}).get("release_id", ""),
                )
            )
            mapping_id = self.cursor.lastrowid
            if term_type == "disease" and icd11.get("code"):
                self.insert_diagnosis_code_mapping(patient_id, mapping, mapping_id)
            if decision in ("needs_review", "unmapped"):
                self.cursor.execute(
                    "INSERT INTO terminology_review (mapping_id, status) VALUES (%s, 'pending')",
                    (mapping_id,)
                )
        self.supersede_stale_terminology_reviews(patient_id, seen)

    def supersede_stale_terminology_reviews(self, patient_id, current_keys):
        """Close pending reviews the latest run no longer produces.

        terminology_mapping is append-only for traceability, so a rerun after a
        normalization fix would otherwise leave the old term's review in the
        queue forever. ``current_keys`` are the (term type, normalized term,
        version) triples from this run; anything else is marked superseded
        instead of deleted.
        """
        self.cursor.execute(
            """SELECT r.review_id, m.term_type, m.normalized_term,
                      m.terminology_version
               FROM terminology_review r
               JOIN terminology_mapping m ON m.mapping_id=r.mapping_id
               WHERE m.patient_id=%s AND r.status='pending'""",
            (patient_id,)
        )
        stale = [
            review_id
            for review_id, term_type, normalized_term, version in self.cursor.fetchall()
            if (term_type, normalize_term(normalized_term), version) not in current_keys
        ]
        if not stale:
            return
        placeholders = ",".join(["%s"] * len(stale))
        self.cursor.execute(
            f"""UPDATE terminology_review
                SET status='superseded', reviewer='system',
                    comment_text='重跑后该术语不再由当前抽取结果产生或归一化结果已变化',
                    reviewed_at=NOW()
                WHERE review_id IN ({placeholders})""",
            tuple(stale)
        )

    def update_terminology_mapping_result(
        self, mapping_id, mapping, raw_term, evidence
    ):
        """Refresh an existing mapping after a rerun upgrades its decision.

        ``terminology_mapping`` keeps one row per patient/term/version. When a
        concept-library update makes the same term auto-approvable, updating
        that row is preferable to appending a second row for the same key.
        Human decisions are never overwritten by the caller.
        """
        selected = mapping.get("selected_concept") or {}
        icd11 = mapping.get("icd11_selected") or {}
        self.cursor.execute(
            """UPDATE terminology_mapping
               SET source_field=%s, raw_term=%s, concept_id=%s,
                   confidence=%s, decision=%s, match_evidence=%s,
                   icd11_code=%s, icd11_title=%s, icd11_uri=%s,
                   icd11_release_id=%s
               WHERE mapping_id=%s""",
            (
                mapping.get("source_field"),
                raw_term,
                selected.get("local_concept_id") or selected.get("concept_id"),
                mapping.get("confidence", 0),
                mapping.get("decision", "unmapped"),
                json.dumps(evidence, ensure_ascii=False),
                icd11.get("code"),
                icd11.get("title"),
                icd11.get("linearization_uri"),
                (mapping.get("icd11_lookup") or {}).get("release_id", ""),
                mapping_id,
            )
        )

    def supersede_pending_reviews_for_mapping(self, mapping_id, comment):
        if not mapping_id:
            return
        self.cursor.execute(
            """UPDATE terminology_review
               SET status='superseded', reviewer='system',
                   comment_text=%s, reviewed_at=NOW()
               WHERE mapping_id=%s AND status='pending'""",
            (comment, mapping_id)
        )

    def update_terminology_mapping_icd11(self, mapping_id, mapping):
        icd11 = mapping.get("icd11_selected") or {}
        if not mapping_id or not icd11.get("code"):
            return
        selected = mapping.get("selected_concept") or {}
        evidence = {
            "candidates": mapping.get("candidates", []),
            "applied_rules": mapping.get("applied_rules", []),
            "icd11_selected": mapping.get("icd11_selected"),
            "icd11_candidates": mapping.get("icd11_candidates", []),
            "icd11_lookup": mapping.get("icd11_lookup", {}),
            "icd11_match_verified": selected.get("icd11_match_verified"),
            "icd11_match_score": selected.get("icd11_match_score"),
            "learned_from": mapping.get("learned_from"),
        }
        self.cursor.execute(
            """UPDATE terminology_mapping
               SET icd11_code=%s, icd11_title=%s, icd11_uri=%s,
                   icd11_release_id=%s, match_evidence=%s
               WHERE mapping_id=%s""",
            (
                icd11.get("code"),
                icd11.get("title"),
                icd11.get("linearization_uri"),
                (mapping.get("icd11_lookup") or {}).get("release_id", ""),
                json.dumps(evidence, ensure_ascii=False),
                mapping_id,
            )
        )

    def insert_diagnosis_code_mapping(self, patient_id, mapping, mapping_id=None):
        raw_term = clean_term_candidate(mapping.get("raw_term", ""))
        if not raw_term:
            return
        selected = mapping.get("selected_concept") or {}
        icd11 = mapping.get("icd11_selected") or {}
        lookup = mapping.get("icd11_lookup") or {}
        evidence = {
            "terminology_mapping_id": mapping_id,
            "selected_concept": selected,
            "icd11_selected": icd11,
            "icd11_candidates": mapping.get("icd11_candidates", []),
            "icd11_lookup": lookup,
        }
        self.cursor.execute(
            """SELECT code_mapping_id FROM diagnosis_code_mapping
               WHERE patient_id=%s AND normalized_diagnosis=%s
                 AND icd11_code=%s AND icd11_release_id=%s
               LIMIT 1""",
            (
                patient_id,
                mapping.get("normalized_term") or raw_term,
                icd11.get("code", ""),
                lookup.get("release_id", ""),
            )
        )
        if self.cursor.fetchone():
            return
        self.cursor.execute(
            """INSERT INTO diagnosis_code_mapping
               (patient_id, source_field, raw_diagnosis, normalized_diagnosis,
                local_concept_id, icd11_code, icd11_title, icd11_uri,
                icd11_foundation_uri, icd11_release_id, icd11_linearization,
                icd11_match_score, confidence, decision, evidence_json,
                terminology_version)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
            (
                patient_id,
                mapping.get("source_field"),
                raw_term,
                mapping.get("normalized_term") or raw_term,
                selected.get("local_concept_id") or selected.get("concept_id"),
                icd11.get("code"),
                icd11.get("title"),
                icd11.get("linearization_uri"),
                icd11.get("foundation_uri"),
                lookup.get("release_id", ""),
                lookup.get("linearization", ""),
                icd11.get("score"),
                mapping.get("confidence", 0),
                mapping.get("decision", "unmapped"),
                json.dumps(evidence, ensure_ascii=False),
                mapping.get("terminology_version", ""),
            )
        )

    def cleanup_pending_terminology_reviews(self, patient_id):
        self.cursor.execute(
            """SELECT r.review_id, m.raw_term, m.normalized_term, m.term_type,
                      m.decision, m.terminology_version
               FROM terminology_review r
               JOIN terminology_mapping m ON m.mapping_id=r.mapping_id
               WHERE m.patient_id=%s AND r.status='pending'
               ORDER BY r.review_id""",
            (patient_id,)
        )
        seen = set()
        delete_ids = []
        for review_id, raw_term, normalized_term, term_type, decision, version in self.cursor.fetchall():
            cleaned = clean_term_candidate(raw_term)
            marker = (term_type, normalize_term(cleaned), version)
            invalid = not is_clean_term_candidate(cleaned, term_type)
            if decision == "unmapped":
                invalid = invalid or not is_plausible_unmapped_term(cleaned, term_type)
            if invalid or marker in seen:
                delete_ids.append(review_id)
            else:
                seen.add(marker)
        if delete_ids:
            placeholders = ",".join(["%s"] * len(delete_ids))
            self.cursor.execute(
                f"DELETE FROM terminology_review WHERE review_id IN ({placeholders})",
                tuple(delete_ids)
            )

    def list_pending_terminology_reviews(self, limit=100):
        self.cursor.execute(
            """SELECT r.review_id, r.mapping_id, m.patient_id, m.raw_term,
                      m.term_type, m.confidence, m.match_evidence, m.terminology_version
               FROM terminology_review r
               JOIN terminology_mapping m ON m.mapping_id=r.mapping_id
               WHERE r.status='pending'
               ORDER BY m.confidence DESC, r.created_at
               LIMIT %s""",
            (int(limit),)
        )
        return self.cursor.fetchall()

    def review_terminology_mapping(
        self, review_id, reviewer, status, selected_concept_id=None, comment=""
    ):
        if status not in ("approved", "rejected", "corrected"):
            raise ValueError("status must be approved, rejected, or corrected")
        if status == "rejected" and selected_concept_id:
            raise ValueError("rejected review must not select a concept")
        if status == "corrected" and not selected_concept_id:
            raise ValueError("corrected review requires selected_concept_id")
        self.cursor.execute(
            """SELECT r.mapping_id, m.terminology_version, m.term_type,
                      m.normalized_term, m.raw_term, m.concept_id
               FROM terminology_review r
               JOIN terminology_mapping m ON m.mapping_id=r.mapping_id
               WHERE r.review_id=%s AND r.status='pending'""",
            (review_id,)
        )
        row = self.cursor.fetchone()
        if not row:
            raise ValueError("pending review not found")
        (
            mapping_id, terminology_version, term_type,
            normalized_term, raw_term, current_concept_id
        ) = row
        if selected_concept_id:
            self.cursor.execute(
                """SELECT concept_id FROM terminology_concept
                   WHERE concept_id=%s AND terminology_version=%s AND active=1""",
                (selected_concept_id, terminology_version)
            )
            if not self.cursor.fetchone():
                raise ValueError("active terminology concept not found")
        self.cursor.execute(
            """UPDATE terminology_review
               SET status=%s, reviewer=%s, selected_concept_id=%s,
                   selected_terminology_version=%s, comment_text=%s, reviewed_at=NOW()
               WHERE review_id=%s""",
            (
                status, reviewer, selected_concept_id, terminology_version,
                comment, review_id
            )
        )
        decision = "human_approved" if status == "approved" else (
            "human_corrected" if status == "corrected" else "human_rejected"
        )
        self.cursor.execute(
            """UPDATE terminology_mapping
               SET concept_id=COALESCE(%s, concept_id), decision=%s
               WHERE mapping_id=%s""",
            (selected_concept_id, decision, mapping_id)
        )
        # 审核结论同时沉淀为全局知识：下一次同一术语出现时直接复用，
        # 不再为它创建 pending 审核。rejected 行保留拒绝事实，但不带概念。
        learned_concept_id = None if status == "rejected" else (
            selected_concept_id or current_concept_id
        )
        learned_term = normalized_term or raw_term
        term_type = term_type or "unknown"
        self.cursor.execute(
            """INSERT INTO terminology_learned
               (raw_term, normalized_term, match_key, term_type, concept_id,
                decision, terminology_version, reviewer, source_review_id,
                source_mapping_id, comment_text)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
               ON DUPLICATE KEY UPDATE
                   raw_term=VALUES(raw_term),
                   normalized_term=VALUES(normalized_term),
                   concept_id=VALUES(concept_id),
                   decision=VALUES(decision),
                   reviewer=VALUES(reviewer),
                   source_review_id=VALUES(source_review_id),
                   source_mapping_id=VALUES(source_mapping_id),
                   comment_text=VALUES(comment_text),
                   updated_at=CURRENT_TIMESTAMP""",
            (
                raw_term, learned_term, normalize_term(learned_term), term_type,
                learned_concept_id, decision, terminology_version, reviewer,
                review_id, mapping_id, comment,
            )
        )
        self.conn.commit()

    def list_learned_terminology(self):
        """Return all persisted review outcomes, newest last."""
        self.cursor.execute(
            """SELECT raw_term, normalized_term, match_key, term_type, concept_id,
                      decision, terminology_version, reviewer, source_review_id,
                      source_mapping_id, comment_text
               FROM terminology_learned
               ORDER BY learned_id"""
        )
        keys = (
            "raw_term", "normalized_term", "match_key", "term_type", "concept_id",
            "decision", "terminology_version", "reviewer", "source_review_id",
            "source_mapping_id", "comment_text",
        )
        return [dict(zip(keys, row)) for row in self.cursor.fetchall()]

    def list_pending_terminology_rows(self):
        """Return every pending review row with the evidence used to queue it."""
        self.cursor.execute(
            """SELECT r.review_id, m.patient_id, m.source_field, m.raw_term,
                      m.normalized_term, m.term_type, m.confidence, m.decision,
                      m.concept_id, m.match_evidence
               FROM terminology_review r
               JOIN terminology_mapping m ON m.mapping_id=r.mapping_id
               WHERE r.status='pending'
               ORDER BY m.term_type, m.normalized_term, m.patient_id"""
        )
        keys = (
            "review_id", "patient_id", "source_field", "raw_term",
            "normalized_term", "term_type", "confidence", "decision",
            "concept_id", "match_evidence",
        )
        return [dict(zip(keys, row)) for row in self.cursor.fetchall()]

    def count_terminology_mapping_decisions(self):
        """Count mappings that are either auto-approved or still have a review.

        Historical rows stay for traceability but must not inflate the current
        auto-approval / review shares. Rows whose pending review was deleted as
        an invalid/duplicate term are also excluded: no decision is waiting.
        """
        self.cursor.execute(
            """SELECT m.decision, COUNT(*) FROM terminology_mapping m
               WHERE m.decision='auto_approved'
                  OR EXISTS (
                      SELECT 1 FROM terminology_review r
                      WHERE r.mapping_id=m.mapping_id AND r.status<>'superseded'
                  )
               GROUP BY m.decision"""
        )
        return dict(self.cursor.fetchall())

    def count_terminology_mappings(self):
        self.cursor.execute("SELECT COUNT(*) FROM terminology_mapping")
        return self.cursor.fetchone()[0]

    def count_learned_terminology_reuse(self):
        """Mappings whose match came from a persisted human conclusion."""
        # JSON null is not SQL NULL: every row has the key, only reused matches
        # carry an object. Compare the JSON type, not IS NOT NULL.
        self.cursor.execute(
            """SELECT COUNT(*) FROM terminology_mapping
               WHERE JSON_TYPE(JSON_EXTRACT(match_evidence, '$.learned_from')) = 'OBJECT'"""
        )
        return self.cursor.fetchone()[0]

    def list_terminology_mapping_terms(self):
        """Current mapping surfaces, for cross-patient rejection checks."""
        self.cursor.execute(
            """SELECT m.patient_id, m.normalized_term, m.raw_term, m.term_type,
                      m.decision
               FROM terminology_mapping m
               WHERE NOT EXISTS (
                   SELECT 1 FROM terminology_review r
                   WHERE r.mapping_id=m.mapping_id AND r.status='superseded'
               )"""
        )
        keys = ("patient_id", "normalized_term", "raw_term", "term_type", "decision")
        return [dict(zip(keys, row)) for row in self.cursor.fetchall()]

    def list_terminology_concept_terms(self):
        """Active concept names and descriptions for surface-collision checks."""
        self.cursor.execute(
            """SELECT c.concept_id, c.term_type, c.preferred_name,
                      d.term_text, d.normalized_term, d.description_type
               FROM terminology_concept c
               LEFT JOIN terminology_description d
                 ON d.concept_id=c.concept_id
                AND d.terminology_version=c.terminology_version
                AND d.status='active'
               WHERE c.active=1"""
        )
        items = []
        seen = set()
        for (
            concept_id, term_type, preferred,
            term_text, normalized, description_type
        ) in self.cursor.fetchall():
            pairs = [(preferred, normalize_term(preferred), "preferred")]
            if term_text:
                pairs.append((
                    term_text,
                    normalize_term(normalized or term_text),
                    description_type or "",
                ))
            for term, surface, kind in pairs:
                if not term or not surface:
                    continue
                marker = (concept_id, surface)
                if marker in seen:
                    continue
                seen.add(marker)
                items.append({
                    "concept_id": concept_id,
                    "term_type": term_type,
                    "preferred_name": preferred,
                    "term": term,
                    "normalized_term": surface,
                    "description_type": kind,
                })
        return items

    def search_terminology_concepts(self, keyword, limit=20):
        like = f"%{keyword}%"
        self.cursor.execute(
            """SELECT concept_id, term_type, preferred_name
               FROM terminology_concept
               WHERE active=1 AND (preferred_name LIKE %s OR concept_id LIKE %s)
               ORDER BY term_type, concept_id
               LIMIT %s""",
            (like, like, int(limit))
        )
        return self.cursor.fetchall()
