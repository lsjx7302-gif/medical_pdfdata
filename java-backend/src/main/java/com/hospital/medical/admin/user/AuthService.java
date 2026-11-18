package com.hospital.medical.admin.user;

import org.springframework.security.authentication.BadCredentialsException;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.stereotype.Service;

import com.hospital.medical.admin.security.JwtService;
import com.hospital.medical.admin.user.dto.TokenResponse;
import com.hospital.medical.admin.user.dto.UserDto;

@Service
public class AuthService {

    private final UserRepository users;
    private final PasswordEncoder passwordEncoder;
    private final JwtService jwtService;

    public AuthService(
            UserRepository users,
            PasswordEncoder passwordEncoder,
            JwtService jwtService
    ) {
        this.users = users;
        this.passwordEncoder = passwordEncoder;
        this.jwtService = jwtService;
    }

    public TokenResponse login(String username, String password) {
        AppUser user = users.findByUsername(username)
                .orElseThrow(() -> new BadCredentialsException("invalid credentials"));

        if (!user.enabled() || !passwordEncoder.matches(password, user.passwordHash())) {
            throw new BadCredentialsException("invalid credentials");
        }

        users.touchLastLogin(user.id());
        return new TokenResponse(
                jwtService.issue(user),
                "Bearer",
                jwtService.ttlSeconds(),
                UserDto.from(user)
        );
    }

    public UserDto currentUser(long userId) {
        return users.findById(userId)
                .map(UserDto::from)
                .orElseThrow(() -> new BadCredentialsException("user not found"));
    }
}
