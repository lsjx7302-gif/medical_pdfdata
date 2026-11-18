package com.hospital.medical.admin.manualchange;

import java.util.Map;

import org.springframework.http.HttpStatus;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.security.oauth2.server.resource.authentication.JwtAuthenticationToken;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PatchMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.ResponseStatus;
import org.springframework.web.bind.annotation.RestController;

import com.hospital.medical.admin.common.CurrentActor;
import com.hospital.medical.admin.common.PageResponse;
import com.hospital.medical.admin.manualchange.dto.ManualChangePatchRequest;
import com.hospital.medical.admin.manualchange.dto.ManualChangeRequest;

import jakarta.validation.Valid;

@RestController
@RequestMapping("/api/v1/manual-changes")
@PreAuthorize("hasAnyRole('VIEWER','REVIEWER','ADMIN')")
public class ManualChangeController {

    private final ManualChangeService service;

    public ManualChangeController(ManualChangeService service) {
        this.service = service;
    }

    @GetMapping
    public PageResponse<Map<String, Object>> list(
            @RequestParam(required = false) String status,
            @RequestParam(required = false) String entityType,
            @RequestParam(required = false) String patientId,
            @RequestParam(required = false) String visitId,
            @RequestParam(defaultValue = "50") int limit,
            @RequestParam(defaultValue = "0") int offset
    ) {
        return service.list(
                status, entityType, patientId, visitId,
                clampLimit(limit), Math.max(0, offset)
        );
    }

    @GetMapping("/orphans")
    public PageResponse<Map<String, Object>> orphans(
            @RequestParam(required = false) String entityType,
            @RequestParam(required = false) String patientId,
            @RequestParam(required = false) String visitId,
            @RequestParam(defaultValue = "50") int limit,
            @RequestParam(defaultValue = "0") int offset
    ) {
        return service.list(
                "ORPHANED", entityType, patientId, visitId,
                clampLimit(limit), Math.max(0, offset)
        );
    }

    @GetMapping("/{id}")
    public Map<String, Object> get(@PathVariable long id) {
        return service.get(id);
    }

    @PostMapping
    @ResponseStatus(HttpStatus.CREATED)
    @PreAuthorize("hasAnyRole('REVIEWER','ADMIN')")
    public Map<String, Object> create(
            @Valid @RequestBody ManualChangeRequest request,
            JwtAuthenticationToken authentication
    ) {
        return service.create(
                request, CurrentActor.id(authentication), CurrentActor.name(authentication)
        );
    }

    @PatchMapping("/{id}")
    @PreAuthorize("hasAnyRole('REVIEWER','ADMIN')")
    public Map<String, Object> update(
            @PathVariable long id,
            @RequestBody ManualChangePatchRequest patch,
            JwtAuthenticationToken authentication
    ) {
        return service.update(
                id, patch, CurrentActor.id(authentication), CurrentActor.name(authentication)
        );
    }

    @PostMapping("/{id}/retire")
    @PreAuthorize("hasAnyRole('REVIEWER','ADMIN')")
    public Map<String, Object> retire(
            @PathVariable long id, JwtAuthenticationToken authentication
    ) {
        return service.retire(
                id, CurrentActor.id(authentication), CurrentActor.name(authentication)
        );
    }

    @PostMapping("/{id}/reapply")
    @PreAuthorize("hasAnyRole('REVIEWER','ADMIN')")
    public Map<String, Object> reapply(
            @PathVariable long id, JwtAuthenticationToken authentication
    ) {
        return service.reapply(
                id, CurrentActor.id(authentication), CurrentActor.name(authentication)
        );
    }

    private int clampLimit(int limit) {
        return Math.max(1, Math.min(limit, 500));
    }
}
