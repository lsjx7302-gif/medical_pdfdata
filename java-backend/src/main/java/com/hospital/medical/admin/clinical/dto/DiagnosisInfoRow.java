package com.hospital.medical.admin.clinical.dto;

import java.math.BigDecimal;
import java.sql.Timestamp;

/** Values for one diagnosis_info (diagnosis report) row. */
public record DiagnosisInfoRow(
        String patientId,
        String diseaseName,
        String icd11Code,
        String icd11Title,
        String department,
        Timestamp diagnosisTime,
        String diagnosisType,
        String certainty,
        String timeSource,
        String sourceSection,
        String eventType,
        String diagnosisBasis,
        String visitId,
        String sourceFactId,
        String sourceFactIdsJson,
        String sourceKey,
        Integer isNoise,
        String reviewStatus,
        BigDecimal confidence,
        Long manualChangeId,
        Integer isSuppressed
) {
}
