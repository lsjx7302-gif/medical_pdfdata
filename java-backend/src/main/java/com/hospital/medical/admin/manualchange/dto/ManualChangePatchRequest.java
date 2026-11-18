package com.hospital.medical.admin.manualchange.dto;

import com.fasterxml.jackson.databind.JsonNode;

/**
 * Partial update for an existing manual change. Null fields keep their current
 * value; {@code entityType} and {@code status} are intentionally immutable.
 */
public record ManualChangePatchRequest(
        String entityKey,
        String fallbackKey,
        String patientId,
        String visitId,
        String fileName,
        String operation,
        String targetLayer,
        JsonNode payload,
        JsonNode identity,
        String commentText
) {
}
