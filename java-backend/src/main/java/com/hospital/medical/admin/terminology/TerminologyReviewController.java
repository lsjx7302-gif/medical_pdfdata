package com.hospital.medical.admin.terminology;

import java.util.List;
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
import com.hospital.medical.admin.terminology.dto.ResolveTerminologyReviewRequest;

import jakarta.validation.Valid;

@RestController
@RequestMapping("/api/v1/terminology")
@PreAuthorize("hasAnyRole('VIEWER','REVIEWER','ADMIN')")
public class TerminologyReviewController {

    private final TerminologyReviewService service;

    public TerminologyReviewController(TerminologyReviewService service) {
        this.service = service;
    }

    @GetMapping("/reviews")
    public PageResponse<Map<String, Object>> list(
            @RequestParam(required = false) String status,
            @RequestParam(defaultValue = "50") int limit,
            @RequestParam(defaultValue = "0") int offset
    ) {
        return service.list(status, clampLimit(limit), Math.max(0, offset));
    }

    @GetMapping("/reviews/stats")
    public Map<String, Object> stats() {
        return service.stats();
    }

    @PostMapping("/reviews/enqueue-auto-approved")
    @PreAuthorize("hasRole('ADMIN')")
    public Map<String, Object> enqueueAutoApproved(
            JwtAuthenticationToken authentication
    ) {
        return service.enqueueAutoApproved(
                CurrentActor.id(authentication), CurrentActor.name(authentication)
        );
    }

    @GetMapping("/reviews/{id}")
    public Map<String, Object> get(@PathVariable long id) {
        return service.get(id);
    }

    @PostMapping("/reviews/{id}/resolve")
    @PreAuthorize("hasAnyRole('REVIEWER','ADMIN')")
    public Map<String, Object> resolve(
            @PathVariable long id,
            @Valid @RequestBody ResolveTerminologyReviewRequest request,
            JwtAuthenticationToken authentication
    ) {
        return service.resolve(
                id,
                request.status(),
                request.conceptId(),
                request.comment(),
                CurrentActor.id(authentication),
                CurrentActor.name(authentication)
        );
    }

    @GetMapping("/concepts")
    public List<Map<String, Object>> concepts(
            @RequestParam(required = false) String keyword,
            @RequestParam(defaultValue = "20") int limit
    ) {
        return service.searchConcepts(keyword, clampLimit(limit));
    }

    private int clampLimit(int limit) {
        return Math.max(1, Math.min(limit, 200));
    }
}
