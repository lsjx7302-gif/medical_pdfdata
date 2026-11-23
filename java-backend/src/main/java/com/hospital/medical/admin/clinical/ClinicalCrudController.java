package com.hospital.medical.admin.clinical;

import java.util.Map;

import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.security.oauth2.server.resource.authentication.JwtAuthenticationToken;
import org.springframework.web.bind.annotation.DeleteMapping;
import org.springframework.web.bind.annotation.PatchMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

import com.fasterxml.jackson.databind.JsonNode;
import com.hospital.medical.admin.common.CurrentActor;

/**
 * Business-facing CRUD for clinical rows. Every write is stored as a
 * manual_change and (by default) rebuilds its visit so the effective data is
 * visible immediately. Report tables are never edited directly.
 */
@RestController
@RequestMapping("/api/v1")
@PreAuthorize("hasAnyRole('REVIEWER','ADMIN')")
public class ClinicalCrudController {

    private final ClinicalCrudService service;

    public ClinicalCrudController(ClinicalCrudService service) {
        this.service = service;
    }

    @PatchMapping("/clinical/blood-pressures/{bpId}")
    public Map<String, Object> updateBloodPressure(
            @PathVariable String bpId,
            @RequestBody JsonNode payload,
            @RequestParam(defaultValue = "true") boolean rebuild,
            @RequestParam(required = false) String comment,
            JwtAuthenticationToken authentication
    ) {
        return service.updateBloodPressure(
                bpId, payload, comment, rebuild,
                CurrentActor.id(authentication), CurrentActor.name(authentication)
        );
    }

    @DeleteMapping("/clinical/blood-pressures/{bpId}")
    public Map<String, Object> deleteBloodPressure(
            @PathVariable String bpId,
            @RequestParam(defaultValue = "true") boolean rebuild,
            @RequestParam(required = false) String comment,
            JwtAuthenticationToken authentication
    ) {
        return service.deleteBloodPressure(
                bpId, comment, rebuild,
                CurrentActor.id(authentication), CurrentActor.name(authentication)
        );
    }

    @PostMapping("/visits/{visitId}/blood-pressures")
    public Map<String, Object> appendBloodPressure(
            @PathVariable String visitId,
            @RequestBody JsonNode payload,
            @RequestParam(defaultValue = "true") boolean rebuild,
            @RequestParam(required = false) String comment,
            JwtAuthenticationToken authentication
    ) {
        return service.appendBloodPressure(
                visitId, payload, comment, rebuild,
                CurrentActor.id(authentication), CurrentActor.name(authentication)
        );
    }

    @PatchMapping("/clinical/diagnoses/{diagnosisId}")
    public Map<String, Object> updateDiagnosis(
            @PathVariable String diagnosisId,
            @RequestBody JsonNode payload,
            @RequestParam(defaultValue = "true") boolean rebuild,
            @RequestParam(required = false) String comment,
            JwtAuthenticationToken authentication
    ) {
        return service.updateDiagnosis(
                diagnosisId, payload, comment, rebuild,
                CurrentActor.id(authentication), CurrentActor.name(authentication)
        );
    }

    @DeleteMapping("/clinical/diagnoses/{diagnosisId}")
    public Map<String, Object> deleteDiagnosis(
            @PathVariable String diagnosisId,
            @RequestParam(defaultValue = "true") boolean rebuild,
            @RequestParam(required = false) String comment,
            JwtAuthenticationToken authentication
    ) {
        return service.deleteDiagnosis(
                diagnosisId, comment, rebuild,
                CurrentActor.id(authentication), CurrentActor.name(authentication)
        );
    }

    @PostMapping("/visits/{visitId}/diagnoses")
    public Map<String, Object> appendDiagnosis(
            @PathVariable String visitId,
            @RequestBody JsonNode payload,
            @RequestParam(defaultValue = "true") boolean rebuild,
            @RequestParam(required = false) String comment,
            JwtAuthenticationToken authentication
    ) {
        return service.appendDiagnosis(
                visitId, payload, comment, rebuild,
                CurrentActor.id(authentication), CurrentActor.name(authentication)
        );
    }

    @PatchMapping("/clinical/labs/{labId}")
    public Map<String, Object> updateLab(
            @PathVariable long labId,
            @RequestBody JsonNode payload,
            @RequestParam(defaultValue = "true") boolean rebuild,
            @RequestParam(required = false) String comment,
            JwtAuthenticationToken authentication
    ) {
        return service.updateLab(
                labId, payload, comment, rebuild,
                CurrentActor.id(authentication), CurrentActor.name(authentication)
        );
    }

    @DeleteMapping("/clinical/labs/{labId}")
    public Map<String, Object> deleteLab(
            @PathVariable long labId,
            @RequestParam(defaultValue = "true") boolean rebuild,
            @RequestParam(required = false) String comment,
            JwtAuthenticationToken authentication
    ) {
        return service.deleteLab(
                labId, comment, rebuild,
                CurrentActor.id(authentication), CurrentActor.name(authentication)
        );
    }

    @PostMapping("/visits/{visitId}/labs")
    public Map<String, Object> appendLab(
            @PathVariable String visitId,
            @RequestBody JsonNode payload,
            @RequestParam(defaultValue = "true") boolean rebuild,
            @RequestParam(required = false) String comment,
            JwtAuthenticationToken authentication
    ) {
        return service.appendLab(
                visitId, payload, comment, rebuild,
                CurrentActor.id(authentication), CurrentActor.name(authentication)
        );
    }

    @PatchMapping("/clinical/events/{eventId}")
    public Map<String, Object> updateEvent(
            @PathVariable String eventId,
            @RequestBody JsonNode payload,
            @RequestParam(defaultValue = "true") boolean rebuild,
            @RequestParam(required = false) String comment,
            JwtAuthenticationToken authentication
    ) {
        return service.updateEvent(
                eventId, payload, comment, rebuild,
                CurrentActor.id(authentication), CurrentActor.name(authentication)
        );
    }

    @DeleteMapping("/clinical/events/{eventId}")
    public Map<String, Object> deleteEvent(
            @PathVariable String eventId,
            @RequestParam(defaultValue = "true") boolean rebuild,
            @RequestParam(required = false) String comment,
            JwtAuthenticationToken authentication
    ) {
        return service.deleteEvent(
                eventId, comment, rebuild,
                CurrentActor.id(authentication), CurrentActor.name(authentication)
        );
    }

    @PatchMapping("/clinical/patients/{patientId}")
    public Map<String, Object> updatePatient(
            @PathVariable String patientId,
            @RequestBody JsonNode payload,
            @RequestParam(defaultValue = "true") boolean rebuild,
            @RequestParam(required = false) String visitId,
            @RequestParam(required = false) String comment,
            JwtAuthenticationToken authentication
    ) {
        return service.updatePatient(
                patientId, visitId, payload, comment, rebuild,
                CurrentActor.id(authentication), CurrentActor.name(authentication)
        );
    }
}
