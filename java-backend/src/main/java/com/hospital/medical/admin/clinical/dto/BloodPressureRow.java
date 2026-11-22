package com.hospital.medical.admin.clinical.dto;

import java.math.BigDecimal;
import java.sql.Timestamp;

/** Values for one blood_pressure row. */
public record BloodPressureRow(
        String bpId,
        String patientId,
        String visitId,
        String eventId,
        String systolic,
        String diastolic,
        String unit,
        Timestamp measurementTime,
        String measurementTimeText,
        String timePrecision,
        Timestamp recordTime,
        String recordTimeText,
        String timeSource,
        BigDecimal timeConfidence,
        String eventType,
        String department,
        String sourceDocument,
        Integer pageNumber,
        String sourceText,
        BigDecimal confidence,
        String duplicateGroupId,
        Integer isDuplicate,
        String measurementType,
        String reviewStatus,
        Timestamp originalMeasurementTime,
        String originalValue,
        String originalTimeSource,
        String originalTimePrecision,
        String originalMeasurementType,
        String originalEventType,
        String originalReviewStatus,
        String correctionSource,
        Integer isManuallyCorrected,
        Long manualChangeId,
        Integer isSuppressed
) {
}
