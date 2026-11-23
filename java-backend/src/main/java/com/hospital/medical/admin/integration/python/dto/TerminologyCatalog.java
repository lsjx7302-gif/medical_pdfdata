package com.hospital.medical.admin.integration.python.dto;

import java.util.List;
import java.util.Map;

import com.fasterxml.jackson.annotation.JsonIgnoreProperties;
import com.fasterxml.jackson.databind.PropertyNamingStrategies;
import com.fasterxml.jackson.databind.annotation.JsonNaming;

/**
 * Full terminology catalog returned by Python for the Java-owned MySQL tables.
 * Nested shapes mirror {@code InternalCatalogResponse} in
 * {@code api/internal_schemas.py}.
 */
@JsonIgnoreProperties(ignoreUnknown = true)
@JsonNaming(PropertyNamingStrategies.SnakeCaseStrategy.class)
public record TerminologyCatalog(
        Integer contractVersion,
        String version,
        Map<String, String> systemVersions,
        List<Concept> concepts,
        List<Rule> rules
) {

    @JsonIgnoreProperties(ignoreUnknown = true)
    @JsonNaming(PropertyNamingStrategies.SnakeCaseStrategy.class)
    public record Concept(
            String conceptId,
            String termType,
            String preferredName,
            String definitionText,
            List<ConceptCode> conceptCodes,
            List<Description> descriptions
    ) {
    }

    @JsonIgnoreProperties(ignoreUnknown = true)
    @JsonNaming(PropertyNamingStrategies.SnakeCaseStrategy.class)
    public record ConceptCode(
            String system,
            String code,
            String version,
            String equivalence,
            Boolean preferred
    ) {
    }

    @JsonIgnoreProperties(ignoreUnknown = true)
    @JsonNaming(PropertyNamingStrategies.SnakeCaseStrategy.class)
    public record Description(
            String descriptionId,
            String term,
            String normalizedTerm,
            String descriptionType,
            String language,
            String source,
            String status
    ) {
    }

    @JsonIgnoreProperties(ignoreUnknown = true)
    @JsonNaming(PropertyNamingStrategies.SnakeCaseStrategy.class)
    public record Rule(
            String ruleId,
            String termType,
            String patternText,
            String replacementText
    ) {
    }
}
