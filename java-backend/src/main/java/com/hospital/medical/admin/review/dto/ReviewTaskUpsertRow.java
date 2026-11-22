package com.hospital.medical.admin.review.dto;

import java.sql.Timestamp;

/** Resolved values for one review_task upsert from the clinical scan. */
public record ReviewTaskUpsertRow(
        String taskType,
        String entityType,
        String entityKey,
        String fallbackKey,
        String patientId,
        String visitId,
        String sourceTable,
        String sourceFactId,
        String sourceRowId,
        String ruleCodesJson,
        String severity,
        int priority,
        String title,
        String detailJson,
        String dedupeKey,
        Timestamp lastSeenAt
) {
}
