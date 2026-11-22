package com.hospital.medical.admin.clinical.dto;

/** Values for the patient_info upsert. */
public record PatientUpsertRow(
        String patientId,
        String gender,
        String age,
        String maskedName,
        String maskedIdentifier
) {
}
