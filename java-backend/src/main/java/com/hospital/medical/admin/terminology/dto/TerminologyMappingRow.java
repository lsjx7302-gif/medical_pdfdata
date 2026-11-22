package com.hospital.medical.admin.terminology.dto;

/** Minimal terminology_mapping lookup used by the persistence service. */
public record TerminologyMappingRow(
        Long id,
        String decision
) {
}
