package com.hospital.medical.admin.user;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyLong;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

import java.time.LocalDateTime;

import org.junit.jupiter.api.Test;
import org.springframework.security.authentication.BadCredentialsException;
import org.springframework.security.crypto.password.PasswordEncoder;

import com.hospital.medical.admin.security.JwtService;
import com.hospital.medical.admin.user.dto.RefreshTokenRow;
import com.hospital.medical.admin.user.dto.TokenResponse;

class AuthServiceTests {

    private final UserMapper users = mock(UserMapper.class);
    private final PasswordEncoder passwordEncoder = mock(PasswordEncoder.class);
    private final JwtService jwtService = mock(JwtService.class);
    private final RefreshTokenMapper refreshTokens = mock(RefreshTokenMapper.class);
    private final AuthService authService = new AuthService(
            users, passwordEncoder, jwtService, refreshTokens, 2592000L
    );

    private static final AppUser USER = new AppUser(
            1L, "admin", "hash", "管理员", "ADMIN", true
    );

    @Test
    void loginReturnsTokenForValidCredentials() {
        when(users.selectByUsername("admin")).thenReturn(USER);
        when(passwordEncoder.matches("secret", "hash")).thenReturn(true);
        when(jwtService.issue(USER)).thenReturn("token");
        when(jwtService.ttlSeconds()).thenReturn(3600L);

        TokenResponse response = authService.login("admin", "secret");

        assertEquals("token", response.accessToken());
        assertEquals("Bearer", response.tokenType());
        assertEquals(3600L, response.expiresIn());
        assertNotNull(response.refreshToken());
        assertEquals(2592000L, response.refreshExpiresIn());
        assertEquals("ADMIN", response.user().role());
        verify(users).touchLastLogin(1L);
        verify(refreshTokens).insertToken(eq(1L), anyString(), any());
    }

    @Test
    void loginRejectsWrongPassword() {
        when(users.selectByUsername("admin")).thenReturn(USER);
        when(passwordEncoder.matches("wrong", "hash")).thenReturn(false);

        assertThrows(
                BadCredentialsException.class,
                () -> authService.login("admin", "wrong")
        );
        verify(users, never()).touchLastLogin(anyLong());
    }

    @Test
    void loginRejectsDisabledUser() {
        AppUser disabled = new AppUser(2L, "disabled", "hash", "停用", "VIEWER", false);
        when(users.selectByUsername("disabled")).thenReturn(disabled);
        when(passwordEncoder.matches("secret", "hash")).thenReturn(true);

        assertThrows(
                BadCredentialsException.class,
                () -> authService.login("disabled", "secret")
        );
    }

    @Test
    void currentUserReturnsUserDto() {
        when(users.selectById(1L)).thenReturn(USER);

        assertEquals("admin", authService.currentUser(1L).username());
    }

    @Test
    void refreshRotatesAnActiveToken() {
        when(refreshTokens.selectByHash(anyString())).thenReturn(
                new RefreshTokenRow(
                        9L, 1L, LocalDateTime.now().plusSeconds(60), false
                )
        );
        when(users.selectById(1L)).thenReturn(USER);
        when(refreshTokens.revokeActive(anyString())).thenReturn(1);
        when(jwtService.issue(USER)).thenReturn("new-access");
        when(jwtService.ttlSeconds()).thenReturn(3600L);

        TokenResponse response = authService.refresh("old-refresh-token");

        assertEquals("new-access", response.accessToken());
        assertNotNull(response.refreshToken());
        verify(refreshTokens).revokeActive(anyString());
        verify(refreshTokens).insertToken(eq(1L), anyString(), any());
    }

    @Test
    void refreshRejectsExpiredTokenAndRevokesIt() {
        when(refreshTokens.selectByHash(anyString())).thenReturn(
                new RefreshTokenRow(
                        9L, 1L, LocalDateTime.now().minusSeconds(1), false
                )
        );

        assertThrows(
                BadCredentialsException.class,
                () -> authService.refresh("expired-token")
        );
        verify(refreshTokens).revoke(anyString());
        verify(users, never()).selectById(anyLong());
    }

    @Test
    void refreshRejectsUnknownToken() {
        when(refreshTokens.selectByHash(anyString())).thenReturn(null);

        assertThrows(
                BadCredentialsException.class,
                () -> authService.refresh("unknown-token")
        );
    }

    @Test
    void logoutRevokesTheProvidedToken() {
        authService.logout("refresh-token");

        verify(refreshTokens).revoke(anyString());
    }
}
