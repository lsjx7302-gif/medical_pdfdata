package com.hospital.medical.admin.terminology;

import java.math.BigDecimal;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;

import org.springframework.stereotype.Service;

import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.hospital.medical.admin.terminology.dto.ConceptCodeRow;
import com.hospital.medical.admin.terminology.dto.ConceptRow;
import com.hospital.medical.admin.terminology.dto.DescriptionRow;
import com.hospital.medical.admin.terminology.dto.DiagnosisCodeMappingInsert;
import com.hospital.medical.admin.terminology.dto.TerminologyMappingIcdUpdate;
import com.hospital.medical.admin.terminology.dto.TerminologyMappingInsert;
import com.hospital.medical.admin.terminology.dto.TerminologyMappingRow;
import com.hospital.medical.admin.terminology.dto.TerminologyMappingUpdate;
import com.hospital.medical.admin.terminology.dto.TerminologyPendingReviewRow;

/**
 * Persists terminology mappings, ICD-11 code mappings and review rows from the
 * already-filtered terms in a stateless Python payload.
 */
@Service
public class TerminologyPersistenceService {

    private final TerminologyPersistenceMapper mapper;
    private final ObjectMapper objectMapper;

    public TerminologyPersistenceService(
            TerminologyPersistenceMapper mapper, ObjectMapper objectMapper
    ) {
        this.mapper = mapper;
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
            TerminologyMappingRow existing = latestMapping(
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
                mapper.insertReview(mappingId, "pending");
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
        if (mapper.countConcept(conceptId, version) > 0) {
            return;
        }
        mapper.upsertConcept(new ConceptRow(
                conceptId,
                termType,
                text(selected, "preferred_name"),
                text(selected, "definition"),
                version
        ));
        JsonNode externalMappings = selected.get("external_mappings");
        if (externalMappings != null && externalMappings.isArray()) {
            for (JsonNode code : externalMappings) {
                mapper.upsertConceptCode(new ConceptCodeRow(
                        conceptId,
                        version,
                        text(code, "system"),
                        text(code, "code"),
                        textOrDefault(code, "version", ""),
                        textOrDefault(code, "equivalence", "related"),
                        boolValue(code, "preferred") ? 1 : 0
                ));
            }
        }
        String preferredName = text(selected, "preferred_name");
        if (!preferredName.isBlank()) {
            mapper.upsertDescription(new DescriptionRow(
                    conceptId + "-PAYLOAD-PREFERRED",
                    conceptId,
                    version,
                    preferredName,
                    preferredName
            ));
        }
    }

    private TerminologyMappingRow latestMapping(
            String patientId, String termType, String normalizedTerm, String version
    ) {
        return mapper.selectLatestMapping(
                patientId, termType, normalizedTerm, version
        );
    }

    private long insertMapping(
            String patientId, JsonNode term, String rawTerm, String normalizedTerm,
            String termType, String decision, JsonNode selected, JsonNode icd,
            String evidence, String version
    ) {
        TerminologyMappingInsert insert = new TerminologyMappingInsert();
        insert.setPatientId(patientId);
        insert.setSourceField(nullableText(term, "source_field"));
        insert.setRawTerm(rawTerm);
        insert.setNormalizedTerm(normalizedTerm);
        insert.setTermType(termType);
        insert.setConceptId(selectedConceptId(selected));
        insert.setConfidence(decimal(term, "confidence"));
        insert.setDecision(decision);
        insert.setMatchEvidence(evidence);
        insert.setTerminologyVersion(version);
        insert.setIcd11Code(textOrNull(icd, "code"));
        insert.setIcd11Title(textOrNull(icd, "title"));
        insert.setIcd11Uri(textOrNull(icd, "linearization_uri"));
        insert.setIcd11ReleaseId(releaseId(term));
        mapper.insertMapping(insert);
        Long mappingId = insert.getMappingId();
        if (mappingId == null) {
            throw new IllegalStateException("insert did not return a generated key");
        }
        return mappingId;
    }

    private void updateMappingResult(
            long mappingId, JsonNode term, String rawTerm, String evidence
    ) {
        JsonNode selected = term.get("selected_concept");
        JsonNode icd = term.get("icd11_selected");
        mapper.updateMappingResult(new TerminologyMappingUpdate(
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
        ));
    }

    private void updateMappingIcd(long mappingId, JsonNode term, String evidence) {
        JsonNode icd = term.get("icd11_selected");
        mapper.updateMappingIcd(new TerminologyMappingIcdUpdate(
                textOrNull(icd, "code"),
                textOrNull(icd, "title"),
                textOrNull(icd, "linearization_uri"),
                releaseId(term),
                evidence,
                mappingId
        ));
    }

    private void supersedePendingForMapping(long mappingId, String comment) {
        mapper.supersedePendingForMapping(mappingId, comment);
    }

    /**
     * Auto-approved terms still need a clinician's confirmation. Create at most
     * one open confirmation review per term, and never for a learned term.
     */
    private void ensureConfirmationReview(
            long mappingId, String termType, String normalizedTerm, String version
    ) {
        if (mapper.countOpenReviews(termType, normalizedTerm, version) > 0) {
            return;
        }
        if (mapper.countLearned(termType, normalizedTerm, version) > 0) {
            return;
        }
        mapper.insertReview(mappingId, "pending_confirmation");
    }

    private void supersedeStaleReviews(String patientId, Set<String> currentKeys) {
        List<TerminologyPendingReviewRow> pending = mapper.selectPendingReviews(patientId);
        List<Long> stale = new ArrayList<>();
        for (TerminologyPendingReviewRow row : pending) {
            String key = row.termType() + "|" + row.normalizedTerm() + "|" + row.version();
            if (!currentKeys.contains(key)) {
                stale.add(row.reviewId());
            }
        }
        if (stale.isEmpty()) {
            return;
        }
        mapper.supersedeReviews(
                stale,
                "重跑后该术语不再由当前抽取结果产生或归一化结果已变化"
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
        if (mapper.countDiagnosisCodeMapping(
                patientId, normalizedTerm, icdCode, releaseId
        ) > 0) {
            return;
        }
        String evidence = diagnosisMappingEvidence(term, mappingId);
        mapper.insertDiagnosisCodeMapping(new DiagnosisCodeMappingInsert(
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
        ));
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
}
