package com.hospital.medical.admin.clinical.persistence;

import java.math.BigDecimal;
import java.sql.PreparedStatement;
import java.sql.Statement;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;

import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.support.GeneratedKeyHolder;
import org.springframework.jdbc.support.KeyHolder;
import org.springframework.stereotype.Service;

import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;

/**
 * Persists terminology mappings, ICD-11 code mappings and review rows from the
 * already-filtered terms in a stateless Python payload.
 */
@Service
public class TerminologyPersistenceService {

    private final JdbcTemplate jdbcTemplate;
    private final ObjectMapper objectMapper;

    public TerminologyPersistenceService(JdbcTemplate jdbcTemplate, ObjectMapper objectMapper) {
        this.jdbcTemplate = jdbcTemplate;
        this.objectMapper = objectMapper;
    }

    public void persist(String patientId, JsonNode terms) {
        Set<String> seen = new HashSet<>();
        for (JsonNode term : items(terms)) {
            String rawTerm = text(term, "raw_term");
            if (rawTerm.isBlank()) {
                continue;
            }
            String termType = textOrDefault(term, "term_type", "unknown");
            String decision = textOrDefault(term, "decision", "unmapped");
            String normalizedTerm = firstNonBlank(text(term, "normalized_term"), rawTerm);
            String version = text(term, "terminology_version");
            String marker = termType + "|" + normalizedTerm + "|" + version;
            if (!seen.add(marker)) {
                continue;
            }

            JsonNode selected = term.get("selected_concept");
            JsonNode icd = term.get("icd11_selected");
            String icdCode = icdCode(icd);
            String evidence = evidenceJson(term, selected);
            ensureConcept(selected, termType, version);
            MappingRow existing = latestMapping(
                    patientId, termType, normalizedTerm, version
            );

            if (existing != null) {
                String existingDecision = existing.decision() == null ? "" : existing.decision();
                if (!existingDecision.startsWith("human_")
                        && "auto_approved".equals(decision)
                        && !"auto_approved".equals(existingDecision)) {
                    updateMappingResult(existing.id(), term, rawTerm, evidence);
                    supersedePendingForMapping(
                            existing.id(), "重跑后该术语已满足自动通过条件"
                    );
                } else if (decision.startsWith("human_")
                        && !existingDecision.startsWith("human_")) {
                    // A learned human decision now applies to this term.
                    updateMappingResult(existing.id(), term, rawTerm, evidence);
                    supersedePendingForMapping(existing.id(), "人工审核结论已沉淀");
                } else if ("disease".equals(termType) && !icdCode.isBlank()) {
                    updateMappingIcd(existing.id(), term, evidence);
                }
                if ("disease".equals(termType) && !icdCode.isBlank()) {
                    insertDiagnosisCodeMapping(patientId, term, existing.id());
                }
                if (!existingDecision.startsWith("human_")
                        && "auto_approved".equals(decision)) {
                    ensureConfirmationReview(existing.id(), termType, normalizedTerm, version);
                }
                continue;
            }

            long mappingId = insertMapping(
                    patientId, term, rawTerm, normalizedTerm, termType,
                    decision, selected, icd, evidence, version
            );
            if ("disease".equals(termType) && !icdCode.isBlank()) {
                insertDiagnosisCodeMapping(patientId, term, mappingId);
            }
            if ("needs_review".equals(decision) || "unmapped".equals(decision)) {
                jdbcTemplate.update(
                        "INSERT INTO terminology_review (mapping_id, status) "
                                + "VALUES (?, 'pending')",
                        mappingId
                );
            } else if ("auto_approved".equals(decision)) {
                ensureConfirmationReview(mappingId, termType, normalizedTerm, version);
            }
        }
        supersedeStaleReviews(patientId, seen);
    }

