package com.hospital.medical.admin.user.dto;

import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Size;

/** Admin resets another user's password. */
public record ResetPasswordRequest(
        @NotBlank @Size(min = 8, max = 100) String newPassword
) {
}
