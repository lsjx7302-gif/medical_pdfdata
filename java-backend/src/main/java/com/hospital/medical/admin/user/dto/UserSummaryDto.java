package com.hospital.medical.admin.user.dto;

import java.time.LocalDateTime;

/** Admin-facing user view; deliberately omits password_hash. */
public record UserSummaryDto(
        Long id,
        String username,
        String displayName,
        String role,
        Boolean enabled,
        LocalDateTime lastLoginAt,
        LocalDateTime createdAt
) {
    public static UserSummaryDto from(UserSummaryRow row) {
        return new UserSummaryDto(
                row.id(),
                row.username(),
                row.displayName(),
                row.role(),
                row.enabled(),
                row.lastLoginAt(),
                row.createdAt()
        );
    }
}
