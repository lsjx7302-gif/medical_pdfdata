package com.hospital.medical.admin.clinical.web;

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

import com.hospital.medical.admin.clinical.query.ClinicalQueryService;
import com.hospital.medical.admin.common.PageResponse;

@RestController
@RequestMapping("/api/v1/visits")
@PreAuthorize("hasAnyRole('VIEWER','REVIEWER','ADMIN')")
public class VisitController {

    private final ClinicalQueryService queryService;

    public VisitController(ClinicalQueryService queryService) {
        this.queryService = queryService;
    }

    @GetMapping
    public PageResponse<Map<String, Object>> list(
            @RequestParam(defaultValue = "50") int limit,
            @RequestParam(defaultValue = "0") int offset,
            @RequestParam(required = false) String patientId
    ) {
        return queryService.listVisits(
                clampLimit(limit), Math.max(0, offset), patientId
        );
    }

    @GetMapping("/{visitId}")
    public Map<String, Object> detail(@PathVariable String visitId) {
        Map<String, Object> detail = queryService.visitDetail(visitId);
        if (detail == null) {
            throw new ResponseStatusException(HttpStatus.NOT_FOUND, "visit not found");
        }
        return detail;
    }

    @GetMapping("/{visitId}/events")
    public List<Map<String, Object>> events(@PathVariable String visitId) {
        requireVisit(visitId);
        return queryService.events(visitId);
    }

    @GetMapping("/{visitId}/blood-pressure")
    public List<Map<String, Object>> bloodPressure(@PathVariable String visitId) {
        requireVisit(visitId);
        return queryService.bloodPressure(visitId);
    }

    @GetMapping("/{visitId}/diagnoses")
    public List<Map<String, Object>> diagnoses(@PathVariable String visitId) {
        requireVisit(visitId);
        return queryService.diagnoses(visitId);
    }

    @GetMapping("/{visitId}/labs")
    public List<Map<String, Object>> labs(@PathVariable String visitId) {
        requireVisit(visitId);
        return queryService.labs(visitId);
    }

    @GetMapping("/{visitId}/report-rows")
    public Map<String, Object> reportRows(@PathVariable String visitId) {
        requireVisit(visitId);
        return queryService.reportRowsForVisit(visitId);
    }

    @GetMapping("/{visitId}/source-documents")
    public List<Map<String, Object>> sourceDocuments(@PathVariable String visitId) {
        requireVisit(visitId);
        return queryService.sourceDocuments(visitId);
    }

    @GetMapping("/{visitId}/archive-status")
    public Map<String, Object> archiveStatus(@PathVariable String visitId) {
        requireVisit(visitId);
        return queryService.archiveStatus(visitId);
    }

    private void requireVisit(String visitId) {
        if (!queryService.visitExists(visitId)) {
            throw new ResponseStatusException(HttpStatus.NOT_FOUND, "visit not found");
        }
    }

    private int clampLimit(int limit) {
        return Math.max(1, Math.min(limit, 500));
    }
}