    /**
     * Minimal selected-concept upsert so terminology_mapping's FK is satisfied
     * before the full Python catalog sync is wired in. The payload only carries
     * concepts selected by extraction, not the complete catalog.
     */
    private void ensureConcept(JsonNode selected, String termType, String version) {
        String conceptId = selectedConceptId(selected);
        if (conceptId == null || version == null || version.isBlank()) {
            return;
        }
        Integer count = jdbcTemplate.queryForObject(
                "SELECT COUNT(*) FROM terminology_concept "
                        + "WHERE concept_id = ? AND terminology_version = ?",
                Integer.class,
                conceptId,
                version
        );
        if (count != null && count > 0) {
            return;
        }
        jdbcTemplate.update(
                "INSERT INTO terminology_concept "
                        + "(concept_id, term_type, preferred_name, definition_text, "
                        + "terminology_version, active) "
                        + "VALUES (?, ?, ?, ?, ?, 1) "
                        + "ON DUPLICATE KEY UPDATE term_type=VALUES(term_type), "
                        + "preferred_name=VALUES(preferred_name), active=1",
                conceptId,
                termType,
                text(selected, "preferred_name"),
                text(selected, "definition"),
                version
        );
        JsonNode externalMappings = selected.get("external_mappings");
        if (externalMappings != null && externalMappings.isArray()) {
            for (JsonNode code : externalMappings) {
                jdbcTemplate.update(
                        "INSERT INTO terminology_concept_code "
                                + "(concept_id, terminology_version, code_system, "
                                + "code_value, code_version, equivalence, preferred) "
                                + "VALUES (?, ?, ?, ?, ?, ?, ?) "
                                + "ON DUPLICATE KEY UPDATE equivalence=VALUES(equivalence), "
                                + "preferred=VALUES(preferred)",
                        conceptId,
                        version,
                        text(code, "system"),
                        text(code, "code"),
                        textOrDefault(code, "version", ""),
                        textOrDefault(code, "equivalence", "related"),
                        boolValue(code, "preferred") ? 1 : 0
                );
            }
        }
        String preferredName = text(selected, "preferred_name");
        if (!preferredName.isBlank()) {
            jdbcTemplate.update(
                    "INSERT INTO terminology_description "
                            + "(description_id, concept_id, terminology_version, term_text, "
                            + "normalized_term, description_type, language_code, "
                            + "source_name, status) "
                            + "VALUES (?, ?, ?, ?, ?, 'preferred', 'zh-CN', 'payload', 'active') "
                            + "ON DUPLICATE KEY UPDATE term_text=VALUES(term_text), "
                            + "normalized_term=VALUES(normalized_term)",
                    conceptId + "-PAYLOAD-PREFERRED",
                    conceptId,
                    version,
                    preferredName,
                    preferredName
            );
        }
    }

    private MappingRow latestMapping(
            String patientId, String termType, String normalizedTerm, String version
    ) {
        List<MappingRow> rows = jdbcTemplate.query(
                "SELECT mapping_id, decision FROM terminology_mapping "
                        + "WHERE patient_id = ? AND term_type = ? AND normalized_term = ? "
                        + "AND terminology_version = ? ORDER BY mapping_id DESC LIMIT 1",
                (resultSet, rowNum) -> new MappingRow(
                        resultSet.getLong("mapping_id"),
                        resultSet.getString("decision")
                ),
                patientId, termType, normalizedTerm, version
        );
        return rows.isEmpty() ? null : rows.get(0);
    }

    private long insertMapping(
            String patientId, JsonNode term, String rawTerm, String normalizedTerm,
            String termType, String decision, JsonNode selected, JsonNode icd,
            String evidence, String version
    ) {
        String sql = "INSERT INTO terminology_mapping "
                + "(patient_id, source_field, raw_term, normalized_term, term_type, "
                + "concept_id, confidence, decision, match_evidence, terminology_version, "
                + "icd11_code, icd11_title, icd11_uri, icd11_release_id) "
                + "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)";
        return insertReturningId(
                sql,
                patientId,
                nullableText(term, "source_field"),
                rawTerm,
                normalizedTerm,
                termType,
                selectedConceptId(selected),
                decimal(term, "confidence"),
                decision,
                evidence,
                version,
                textOrNull(icd, "code"),
                textOrNull(icd, "title"),
                textOrNull(icd, "linearization_uri"),
                releaseId(term)
        );
    }

