package com.hospital.medical.admin.extraction;

import java.util.Map;

import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.security.oauth2.server.resource.authentication.JwtAuthenticationToken;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.multipart.MultipartFile;

import com.hospital.medical.admin.common.CurrentActor;
import com.hospital.medical.admin.common.PageResponse;

@RestController
@RequestMapping("/api/v1/extractions")
@PreAuthorize("hasAnyRole('VIEWER','REVIEWER','ADMIN')")
public class ExtractionController {

    private final ExtractionService extractionService;

    public ExtractionController(ExtractionService extractionService) {
        this.extractionService = extractionService;
    }

    @GetMapping
    public PageResponse<Map<String, Object>> list(
            @RequestParam(required = false) String status,
            @RequestParam(required = false) String patientId,
            @RequestParam(required = false) String visitId,
            @RequestParam(required = false) String q,
            @RequestParam(defaultValue = "50") int limit,
            @RequestParam(defaultValue = "0") int offset
    ) {
        return extractionService.listJobs(
                clampLimit(limit), Math.max(0, offset),
                status, patientId, visitId, q
        );
    }

    @GetMapping("/{jobId}")
    public Map<String, Object> detail(@PathVariable String jobId) {
        return extractionService.jobDetail(jobId);
    }

    @PostMapping
    @PreAuthorize("hasAnyRole('REVIEWER','ADMIN')")
    public Map<String, Object> extract(
            @RequestParam("file") MultipartFile file,
            @RequestParam(required = false) String mode,
            @RequestParam(required = false) Boolean bpLlm,
            JwtAuthenticationToken authentication
    ) {
        return extractionService.extract(
                file,
                mode,
                bpLlm,
                CurrentActor.id(authentication),
                CurrentActor.name(authentication)
        );
    }

    private int clampLimit(int limit) {
        return Math.max(1, Math.min(limit, 500));
    }
}
