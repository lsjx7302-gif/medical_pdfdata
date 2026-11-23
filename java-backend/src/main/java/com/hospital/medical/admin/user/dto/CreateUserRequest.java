package com.hospital.medical.admin.user.dto;

import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Pattern;
import jakarta.validation.constraints.Size;

/** Admin creates a user account with one of the fixed roles. */
public record CreateUserRequest(
        @NotBlank @Size(max = 64) String username,
        @NotBlank @Size(min = 8, max = 100) String password,
        @Size(max = 100) String displayName,
        @NotBlank
        @Pattern(
                regexp = "VIEWER|REVIEWER|ADMIN",
                message = "role must be VIEWER, REVIEWER or ADMIN"
        )
        String role
) {
}
