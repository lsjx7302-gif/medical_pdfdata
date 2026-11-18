package com.hospital.medical.admin.manualchange.dto;

import com.fasterxml.jackson.databind.JsonNode;

import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Pattern;
import jakarta.validation.constraints.Size;

/**
 * One reviewed correction. The Java backend stores these rows; the Python
 * service applies them during rebuild through {@code apply_manual_changes()}.
 */
public record ManualChangeRequest(
        @NotBlank
        @Pattern(
                regexp = "BP|DIAGNOSIS|LAB|EVENT|PATIENT",
                message = "must be BP, DIAGNOSIS, LAB, EVENT or PATIENT"
        )
        String entityType,
        @NotBlank @Size(max = 128) String entityKey,
        @Size(max = 128) String fallbackKey,
        @Size(max = 100) String patientId,
        @Size(max = 100) String visitId,
        @Size(max = 255) String fileName,
        @NotBlank
        @Pattern(
                regexp = "UPSERT|DELETE|APPEND",
                message = "must be UPSERT, DELETE or APPEND"
        )
        String operation,
        @Pattern(
                regexp = "BOTH",
                message = "only BOTH is supported in this version (REPORT is reserved)"
        )
        String targetLayer,
        JsonNode payload,
        JsonNode identity,
        Long sourceReviewTaskId,
        String commentText
) {
}
