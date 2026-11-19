package com.hospital.medical.admin.user;

import java.util.Map;

import org.springframework.security.authentication.BadCredentialsException;
import org.springframework.security.oauth2.server.resource.authentication.JwtAuthenticationToken;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import com.hospital.medical.admin.user.dto.LoginRequest;
import com.hospital.medical.admin.user.dto.RefreshTokenRequest;
import com.hospital.medical.admin.user.dto.TokenResponse;
import com.hospital.medical.admin.user.dto.UserDto;

import jakarta.validation.Valid;

@RestController
@RequestMapping("/api/v1/auth")
public class AuthController {

    private final AuthService authService;

    public AuthController(AuthService authService) {
        this.authService = authService;
    }

    @PostMapping("/login")
    public TokenResponse login(@Valid @RequestBody LoginRequest request) {
        return authService.login(request.username(), request.password());
    }

    @PostMapping("/refresh")
    public TokenResponse refresh(@Valid @RequestBody RefreshTokenRequest request) {
        return authService.refresh(request.refreshToken());
    }

    @PostMapping("/logout")
    public Map<String, Object> logout(@Valid @RequestBody RefreshTokenRequest request) {
        authService.logout(request.refreshToken());
        return Map.of("status", "revoked");
    }

    @GetMapping("/me")
    public UserDto me(JwtAuthenticationToken authentication) {
        try {
            return authService.currentUser(Long.parseLong(authentication.getToken().getSubject()));
        } catch (NumberFormatException exception) {
            throw new BadCredentialsException("invalid token subject");
        }
    }
}
