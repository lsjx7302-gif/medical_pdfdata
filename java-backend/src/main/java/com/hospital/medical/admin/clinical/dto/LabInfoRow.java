package com.hospital.medical.admin.clinical.dto;

import java.math.BigDecimal;
import java.sql.Timestamp;

/** Values for one lab_info (lab report) row. */
public record LabInfoRow(
        String patientId,
        String itemName,
        String standardConceptId,
        String standardName,
        String rawValue,
        String value,
        String unit,
        String specimen,
        Timestamp measurementTime,
        String timePrecision,
        String timeSource,
        String abnormalFlag,
        String referenceRange,
        String sourceText,
        String eventType,
        String sectionName,
        BigDecimal confidence,
        String loincCode,
        String loincTitle,
        String visitId,
        String sourceFactId,
        String sourceKey,
        String reviewStatus,
        Long manualChangeId,
        Integer isSuppressed
) {
}
