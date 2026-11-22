package com.hospital.medical.admin.manualchange.dto;

/** Fully resolved values for one manual_change update. */
public record ManualChangeUpdateRow(
        String entityKey,
        String fallbackKey,
        String patientId,
        String visitId,
        String fileName,
        String operation,
        String targetLayer,
        String payloadJson,
        String identityJson,
        String commentText,
        long updatedBy,
        long id
) {
}
