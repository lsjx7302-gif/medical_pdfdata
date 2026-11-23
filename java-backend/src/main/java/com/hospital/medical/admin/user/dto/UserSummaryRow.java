package com.hospital.medical.admin.user.dto;

import java.time.LocalDateTime;

/** Admin-facing app_user row; never includes the password hash. */
public record UserSummaryRow(
        Long id,
        String username,
        String displayName,
        String role,
        Boolean enabled,
        LocalDateTime lastLoginAt,
        LocalDateTime createdAt
) {
}
