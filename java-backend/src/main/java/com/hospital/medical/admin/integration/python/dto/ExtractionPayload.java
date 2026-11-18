package com.hospital.medical.admin.integration.python.dto;

import com.fasterxml.jackson.annotation.JsonIgnoreProperties;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.PropertyNamingStrategies;
import com.fasterxml.jackson.databind.annotation.JsonNaming;

@JsonIgnoreProperties(ignoreUnknown = true)
@JsonNaming(PropertyNamingStrategies.SnakeCaseStrategy.class)
public record ExtractionPayload(
        Integer contractVersion,
        String status,
        String fileName,
        String pdfPath,
        Integer chunks,
        JsonNode patient,
        String patientId,
        String visitId,
        JsonNode raw,
        JsonNode rawOriginal,
        String rawText,
        JsonNode reportRows,
        JsonNode factIds,
        JsonNode terminologyTerms,
        JsonNode overlay,
        JsonNode warnings,
        String error
) {
}
