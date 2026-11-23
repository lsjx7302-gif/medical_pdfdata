package com.hospital.medical.admin.user;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyBoolean;
import static org.mockito.ArgumentMatchers.anyLong;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.ArgumentMatchers.isNull;
import static org.mockito.Mockito.doThrow;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.when;

import org.junit.jupiter.api.Test;
import org.springframework.dao.DuplicateKeyException;
import org.springframework.http.HttpStatus;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.web.server.ResponseStatusException;

import com.hospital.medical.admin.audit.AuditService;
import com.hospital.medical.admin.user.dto.CreateUserRequest;
import com.hospital.medical.admin.user.dto.ResetPasswordRequest;
import com.hospital.medical.admin.user.dto.UpdateUserRequest;
import com.hospital.medical.admin.user.dto.UserSummaryDto;
import com.hospital.medical.admin.user.dto.UserSummaryRow;

class UserAdminServiceTests {

    private final UserMapper mapper = mock(UserMapper.class);
    private final PasswordEncoder passwordEncoder = mock(PasswordEncoder.class);
    private final AuditService auditService = mock(AuditService.class);
    private final UserAdminService service =
            new UserAdminService(mapper, passwordEncoder, auditService);

    @Test
    void createEncodesPasswordAndAudits() {
        when(passwordEncoder.encode("secret123")).thenReturn("hash");
        when(mapper.selectByUsername("alice")).thenReturn(
                new AppUser(2L, "alice", "hash", "Alice", "VIEWER", true)
        );
        when(mapper.selectSummaryById(2L)).thenReturn(
                summary(2L, "alice", "Alice", "VIEWER", true)
        );

        UserSummaryDto created = service.create(
                new CreateUserRequest(" alice ", "secret123", "Alice", "viewer"),
                1L, "admin"
        );

        assertEquals("alice", created.username());
        assertEquals("VIEWER", created.role());
        verify(mapper).insertUser("alice", "hash", "Alice", "VIEWER");
        verify(auditService).record(
                eq(1L), eq("admin"), eq("USER_CREATE"), eq("APP_USER"),
                eq("alice"), isNull(), isNull(), isNull(), any()
        );
    }

    @Test
    void createRejectsDuplicateUsername() {
        when(passwordEncoder.encode(anyString())).thenReturn("hash");
        doThrow(new DuplicateKeyException("duplicate"))
                .when(mapper).insertUser(anyString(), anyString(), any(), anyString());

        ResponseStatusException exception = assertThrows(
                ResponseStatusException.class,
                () -> service.create(
                        new CreateUserRequest("alice", "secret123", "Alice", "VIEWER"),
                        1L, "admin"
                )
        );

        assertEquals(HttpStatus.CONFLICT, exception.getStatusCode());
    }

    @Test
    void createRejectsUnknownRoleBeforeWriting() {
        ResponseStatusException exception = assertThrows(
                ResponseStatusException.class,
                () -> service.create(
                        new CreateUserRequest("alice", "secret123", "Alice", "OWNER"),
                        1L, "admin"
                )
        );

        assertEquals(HttpStatus.BAD_REQUEST, exception.getStatusCode());
        verifyNoInteractions(mapper, passwordEncoder);
    }

    @Test
    void updateRejectsDemotingTheLastActiveAdmin() {
        when(mapper.selectSummaryById(1L)).thenReturn(
                summary(1L, "admin", "Admin", "ADMIN", true)
        );
        when(mapper.countActiveAdmins()).thenReturn(1L);

        ResponseStatusException exception = assertThrows(
                ResponseStatusException.class,
                () -> service.update(
                        1L,
                        new UpdateUserRequest(null, "VIEWER", null),
                        2L, "other-admin"
                )
        );

        assertEquals(HttpStatus.CONFLICT, exception.getStatusCode());
        verify(mapper, never()).updateProfile(anyLong(), any(), any(), anyBoolean());
    }

    @Test
    void updateRejectsDisablingTheLastActiveAdmin() {
        when(mapper.selectSummaryById(1L)).thenReturn(
                summary(1L, "admin", "Admin", "ADMIN", true)
        );
        when(mapper.countActiveAdmins()).thenReturn(1L);

        ResponseStatusException exception = assertThrows(
                ResponseStatusException.class,
                () -> service.update(
                        1L,
                        new UpdateUserRequest(null, null, false),
                        2L, "other-admin"
                )
        );

        assertEquals(HttpStatus.CONFLICT, exception.getStatusCode());
    }

    @Test
    void updateRejectsDisablingYourOwnAccount() {
        when(mapper.selectSummaryById(1L)).thenReturn(
                summary(1L, "admin", "Admin", "ADMIN", true)
        );
        when(mapper.countActiveAdmins()).thenReturn(2L);

        ResponseStatusException exception = assertThrows(
                ResponseStatusException.class,
                () -> service.update(
                        1L,
                        new UpdateUserRequest(null, null, false),
                        1L, "admin"
                )
        );

        assertEquals(HttpStatus.CONFLICT, exception.getStatusCode());
    }

    @Test
    void updateChangesRoleAndAudits() {
        UserSummaryRow before = summary(2L, "alice", "Alice", "VIEWER", true);
        UserSummaryRow after = summary(2L, "alice", "Alice", "REVIEWER", true);
        when(mapper.selectSummaryById(2L)).thenReturn(before, after);
        when(mapper.updateProfile(2L, "Alice", "REVIEWER", true)).thenReturn(1);

        UserSummaryDto updated = service.update(
                2L,
                new UpdateUserRequest(null, "REVIEWER", null),
                1L, "admin"
        );

        assertEquals("REVIEWER", updated.role());
        verify(auditService).record(
                eq(1L), eq("admin"), eq("USER_UPDATE"), eq("APP_USER"),
                eq("alice"), isNull(), isNull(), any(), any()
        );
    }

    @Test
    void resetPasswordEncodesAndAudits() {
        when(mapper.selectSummaryById(2L)).thenReturn(
                summary(2L, "alice", "Alice", "VIEWER", true)
        );
        when(passwordEncoder.encode("newsecret")).thenReturn("new-hash");
        when(mapper.updatePassword(2L, "new-hash")).thenReturn(1);

        service.resetPassword(
                2L, new ResetPasswordRequest("newsecret"), 1L, "admin"
        );

        verify(mapper).updatePassword(2L, "new-hash");
        verify(auditService).record(
                eq(1L), eq("admin"), eq("USER_PASSWORD_RESET"), eq("APP_USER"),
                eq("alice"), isNull(), isNull(), isNull(), any()
        );
    }

    private UserSummaryRow summary(
            long id, String username, String displayName,
            String role, boolean enabled
    ) {
        return new UserSummaryRow(
                id, username, displayName, role, enabled, null, null
        );
    }
}
