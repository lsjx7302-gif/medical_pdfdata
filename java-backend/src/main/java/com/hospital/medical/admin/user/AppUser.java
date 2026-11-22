package com.hospital.medical.admin.user;

public record AppUser(
        Long id,
        String username,
        String passwordHash,
        String displayName,
        String role,
        Boolean enabled
) {
}