    private void updateMappingResult(
            long mappingId, JsonNode term, String rawTerm, String evidence
    ) {
        JsonNode selected = term.get("selected_concept");
        JsonNode icd = term.get("icd11_selected");
        jdbcTemplate.update(
                "UPDATE terminology_mapping SET source_field = ?, raw_term = ?, "
                        + "concept_id = ?, confidence = ?, decision = ?, match_evidence = ?, "
                        + "icd11_code = ?, icd11_title = ?, icd11_uri = ?, "
                        + "icd11_release_id = ? WHERE mapping_id = ?",
                nullableText(term, "source_field"),
                rawTerm,
                selectedConceptId(selected),
                decimal(term, "confidence"),
                textOrDefault(term, "decision", "unmapped"),
                evidence,
                textOrNull(icd, "code"),
                textOrNull(icd, "title"),
                textOrNull(icd, "linearization_uri"),
                releaseId(term),
                mappingId
        );
    }

    private void updateMappingIcd(long mappingId, JsonNode term, String evidence) {
        JsonNode icd = term.get("icd11_selected");
        jdbcTemplate.update(
                "UPDATE terminology_mapping SET icd11_code = ?, icd11_title = ?, "
                        + "icd11_uri = ?, icd11_release_id = ?, match_evidence = ? "
                        + "WHERE mapping_id = ?",
                textOrNull(icd, "code"),
                textOrNull(icd, "title"),
                textOrNull(icd, "linearization_uri"),
                releaseId(term),
                evidence,
                mappingId
        );
    }

    private void supersedePendingForMapping(long mappingId, String comment) {
        jdbcTemplate.update(
                "UPDATE terminology_review SET status = 'superseded', "
                        + "reviewer = 'system', comment_text = ?, reviewed_at = NOW() "
                        + "WHERE mapping_id = ? "
                        + "AND status IN ('pending','pending_confirmation')",
                comment,
                mappingId
        );
    }

    /**
     * Auto-approved terms still need a clinician's confirmation. Create at most
     * one open confirmation review per term, and never for a learned term.
     */
    private void ensureConfirmationReview(
            long mappingId, String termType, String normalizedTerm, String version
    ) {
        Integer open = jdbcTemplate.queryForObject(
                "SELECT COUNT(*) FROM terminology_review r "
                        + "JOIN terminology_mapping m ON m.mapping_id = r.mapping_id "
                        + "WHERE r.status IN ('pending','pending_confirmation') "
                        + "AND m.term_type = ? "
                        + "AND COALESCE(m.normalized_term, m.raw_term) = ? "
                        + "AND m.terminology_version = ?",
                Integer.class,
                termType,
                normalizedTerm,
                version
        );
        if (open != null && open > 0) {
            return;
        }
        Integer learned = jdbcTemplate.queryForObject(
                "SELECT COUNT(*) FROM terminology_learned "
                        + "WHERE term_type = ? AND terminology_version = ? "
                        + "AND (normalized_term = ? OR raw_term = ?)",
                Integer.class,
                termType,
                version,
                normalizedTerm,
                normalizedTerm
        );
        if (learned != null && learned > 0) {
            return;
        }
        jdbcTemplate.update(
                "INSERT INTO terminology_review (mapping_id, status) "
                        + "VALUES (?, 'pending_confirmation')",
                mappingId
        );
    }

