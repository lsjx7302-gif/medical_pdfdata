package com.hospital.medical.admin.audit;

import java.sql.Timestamp;

/**
 * One row of {@code audit_log}. Typed at the mapper boundary; the public view is
 * still rendered as a snake_case map so the API contract does not change.
 */
public record AuditLogRow(
        Long id,
        Long actorId,
        String actorName,
        String action,
        String entityType,
        String entityKey,
        String patientId,
        String visitId,
        String requestId,
        String ip,
        String beforeJson,
        String afterJson,
        // Keeps the existing Jackson date output for created_at.
        Timestamp createdAt
) {
}
