package com.hospital.medical.admin.terminology.dto;

import java.math.BigDecimal;

/** Values for one diagnosis_code_mapping insert. */
public record DiagnosisCodeMappingInsert(
        String patientId,
        String sourceField,
        String rawDiagnosis,
        String normalizedDiagnosis,
        String localConceptId,
        String icd11Code,
        String icd11Title,
        String icd11Uri,
        String icd11FoundationUri,
        String icd11ReleaseId,
        String icd11Linearization,
        BigDecimal icd11MatchScore,
        BigDecimal confidence,
        String decision,
        String evidenceJson,
        String terminologyVersion
) {
}
