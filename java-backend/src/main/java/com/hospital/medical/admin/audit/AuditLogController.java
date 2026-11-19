package com.hospital.medical.admin.audit;

import java.util.Map;

import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

import com.hospital.medical.admin.common.PageResponse;

@RestController
@RequestMapping("/api/v1/audit-logs")
@PreAuthorize("hasRole('ADMIN')")
public class AuditLogController {

    private final AuditQueryService service;

    public AuditLogController(AuditQueryService service) {
        this.service = service;
    }

    @GetMapping
    public PageResponse<Map<String, Object>> list(
            @RequestParam(required = false) Long actorId,
            @RequestParam(required = false) String action,
            @RequestParam(required = false) String entityType,
            @RequestParam(required = false) String entityKey,
            @RequestParam(required = false) String patientId,
            @RequestParam(required = false) String visitId,
            @RequestParam(defaultValue = "50") int limit,
            @RequestParam(defaultValue = "0") int offset
    ) {
        return service.list(
                actorId, action, entityType, entityKey, patientId, visitId,
                Math.max(1, Math.min(limit, 500)), Math.max(0, offset)
        );
    }
}
