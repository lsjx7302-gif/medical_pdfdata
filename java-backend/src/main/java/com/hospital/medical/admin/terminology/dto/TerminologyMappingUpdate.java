package com.hospital.medical.admin.terminology.dto;

import java.math.BigDecimal;

/** Fully resolved values for one terminology_mapping result update. */
public record TerminologyMappingUpdate(
        String sourceField,
        String rawTerm,
        String conceptId,
        BigDecimal confidence,
        String decision,
        String matchEvidence,
        String icd11Code,
        String icd11Title,
        String icd11Uri,
        String icd11ReleaseId,
        long mappingId
) {
}
