package com.hospital.medical.admin.user.dto;

import java.time.LocalDateTime;

/** One app_refresh_token row. The raw token is never stored. */
public record RefreshTokenRow(
        Long id,
        Long userId,
        LocalDateTime expiresAt,
        Boolean revoked
) {
}
