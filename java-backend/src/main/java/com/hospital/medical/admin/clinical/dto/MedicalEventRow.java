package com.hospital.medical.admin.clinical.dto;

import java.math.BigDecimal;
import java.sql.Timestamp;

/** Values for one medical_event row. */
public record MedicalEventRow(
        String eventId,
        String patientId,
        String visitId,
        String eventType,
        String eventTitle,
        Timestamp eventStartTime,
        Timestamp eventEndTime,
        String timePrecision,
        String department,
        String doctor,
        Integer pageStart,
        Integer pageEnd,
        String sourceDocumentId,
        Integer sourceStart,
        Integer sourceEnd,
        String rawText,
        BigDecimal confidence
) {
}
