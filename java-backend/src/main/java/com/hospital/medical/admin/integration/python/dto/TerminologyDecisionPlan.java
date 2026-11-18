package com.hospital.medical.admin.integration.python.dto;

import com.fasterxml.jackson.annotation.JsonIgnoreProperties;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.PropertyNamingStrategies;
import com.fasterxml.jackson.databind.annotation.JsonNaming;

/**
 * Write plan produced by Python for one terminology review decision. Java
 * applies it transactionally to terminology_review / terminology_mapping /
 * terminology_learned.
 */
@JsonIgnoreProperties(ignoreUnknown = true)
@JsonNaming(PropertyNamingStrategies.SnakeCaseStrategy.class)
public record TerminologyDecisionPlan(
        Integer contractVersion,
        String status,
        Decision decision,
        JsonNode warnings
) {

    @JsonIgnoreProperties(ignoreUnknown = true)
    @JsonNaming(PropertyNamingStrategies.SnakeCaseStrategy.class)
    public record Decision(
            Long reviewId,
            Long mappingId,
            String reviewStatus,
            String reviewer,
            String selectedConceptId,
            String selectedTerminologyVersion,
            String commentText,
            String mappingConceptId,
            String mappingDecision,
            Learned learned
    ) {
    }

    @JsonIgnoreProperties(ignoreUnknown = true)
    @JsonNaming(PropertyNamingStrategies.SnakeCaseStrategy.class)
    public record Learned(
            String rawTerm,
            String normalizedTerm,
            String matchKey,
            String termType,
            String conceptId,
            String decision,
            String terminologyVersion,
            String reviewer,
            Long sourceReviewId,
            Long sourceMappingId,
            String commentText
    ) {
    }
}
