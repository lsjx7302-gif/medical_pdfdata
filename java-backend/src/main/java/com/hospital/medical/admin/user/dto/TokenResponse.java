package com.hospital.medical.admin.user.dto;

public record TokenResponse(
        String accessToken,
        String tokenType,
        long expiresIn,
        UserDto user
) {
}
