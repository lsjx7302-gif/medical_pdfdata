package com.hospital.medical.admin.terminology.dto;

import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Pattern;

public record ResolveTerminologyReviewRequest(
        @NotBlank
        @Pattern(
                regexp = "approved|corrected|rejected",
                message = "must be approved, corrected, or rejected"
        )
        String status,
        String conceptId,
        String comment
) {
}
