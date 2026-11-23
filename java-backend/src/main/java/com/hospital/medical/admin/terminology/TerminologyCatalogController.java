package com.hospital.medical.admin.terminology;

import java.util.Map;

import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.security.oauth2.server.resource.authentication.JwtAuthenticationToken;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import com.hospital.medical.admin.common.CurrentActor;

@RestController
@RequestMapping("/api/v1/terminology/catalog")
@PreAuthorize("hasRole('ADMIN')")
public class TerminologyCatalogController {

    private final TerminologyCatalogService service;

    public TerminologyCatalogController(TerminologyCatalogService service) {
        this.service = service;
    }

    @PostMapping("/import")
    public Map<String, Object> importCatalog(JwtAuthenticationToken authentication) {
        return service.importCatalog(
                CurrentActor.id(authentication),
                CurrentActor.name(authentication)
        );
    }
}
