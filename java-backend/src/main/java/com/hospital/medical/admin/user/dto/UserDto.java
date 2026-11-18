package com.hospital.medical.admin.user.dto;

import com.hospital.medical.admin.user.AppUser;

public record UserDto(
        Long id,
        String username,
        String displayName,
        String role
) {
    public static UserDto from(AppUser user) {
        return new UserDto(user.id(), user.username(), user.displayName(), user.role());
    }
}
