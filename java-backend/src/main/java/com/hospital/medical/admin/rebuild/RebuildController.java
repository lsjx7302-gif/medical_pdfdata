package com.hospital.medical.admin.rebuild;

import java.util.Map;

import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.security.oauth2.server.resource.authentication.JwtAuthenticationToken;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

import com.hospital.medical.admin.common.CurrentActor;
import com.hospital.medical.admin.common.PageResponse;
import com.hospital.medical.admin.rebuild.dto.RebuildRequest;

@RestController
@RequestMapping("/api/v1")
@PreAuthorize("hasAnyRole('VIEWER','REVIEWER','ADMIN')")
public class RebuildController {

    private final RebuildService rebuildService;

    public RebuildController(RebuildService rebuildService) {
        this.rebuildService = rebuildService;
    }

    @PostMapping("/visits/{visitId}/rebuild")
    @PreAuthorize("hasAnyRole('REVIEWER','ADMIN')")
    public Map<String, Object> rebuild(
            @PathVariable String visitId,
            @RequestBody(required = false) RebuildRequest request,
            JwtAuthenticationToken authentication
    ) {
        return rebuildService.rebuildVisit(
                visitId,
                CurrentActor.id(authentication),
                CurrentActor.name(authentication),
                request == null ? null : request.reviewTaskId(),
                request == null || request.comment() == null ? "" : request.comment()
        );
    }

    @GetMapping("/rebuild-jobs")
    public PageResponse<Map<String, Object>> list(
            @RequestParam(required = false) String visitId,
            @RequestParam(required = false) String status,
            @RequestParam(defaultValue = "50") int limit,
            @RequestParam(defaultValue = "0") int offset
    ) {
        return rebuildService.listJobs(
                visitId, status,
                Math.max(1, Math.min(limit, 500)), Math.max(0, offset)
        );
    }

    @GetMapping("/rebuild-jobs/{jobId}")
    public Map<String, Object> job(@PathVariable String jobId) {
        return rebuildService.getJob(jobId);
    }
}
