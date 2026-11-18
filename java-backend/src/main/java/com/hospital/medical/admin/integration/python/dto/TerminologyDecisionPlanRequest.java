package com.hospital.medical.admin.integration.python.dto;

import com.fasterxml.jackson.annotation.JsonIgnoreProperties;
import com.fasterxml.jackson.databind.PropertyNamingStrategies;
import com.fasterxml.jackson.databind.annotation.JsonNaming;

/**
 * Snapshot of one pending terminology review plus the reviewer's decision.
 * Java reads the snapshot from MySQL and Python returns the write plan.
 */
@JsonIgnoreProperties(ignoreUnknown = true)
@JsonNaming(PropertyNamingStrategies.SnakeCaseStrategy.class)
public record TerminologyDecisionPlanRequest(
        Integer contractVersion,
        Long reviewId,
        String reviewer,
        String status,
        String selectedConceptId,
        String comment,
        Review review,
        Boolean conceptExists
) {

    @JsonIgnoreProperties(ignoreUnknown = true)
    @JsonNaming(PropertyNamingStrategies.SnakeCaseStrategy.class)
    public record Review(
            Long mappingId,
            String status,
            String terminologyVersion,
            String termType,
            String normalizedTerm,
            String rawTerm,
            String currentConceptId
    ) {
    }
}
