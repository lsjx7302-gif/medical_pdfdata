package com.hospital.medical.admin.review.dto;

import jakarta.validation.Valid;
import jakarta.validation.constraints.NotBlank;

public record ResolveReviewRequest(
        @NotBlank String resolution,
        String comment,
        @Valid ReviewCorrectionRequest correction
) {
}
