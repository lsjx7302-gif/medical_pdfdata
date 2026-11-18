package com.hospital.medical.admin.extraction;

import java.util.Map;

import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.security.oauth2.server.resource.authentication.JwtAuthenticationToken;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.multipart.MultipartFile;

import com.hospital.medical.admin.common.CurrentActor;

@RestController
@RequestMapping("/api/v1/extractions")
@PreAuthorize("hasAnyRole('VIEWER','REVIEWER','ADMIN')")
public class ExtractionController {

    private final ExtractionService extractionService;

    public ExtractionController(ExtractionService extractionService) {
        this.extractionService = extractionService;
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
}
