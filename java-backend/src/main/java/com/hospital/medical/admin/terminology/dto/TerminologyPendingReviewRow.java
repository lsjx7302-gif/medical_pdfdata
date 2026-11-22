package com.hospital.medical.admin.terminology.dto;

/** Pending review joined with its mapping, used to supersede stale terms. */
public record TerminologyPendingReviewRow(
        Long reviewId,
        String termType,
        String normalizedTerm,
        String version
) {
}
