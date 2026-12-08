package com.hospital.medical.admin.clinical;

import java.util.List;
import java.util.Map;

import org.springframework.http.HttpStatus;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.server.ResponseStatusException;

import com.hospital.medical.admin.common.PageResponse;

@RestController
@RequestMapping("/api/v1/patients")
@PreAuthorize("hasAnyRole('VIEWER','REVIEWER','ADMIN')")
public class PatientController {

    private final ClinicalQueryService queryService;

    public PatientController(ClinicalQueryService queryService) {
        this.queryService = queryService;
    }

    @GetMapping
    public PageResponse<Map<String, Object>> list(
            @RequestParam(defaultValue = "50") int limit,
            @RequestParam(defaultValue = "0") int offset,
            @RequestParam(required = false) String q
    ) {
        return queryService.listPatients(
                clampLimit(limit), Math.max(0, offset), q
        );
    }

    @GetMapping("/{patientId}")
    public Map<String, Object> detail(@PathVariable String patientId) {
        Map<String, Object> detail = queryService.patientDetail(patientId);
        if (detail == null) {
            throw new ResponseStatusException(HttpStatus.NOT_FOUND, "patient not found");
        }
        return detail;
    }

    @GetMapping("/{patientId}/visits")
    public List<Map<String, Object>> visits(@PathVariable String patientId) {
        requirePatient(patientId);
        return queryService.listVisitsForPatient(patientId);
    }

    @GetMapping("/{patientId}/report-rows")
    public Map<String, Object> reportRows(@PathVariable String patientId) {
        requirePatient(patientId);
        return queryService.reportRows(patientId);
    }

    private void requirePatient(String patientId) {
        if (!queryService.patientExists(patientId)) {
            throw new ResponseStatusException(HttpStatus.NOT_FOUND, "patient not found");
        }
    }

    private int clampLimit(int limit) {
        return Math.max(1, Math.min(limit, 500));
    }
}
