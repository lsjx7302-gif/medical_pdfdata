package com.hospital.medical.admin.user.dto;

import jakarta.validation.constraints.Pattern;
import jakarta.validation.constraints.Size;

/** Null fields keep their current value. */
public record UpdateUserRequest(
        @Size(max = 100) String displayName,
        @Pattern(
                regexp = "VIEWER|REVIEWER|ADMIN",
                message = "role must be VIEWER, REVIEWER or ADMIN"
        )
        String role,
        Boolean enabled
) {
}