    private void supersedeStaleReviews(String patientId, Set<String> currentKeys) {
        List<ReviewRow> pending = jdbcTemplate.query(
                "SELECT r.review_id, m.term_type, m.normalized_term, "
                        + "m.terminology_version FROM terminology_review r "
                        + "JOIN terminology_mapping m ON m.mapping_id = r.mapping_id "
                        + "WHERE m.patient_id = ? AND r.status = 'pending'",
                (resultSet, rowNum) -> new ReviewRow(
                        resultSet.getLong("review_id"),
                        resultSet.getString("term_type"),
                        resultSet.getString("normalized_term"),
                        resultSet.getString("terminology_version")
                ),
                patientId
        );
        List<Long> stale = new ArrayList<>();
        for (ReviewRow row : pending) {
            String key = row.termType() + "|" + row.normalizedTerm() + "|" + row.version();
            if (!currentKeys.contains(key)) {
                stale.add(row.reviewId());
            }
        }
        if (stale.isEmpty()) {
            return;
        }
        String placeholders = String.join(",", stale.stream().map(id -> "?").toList());
        Object[] args = new Object[stale.size() + 1];
        args[0] = "重跑后该术语不再由当前抽取结果产生或归一化结果已变化";
        for (int index = 0; index < stale.size(); index++) {
            args[index + 1] = stale.get(index);
        }
        jdbcTemplate.update(
                "UPDATE terminology_review SET status = 'superseded', "
                        + "reviewer = 'system', comment_text = ?, reviewed_at = NOW() "
                        + "WHERE review_id IN (" + placeholders + ")",
                args
        );
    }

    private void insertDiagnosisCodeMapping(
            String patientId, JsonNode term, long mappingId
    ) {
        String rawTerm = text(term, "raw_term");
        String normalizedTerm = firstNonBlank(text(term, "normalized_term"), rawTerm);
        JsonNode selected = term.get("selected_concept");
        JsonNode icd = term.get("icd11_selected");
        String icdCode = icdCode(icd);
        String releaseId = releaseId(term);
        Integer existing = jdbcTemplate.queryForObject(
                "SELECT COUNT(*) FROM diagnosis_code_mapping "
                        + "WHERE patient_id = ? AND normalized_diagnosis = ? "
                        + "AND icd11_code = ? AND icd11_release_id = ?",
                Integer.class,
                patientId, normalizedTerm, icdCode, releaseId
        );
        if (existing != null && existing > 0) {
            return;
        }
        String evidence = diagnosisMappingEvidence(term, mappingId);
        jdbcTemplate.update(
                "INSERT INTO diagnosis_code_mapping "
                        + "(patient_id, source_field, raw_diagnosis, normalized_diagnosis, "
                        + "local_concept_id, icd11_code, icd11_title, icd11_uri, "
                        + "icd11_foundation_uri, icd11_release_id, icd11_linearization, "
                        + "icd11_match_score, confidence, decision, evidence_json, "
                        + "terminology_version) "
                        + "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                patientId,
                nullableText(term, "source_field"),
                rawTerm,
                normalizedTerm,
                selectedConceptId(selected),
                icdCode,
                textOrNull(icd, "title"),
                textOrNull(icd, "linearization_uri"),
                textOrNull(icd, "foundation_uri"),
                releaseId,
                linearization(term),
                decimal(icd, "score"),
                decimal(term, "confidence"),
                textOrDefault(term, "decision", "unmapped"),
                evidence,
                text(term, "terminology_version")
        );
    }

    private String evidenceJson(JsonNode term, JsonNode selected) {
        Map<String, Object> evidence = new LinkedHashMap<>();
        evidence.put("candidates", term.get("candidates"));
        evidence.put("applied_rules", term.get("applied_rules"));
        evidence.put("icd11_selected", term.get("icd11_selected"));
        evidence.put("icd11_candidates", term.get("icd11_candidates"));
        evidence.put("icd11_lookup", term.get("icd11_lookup"));
        evidence.put("icd11_match_verified", selected == null ? null : selected.get("icd11_match_verified"));
        evidence.put("icd11_match_score", selected == null ? null : selected.get("icd11_match_score"));
        evidence.put("learned_from", term.get("learned_from"));
        return toJson(evidence);
    }

