package com.hospital.medical.admin.user;

import java.util.List;

import org.springframework.http.HttpStatus;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.security.oauth2.server.resource.authentication.JwtAuthenticationToken;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PatchMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.ResponseStatus;
import org.springframework.web.bind.annotation.RestController;

import com.hospital.medical.admin.common.CurrentActor;
import com.hospital.medical.admin.user.dto.CreateUserRequest;
import com.hospital.medical.admin.user.dto.ResetPasswordRequest;
import com.hospital.medical.admin.user.dto.UpdateUserRequest;
import com.hospital.medical.admin.user.dto.UserSummaryDto;

import jakarta.validation.Valid;

@RestController
@RequestMapping("/api/v1/users")
@PreAuthorize("hasRole('ADMIN')")
public class UserAdminController {

    private final UserAdminService service;

    public UserAdminController(UserAdminService service) {
        this.service = service;
    }

    @GetMapping
    public List<UserSummaryDto> list() {
        return service.list();
    }

    @PostMapping
    @ResponseStatus(HttpStatus.CREATED)
    public UserSummaryDto create(
            @Valid @RequestBody CreateUserRequest request,
            JwtAuthenticationToken authentication
    ) {
        return service.create(
                request,
                CurrentActor.id(authentication),
                CurrentActor.name(authentication)
        );
    }

    @PatchMapping("/{id}")
    public UserSummaryDto update(
            @PathVariable long id,
            @Valid @RequestBody UpdateUserRequest request,
            JwtAuthenticationToken authentication
    ) {
        return service.update(
                id,
                request,
                CurrentActor.id(authentication),
                CurrentActor.name(authentication)
        );
    }

    @PostMapping("/{id}/reset-password")
    @ResponseStatus(HttpStatus.NO_CONTENT)
    public void resetPassword(
            @PathVariable long id,
            @Valid @RequestBody ResetPasswordRequest request,
            JwtAuthenticationToken authentication
    ) {
        service.resetPassword(
                id,
                request,
                CurrentActor.id(authentication),
                CurrentActor.name(authentication)
        );
    }
}
