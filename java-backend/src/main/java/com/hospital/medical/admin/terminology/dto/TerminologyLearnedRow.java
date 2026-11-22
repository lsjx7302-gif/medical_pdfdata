package com.hospital.medical.admin.terminology.dto;

/** Values for one terminology_learned upsert. */
public record TerminologyLearnedRow(
        String rawTerm,
        String normalizedTerm,
        String matchKey,
        String termType,
        String conceptId,
        String decision,
        String terminologyVersion,
        String reviewer,
        Long sourceReviewId,
        Long sourceMappingId,
        String commentText
) {
}
