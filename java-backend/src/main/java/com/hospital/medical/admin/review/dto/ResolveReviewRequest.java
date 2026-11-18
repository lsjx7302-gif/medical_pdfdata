package com.hospital.medical.admin.review.dto;

import jakarta.validation.constraints.NotBlank;

public record ResolveReviewRequest(
        @NotBlank String resolution,
        String comment
) {
}
