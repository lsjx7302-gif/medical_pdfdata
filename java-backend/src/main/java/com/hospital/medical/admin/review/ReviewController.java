package com.hospital.medical.admin.review;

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

import com.hospital.medical.admin.common.PageResponse;
import com.hospital.medical.admin.review.dto.CommentRequest;
import com.hospital.medical.admin.review.dto.ResolveReviewRequest;

import jakarta.validation.Valid;

@RestController
@RequestMapping("/api/v1/reviews")
@PreAuthorize("hasAnyRole('VIEWER','REVIEWER','ADMIN')")
public class ReviewController {

    private final ReviewTaskService taskService;
    private final ReviewSyncService syncService;

    public ReviewController(ReviewTaskService taskService, ReviewSyncService syncService) {
        this.taskService = taskService;
        this.syncService = syncService;
    }

    @GetMapping
    public PageResponse<Map<String, Object>> list(
            @RequestParam(required = false) String status,
            @RequestParam(required = false) String taskType,
            @RequestParam(required = false) String patientId,
            @RequestParam(required = false) String visitId,
            @RequestParam(defaultValue = "50") int limit,
            @RequestParam(defaultValue = "0") int offset
    ) {
        return taskService.list(
                status, taskType, patientId, visitId,
                clampLimit(limit), Math.max(0, offset)
        );
    }

    @GetMapping("/stats")
    public Map<String, Object> stats() {
        return taskService.stats();
    }

    @GetMapping("/{id}")
    public Map<String, Object> get(@PathVariable long id) {
        return taskService.get(id);
    }

    @GetMapping("/{id}/context")
    public Map<String, Object> context(@PathVariable long id) {
        return taskService.context(id);
    }

    @PostMapping("/sync")
    @PreAuthorize("hasRole('ADMIN')")
    public ReviewSyncService.SyncResult sync() {
        return syncService.syncAll();
    }

    @PostMapping("/{id}/claim")
    @PreAuthorize("hasAnyRole('REVIEWER','ADMIN')")
    public Map<String, Object> claim(
            @PathVariable long id, JwtAuthenticationToken authentication
    ) {
        return taskService.claim(id, actorId(authentication), actorName(authentication));
    }

    @PostMapping("/{id}/resolve")
    @PreAuthorize("hasAnyRole('REVIEWER','ADMIN')")
    public Map<String, Object> resolve(
            @PathVariable long id,
            @Valid @RequestBody ResolveReviewRequest request,
            JwtAuthenticationToken authentication
    ) {
        if (request.correction() != null) {
            return taskService.resolveWithCorrection(
                    id,
                    actorId(authentication),
                    actorName(authentication),
                    request.resolution(),
                    request.comment() == null ? "" : request.comment(),
                    request.correction()
            );
        }
        return taskService.resolve(
                id,
                actorId(authentication),
                actorName(authentication),
                request.resolution(),
                request.comment() == null ? "" : request.comment()
        );
    }

    @PostMapping("/{id}/dismiss")
    @PreAuthorize("hasAnyRole('REVIEWER','ADMIN')")
    public Map<String, Object> dismiss(
            @PathVariable long id,
            @RequestBody(required = false) CommentRequest request,
            JwtAuthenticationToken authentication
    ) {
        return taskService.dismiss(
                id,
                actorId(authentication),
                actorName(authentication),
                request == null || request.comment() == null ? "" : request.comment()
        );
    }

    @PostMapping("/{id}/reopen")
    @PreAuthorize("hasAnyRole('REVIEWER','ADMIN')")
    public Map<String, Object> reopen(
            @PathVariable long id,
            @RequestBody(required = false) CommentRequest request,
            JwtAuthenticationToken authentication
    ) {
        return taskService.reopen(
                id,
                actorId(authentication),
                actorName(authentication),
                request == null || request.comment() == null ? "" : request.comment()
        );
    }

    @PostMapping("/{id}/comment")
    @PreAuthorize("hasAnyRole('REVIEWER','ADMIN')")
    public Map<String, Object> comment(
            @PathVariable long id,
            @RequestBody CommentRequest request,
            JwtAuthenticationToken authentication
    ) {
        return taskService.comment(
                id,
                actorId(authentication),
                request.comment() == null ? "" : request.comment()
        );
    }

    private long actorId(JwtAuthenticationToken authentication) {
        return Long.parseLong(authentication.getToken().getSubject());
    }

    private String actorName(JwtAuthenticationToken authentication) {
        String name = authentication.getToken().getClaimAsString("username");
        return name == null ? "" : name;
    }

    private int clampLimit(int limit) {
        return Math.max(1, Math.min(limit, 500));
    }
}
