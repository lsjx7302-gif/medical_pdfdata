package com.hospital.medical.admin.user;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.security.SecureRandom;
import java.time.LocalDateTime;
import java.util.Base64;
import java.util.HexFormat;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.security.authentication.BadCredentialsException;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.stereotype.Service;

import com.hospital.medical.admin.security.JwtService;
import com.hospital.medical.admin.user.dto.RefreshTokenRow;
import com.hospital.medical.admin.user.dto.TokenResponse;
import com.hospital.medical.admin.user.dto.UserDto;

@Service
public class AuthService {

    private static final SecureRandom RANDOM = new SecureRandom();
    private static final long DEFAULT_REFRESH_TTL_SECONDS = 30L * 24 * 60 * 60;

    private final UserMapper users;
    private final PasswordEncoder passwordEncoder;
    private final JwtService jwtService;
    private final RefreshTokenMapper refreshTokens;
    private final long refreshTtlSeconds;

    public AuthService(
            UserMapper users,
            PasswordEncoder passwordEncoder,
            JwtService jwtService,
            RefreshTokenMapper refreshTokens,
            @Value("${medical.admin.refresh-token-ttl-seconds:2592000}")
            long refreshTtlSeconds
    ) {
        this.users = users;
        this.passwordEncoder = passwordEncoder;
        this.jwtService = jwtService;
        this.refreshTokens = refreshTokens;
        this.refreshTtlSeconds = refreshTtlSeconds > 0
                ? refreshTtlSeconds : DEFAULT_REFRESH_TTL_SECONDS;
    }

    public TokenResponse login(String username, String password) {
        AppUser user = users.selectByUsername(username);
        if (user == null) {
            throw new BadCredentialsException("invalid credentials");
        }

        if (!user.enabled() || !passwordEncoder.matches(password, user.passwordHash())) {
            throw new BadCredentialsException("invalid credentials");
        }

        users.touchLastLogin(user.id());
        return tokenResponse(user, issueRefreshToken(user));
    }

    /**
     * Rotate a refresh token. The conditional revoke is the atomic step: if two
     * requests race, only one update affects a row.
     */
    public TokenResponse refresh(String refreshToken) {
        String token = requireToken(refreshToken);
        String hash = hash(token);
        RefreshTokenRow row = refreshTokens.selectByHash(hash);
        if (row == null) {
            throw invalidRefresh();
        }

        if (row.revoked() || !row.expiresAt().isAfter(LocalDateTime.now())) {
            refreshTokens.revoke(hash);
            throw invalidRefresh();
        }
        AppUser user = users.selectById(row.userId());
        if (user == null) {
            throw invalidRefresh();
        }
        if (!user.enabled()) {
            refreshTokens.revoke(hash);
            throw invalidRefresh();
        }
        if (refreshTokens.revokeActive(hash) != 1) {
            throw invalidRefresh();
        }
        return tokenResponse(user, issueRefreshToken(user));
    }

    public void logout(String refreshToken) {
        if (refreshToken == null || refreshToken.isBlank()) {
            return;
        }
        refreshTokens.revoke(hash(refreshToken.trim()));
    }

    public UserDto currentUser(long userId) {
        AppUser user = users.selectById(userId);
        if (user == null) {
            throw new BadCredentialsException("user not found");
        }
        return UserDto.from(user);
    }

    private TokenResponse tokenResponse(AppUser user, IssuedRefreshToken refresh) {
        return new TokenResponse(
                jwtService.issue(user),
                "Bearer",
                jwtService.ttlSeconds(),
                refresh.token(),
                refresh.ttlSeconds(),
                UserDto.from(user)
        );
    }

    private IssuedRefreshToken issueRefreshToken(AppUser user) {
        String token = newToken();
        LocalDateTime expiresAt = LocalDateTime.now().plusSeconds(refreshTtlSeconds);
        refreshTokens.insertToken(
                user.id(), hash(token), java.sql.Timestamp.valueOf(expiresAt)
        );
        return new IssuedRefreshToken(token, refreshTtlSeconds);
    }

    private String requireToken(String refreshToken) {
        if (refreshToken == null || refreshToken.isBlank()) {
            throw invalidRefresh();
        }
        return refreshToken.trim();
    }

    private String newToken() {
        byte[] bytes = new byte[32];
        RANDOM.nextBytes(bytes);
        return Base64.getUrlEncoder().withoutPadding().encodeToString(bytes);
    }

    private String hash(String token) {
        try {
            MessageDigest digest = MessageDigest.getInstance("SHA-256");
            return HexFormat.of().formatHex(
                    digest.digest(token.getBytes(StandardCharsets.UTF_8))
            );
        } catch (NoSuchAlgorithmException exception) {
            throw new IllegalStateException("SHA-256 is not available", exception);
        }
    }

    private BadCredentialsException invalidRefresh() {
        return new BadCredentialsException("invalid refresh token");
    }

    private record IssuedRefreshToken(String token, long ttlSeconds) {
    }
}
