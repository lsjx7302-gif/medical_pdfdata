package com.hospital.medical.admin.user;

import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;

import org.springframework.dao.DuplicateKeyException;
import org.springframework.http.HttpStatus;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.stereotype.Service;
import org.springframework.web.server.ResponseStatusException;

import com.hospital.medical.admin.audit.AuditService;
import com.hospital.medical.admin.user.dto.CreateUserRequest;
import com.hospital.medical.admin.user.dto.ResetPasswordRequest;
import com.hospital.medical.admin.user.dto.UpdateUserRequest;
import com.hospital.medical.admin.user.dto.UserSummaryDto;
import com.hospital.medical.admin.user.dto.UserSummaryRow;

/** Admin-only user lifecycle: create, assign role, enable/disable, reset password. */
@Service
public class UserAdminService {

    private static final Set<String> ROLES = Set.of("VIEWER", "REVIEWER", "ADMIN");

    private final UserMapper mapper;
    private final PasswordEncoder passwordEncoder;
    private final AuditService auditService;

    public UserAdminService(
            UserMapper mapper,
            PasswordEncoder passwordEncoder,
            AuditService auditService
    ) {
        this.mapper = mapper;
        this.passwordEncoder = passwordEncoder;
        this.auditService = auditService;
    }

    public List<UserSummaryDto> list() {
        return mapper.selectAll().stream().map(UserSummaryDto::from).toList();
    }

    public UserSummaryDto create(
            CreateUserRequest request, long actorId, String actorName
    ) {
        String username = requireText(request.username(), "username");
        String role = requireRole(request.role());
        String displayName = blankToNull(request.displayName());
        try {
            mapper.insertUser(
                    username,
                    passwordEncoder.encode(request.password()),
                    displayName,
                    role
            );
        } catch (DuplicateKeyException exception) {
            throw conflict("username already exists");
        }
        UserSummaryRow created = summaryByUsername(username);
        auditService.record(
                actorId, actorName, "USER_CREATE", "APP_USER", username,
                null, null, null, auditView(created)
        );
        return UserSummaryDto.from(created);
    }

    public UserSummaryDto update(
            long id, UpdateUserRequest request, long actorId, String actorName
    ) {
        UserSummaryRow before = requireSummary(id);
        String displayName = request.displayName() == null
                ? before.displayName()
                : blankToNull(request.displayName());
        String role = request.role() == null
                ? before.role()
                : requireRole(request.role());
        Boolean enabled = request.enabled() == null
                ? before.enabled()
                : request.enabled();

        boolean wasActiveAdmin = Boolean.TRUE.equals(before.enabled())
                && "ADMIN".equals(before.role());
        boolean staysActiveAdmin = Boolean.TRUE.equals(enabled)
                && "ADMIN".equals(role);
        if (wasActiveAdmin && !staysActiveAdmin
                && mapper.countActiveAdmins() <= 1) {
            throw conflict("cannot disable or demote the last active admin");
        }
        if (actorId == id && !Boolean.TRUE.equals(enabled)) {
            throw conflict("cannot disable your own account");
        }

        if (mapper.updateProfile(id, displayName, role, enabled) == 0) {
            throw new ResponseStatusException(HttpStatus.NOT_FOUND, "user not found");
        }
        UserSummaryRow after = requireSummary(id);
        auditService.record(
                actorId, actorName, "USER_UPDATE", "APP_USER", before.username(),
                null, null, auditView(before), auditView(after)
        );
        return UserSummaryDto.from(after);
    }

    public void resetPassword(
            long id, ResetPasswordRequest request, long actorId, String actorName
    ) {
        UserSummaryRow target = requireSummary(id);
        if (mapper.updatePassword(
                id, passwordEncoder.encode(request.newPassword())
        ) == 0) {
            throw new ResponseStatusException(HttpStatus.NOT_FOUND, "user not found");
        }
        auditService.record(
                actorId, actorName, "USER_PASSWORD_RESET", "APP_USER",
                target.username(), null, null, null,
                Map.of("username", target.username(), "password_reset", true)
        );
    }

    private UserSummaryRow summaryByUsername(String username) {
        AppUser user = mapper.selectByUsername(username);
        if (user == null || user.id() == null) {
            throw new IllegalStateException("created user cannot be read back");
        }
        UserSummaryRow row = mapper.selectSummaryById(user.id());
        if (row == null) {
            throw new IllegalStateException("created user has no summary row");
        }
        return row;
    }

    private UserSummaryRow requireSummary(long id) {
        UserSummaryRow row = mapper.selectSummaryById(id);
        if (row == null) {
            throw new ResponseStatusException(HttpStatus.NOT_FOUND, "user not found");
        }
        return row;
    }

    private String requireRole(String value) {
        String normalized = value == null
                ? "" : value.trim().toUpperCase(Locale.ROOT);
        if (!ROLES.contains(normalized)) {
            throw new ResponseStatusException(
                    HttpStatus.BAD_REQUEST, "role must be VIEWER, REVIEWER or ADMIN"
            );
        }
        return normalized;
    }

    private String requireText(String value, String field) {
        if (value == null || value.isBlank()) {
            throw new ResponseStatusException(
                    HttpStatus.BAD_REQUEST, field + " is required"
            );
        }
        return value.trim();
    }

    private String blankToNull(String value) {
        return value == null || value.isBlank() ? null : value.trim();
    }

    private Map<String, Object> auditView(UserSummaryRow row) {
        Map<String, Object> view = new LinkedHashMap<>();
        view.put("id", row.id());
        view.put("username", row.username());
        view.put("display_name", row.displayName());
        view.put("role", row.role());
        view.put("enabled", row.enabled());
        return view;
    }

    private ResponseStatusException conflict(String message) {
        return new ResponseStatusException(HttpStatus.CONFLICT, message);
    }
}