    private String diagnosisMappingEvidence(JsonNode term, long mappingId) {
        Map<String, Object> evidence = new LinkedHashMap<>();
        evidence.put("terminology_mapping_id", mappingId);
        evidence.put("selected_concept", term.get("selected_concept"));
        evidence.put("icd11_selected", term.get("icd11_selected"));
        evidence.put("icd11_candidates", term.get("icd11_candidates"));
        evidence.put("icd11_lookup", term.get("icd11_lookup"));
        return toJson(evidence);
    }

    private String toJson(Object value) {
        try {
            return objectMapper.writeValueAsString(value);
        } catch (JsonProcessingException exception) {
            return "{}";
        }
    }

    private long insertReturningId(String sql, Object... args) {
        KeyHolder keyHolder = new GeneratedKeyHolder();
        jdbcTemplate.update(connection -> {
            PreparedStatement statement = connection.prepareStatement(
                    sql, Statement.RETURN_GENERATED_KEYS
            );
            for (int index = 0; index < args.length; index++) {
                statement.setObject(index + 1, args[index]);
            }
            return statement;
        }, keyHolder);
        Number key = keyHolder.getKey();
        if (key == null) {
            throw new IllegalStateException("insert did not return a generated key");
        }
        return key.longValue();
    }

    private List<JsonNode> items(JsonNode parent) {
        if (parent == null || !parent.isArray()) {
            return List.of();
        }
        List<JsonNode> values = new ArrayList<>();
        parent.forEach(values::add);
        return values;
    }

    private String selectedConceptId(JsonNode selected) {
        if (selected == null || selected.isNull()) {
            return null;
        }
        String value = text(selected, "local_concept_id");
        return value.isBlank() ? textOrNull(selected, "concept_id") : value;
    }

    private String icdCode(JsonNode icd) {
        return icd == null || icd.isNull() ? "" : text(icd, "code");
    }

    private String releaseId(JsonNode term) {
        JsonNode lookup = term.get("icd11_lookup");
        return lookup == null || lookup.isNull() ? "" : text(lookup, "release_id");
    }

    private String linearization(JsonNode term) {
        JsonNode lookup = term.get("icd11_lookup");
        return lookup == null || lookup.isNull() ? "" : text(lookup, "linearization");
    }

    private String text(JsonNode node, String field) {
        JsonNode value = node == null ? null : node.get(field);
        if (value == null || value.isNull()) {
            return "";
        }
        return value.asText("");
    }

    private String textOrDefault(JsonNode node, String field, String defaultValue) {
        String value = text(node, field);
        return value.isBlank() ? defaultValue : value;
    }

    private String textOrNull(JsonNode node, String field) {
        String value = text(node, field);
        return value.isBlank() ? null : value;
    }

    private String nullableText(JsonNode node, String field) {
        return textOrNull(node, field);
    }

    private BigDecimal decimal(JsonNode node, String field) {
        String value = text(node, field);
        if (value.isBlank()) {
            return null;
        }
        try {
            return BigDecimal.valueOf(Double.parseDouble(value));
        } catch (NumberFormatException exception) {
            return null;
        }
    }

    private boolean boolValue(JsonNode node, String field) {
        JsonNode value = node == null ? null : node.get(field);
        return value != null && !value.isNull() && value.asBoolean(false);
    }

    private String firstNonBlank(String... values) {
        for (String value : values) {
            if (value != null && !value.isBlank()) {
                return value;
            }
        }
        return "";
    }

    private record MappingRow(long id, String decision) {
    }

    private record ReviewRow(long reviewId, String termType, String normalizedTerm, String version) {
    }
}
