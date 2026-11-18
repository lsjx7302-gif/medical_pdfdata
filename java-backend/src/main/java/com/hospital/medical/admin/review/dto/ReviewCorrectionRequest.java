package com.hospital.medical.admin.review.dto;

import com.fasterxml.jackson.databind.JsonNode;

import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Pattern;

/**
 * Optional correction attached to a review resolution. Entity type, key,
 * patient and visit are taken from the review task itself.
 */
public record ReviewCorrectionRequest(
        @NotBlank
        @Pattern(
                regexp = "UPSERT|DELETE|APPEND",
                message = "must be UPSERT, DELETE or APPEND"
        )
        String operation,
        JsonNode payload,
        JsonNode identity,
        String comment
) {
}
