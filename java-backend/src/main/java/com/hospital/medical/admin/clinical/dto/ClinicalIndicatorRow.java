package com.hospital.medical.admin.clinical.dto;

import java.math.BigDecimal;
import java.sql.Timestamp;

/** Values for one clinical_indicator (blood pressure report) row. */
public record ClinicalIndicatorRow(
        String patientId,
        String bloodPressureValue,
        Timestamp detectionTime,
        String abnormalLevel,
        String relatedDiagnosis,
        String measurementType,
        String treatmentStage,
        String timeSource,
        String timePrecision,
        String timeText,
        Timestamp timeStart,
        Timestamp timeEnd,
        String eventType,
        Timestamp eventTime,
        String relativeTime,
        String sectionName,
        String sourceText,
        BigDecimal confidence,
        String reviewStatus,
        Timestamp trendTimestamp,
        String visitId,
        String sourceFactId,
        String sourceFactIdsJson,
        String sourceKey,
        Long manualChangeId,
        Integer isSuppressed
) {
}
