package com.hospital.medical.admin.terminology.dto;

/** ICD-only update for an existing terminology_mapping row. */
public record TerminologyMappingIcdUpdate(
        String icd11Code,
        String icd11Title,
        String icd11Uri,
        String icd11ReleaseId,
        String matchEvidence,
        long mappingId
) {
}
