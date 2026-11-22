package com.hospital.medical.admin.clinical.dto;

import java.math.BigDecimal;
import java.sql.Timestamp;

/** Values for one diagnosis fact row. */
public record DiagnosisFactRow(
        String diagnosisId,
        String patientId,
        String visitId,
        String eventId,
        String rawDiagnosis,
        String normalizedDiagnosis,
        String diagnosisCode,
        String diagnosisStatus,
        String diagnosisType,
        Timestamp diagnosisTime,
        String diagnosisTimeText,
        String timePrecision,
        String department,
        String eventType,
        String evidenceText,
        Integer pageNumber,
        String timeSource,
        BigDecimal confidence,
        String duplicateGroupId,
        Integer isDuplicate,
        Integer isNoise,
        Long manualChangeId,
        Integer isSuppressed,
        String reviewStatus
) {
}
