package com.hospital.medical.admin.clinical;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.argThat;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.ArgumentMatchers.isNull;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.when;

import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

import org.junit.jupiter.api.Test;
import org.springframework.http.HttpStatus;
import org.springframework.web.server.ResponseStatusException;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.ObjectNode;
import com.hospital.medical.admin.manualchange.ManualChangeMapper;
import com.hospital.medical.admin.manualchange.ManualChangeService;
import com.hospital.medical.admin.manualchange.dto.ManualChangePatchRequest;
import com.hospital.medical.admin.manualchange.dto.ManualChangeRequest;
import com.hospital.medical.admin.rebuild.RebuildService;

class ClinicalCrudServiceTests {

    private final ClinicalQueryMapper queryMapper = mock(ClinicalQueryMapper.class);
    private final ManualChangeMapper changeMapper = mock(ManualChangeMapper.class);
    private final ManualChangeService manualChangeService = mock(ManualChangeService.class);
    private final RebuildService rebuildService = mock(RebuildService.class);
    private final ObjectMapper objectMapper = new ObjectMapper();
    private final ClinicalCrudService service = new ClinicalCrudService(
            queryMapper, changeMapper, manualChangeService, rebuildService, objectMapper
    );

    @Test
    void updateBloodPressureCreatesChangeAndRebuilds() {
        when(queryMapper.selectBloodPressureById("BP-1")).thenReturn(row(
                "bp_id", "BP-1", "patient_id", "P-1", "visit_id", "V-1"
        ));
        when(changeMapper.selectActiveForEntity("BP", "BP-1")).thenReturn(null);
        when(manualChangeService.create(
                any(ManualChangeRequest.class), eq(1L), eq("reviewer")
        )).thenReturn(change(7L));
        when(rebuildService.rebuildVisit("V-1", 1L, "reviewer", null, "fix"))
                .thenReturn(Map.<String, Object>of("status", "SUCCESS"));
        when(manualChangeService.get(7L)).thenReturn(change(7L));

        Map<String, Object> result = service.updateBloodPressure(
                "BP-1", payload("systolic", "120"), "fix", true, 1L, "reviewer"
        );

        assertEquals("SUCCESS", ((Map<?, ?>) result.get("rebuild")).get("status"));
        verify(manualChangeService).create(argThat(request ->
                "BP".equals(request.entityType())
                        && "BP-1".equals(request.entityKey())
                        && "UPSERT".equals(request.operation())
                        && "120".equals(request.payload().path("systolic").asText())
        ), eq(1L), eq("reviewer"));
        verify(rebuildService).rebuildVisit(
                eq("V-1"), eq(1L), eq("reviewer"), isNull(), eq("fix")
        );
    }

    @Test
    void updateUsesExistingActiveChangeAndMergesPayload() {
        when(queryMapper.selectBloodPressureById("BP-1")).thenReturn(row(
                "bp_id", "BP-1", "patient_id", "P-1", "visit_id", "V-1"
        ));
        Map<String, Object> active = new LinkedHashMap<>();
        active.put("id", 7L);
        active.put("payload_json", "{\"diastolic\":\"80\"}");
        when(changeMapper.selectActiveForEntity("BP", "BP-1")).thenReturn(active);
        when(manualChangeService.update(
                eq(7L), any(ManualChangePatchRequest.class), eq(1L), eq("reviewer")
        )).thenReturn(change(7L));
        when(rebuildService.rebuildVisit("V-1", 1L, "reviewer", null, "fix"))
                .thenReturn(Map.<String, Object>of("status", "SUCCESS"));
        when(manualChangeService.get(7L)).thenReturn(change(7L));

        service.updateBloodPressure(
                "BP-1", payload("systolic", "120"), "fix", true, 1L, "reviewer"
        );

        verify(manualChangeService).update(
                eq(7L),
                argThat(patch ->
                        "BP-1".equals(patch.entityKey())
                                && "UPSERT".equals(patch.operation())
                                && "120".equals(patch.payload().path("systolic").asText())
                                && "80".equals(patch.payload().path("diastolic").asText())
                ),
                eq(1L), eq("reviewer")
        );
        verify(manualChangeService, never()).create(
                any(ManualChangeRequest.class), eq(1L), eq("reviewer")
        );
    }

    @Test
    void deleteBloodPressureUsesDeleteOperationWithoutRebuild() {
        when(queryMapper.selectBloodPressureById("BP-1")).thenReturn(row(
                "bp_id", "BP-1", "patient_id", "P-1", "visit_id", "V-1"
        ));
        when(changeMapper.selectActiveForEntity("BP", "BP-1")).thenReturn(null);
        when(manualChangeService.create(
                any(ManualChangeRequest.class), eq(1L), eq("reviewer")
        )).thenReturn(change(7L));

        Map<String, Object> result = service.deleteBloodPressure(
                "BP-1", "remove", false, 1L, "reviewer"
        );

        assertNull(result.get("rebuild"));
        verify(manualChangeService).create(argThat(request ->
                "DELETE".equals(request.operation())
                        && request.payload().isEmpty()
        ), eq(1L), eq("reviewer"));
        verifyNoInteractions(rebuildService);
    }

    @Test
    void appendBloodPressureGeneratesKeyAndRequiresVisit() {
        when(queryMapper.selectPatientIdForVisit("V-1")).thenReturn("P-1");
        when(manualChangeService.create(
                any(ManualChangeRequest.class), eq(1L), eq("reviewer")
        )).thenReturn(change(8L));

        service.appendBloodPressure(
                "V-1", payload("systolic", "120"), "add", false, 1L, "reviewer"
        );

        verify(manualChangeService).create(argThat(request ->
                "BP".equals(request.entityType())
                        && request.entityKey().startsWith("MANUAL-APPEND-")
                        && "APPEND".equals(request.operation())
                        && "P-1".equals(request.patientId())
                        && "V-1".equals(request.visitId())
        ), eq(1L), eq("reviewer"));
    }

    @Test
    void appendRejectsUnknownVisit() {
        when(queryMapper.selectPatientIdForVisit("V-X")).thenReturn(null);

        ResponseStatusException exception = assertThrows(
                ResponseStatusException.class,
                () -> service.appendDiagnosis(
                        "V-X", payload("normalized_diagnosis", "高血压"),
                        null, false, 1L, "reviewer"
                )
        );

        assertEquals(HttpStatus.NOT_FOUND, exception.getStatusCode());
        verifyNoInteractions(manualChangeService);
    }

    @Test
    void updateLabUsesSourceFactId() {
        when(queryMapper.selectLabById(5L)).thenReturn(row(
                "lab_id", 5L, "source_fact_id", "LAB-1",
                "patient_id", "P-1", "visit_id", "V-1"
        ));
        when(changeMapper.selectActiveForEntity("LAB", "LAB-1")).thenReturn(null);
        when(manualChangeService.create(
                any(ManualChangeRequest.class), eq(1L), eq("reviewer")
        )).thenReturn(change(9L));

        service.updateLab(
                5L, payload("unit", "mmol/L"), "fix", false, 1L, "reviewer"
        );

        verify(manualChangeService).create(argThat(request ->
                "LAB".equals(request.entityType())
                        && "LAB-1".equals(request.entityKey())
                        && "UPSERT".equals(request.operation())
        ), eq(1L), eq("reviewer"));
    }

    @Test
    void updateLabWithoutSourceFactIdIsRejected() {
        when(queryMapper.selectLabById(5L)).thenReturn(row(
                "lab_id", 5L, "source_fact_id", "",
                "patient_id", "P-1", "visit_id", "V-1"
        ));

        ResponseStatusException exception = assertThrows(
                ResponseStatusException.class,
                () -> service.updateLab(
                        5L, payload("unit", "mmol/L"), null, false, 1L, "reviewer"
                )
        );

        assertEquals(HttpStatus.UNPROCESSABLE_ENTITY, exception.getStatusCode());
        verifyNoInteractions(manualChangeService, rebuildService);
    }

    @Test
    void updatePatientRebuildsEveryVisit() {
        when(queryMapper.selectPatientSummary("P-1")).thenReturn(List.of(
                row("patient_id", "P-1")
        ));
        when(changeMapper.selectActiveForEntity("PATIENT", "P-1")).thenReturn(null);
        when(manualChangeService.create(
                any(ManualChangeRequest.class), eq(1L), eq("reviewer")
        )).thenReturn(change(10L));
        when(queryMapper.selectVisitsForPatient("P-1")).thenReturn(List.of(
                row("visit_id", "V-1"), row("visit_id", "V-2")
        ));
        when(rebuildService.rebuildVisit("V-1", 1L, "reviewer", null, "fix"))
                .thenReturn(Map.<String, Object>of("status", "SUCCESS"));
        when(rebuildService.rebuildVisit("V-2", 1L, "reviewer", null, "fix"))
                .thenReturn(Map.<String, Object>of("status", "SUCCESS"));

        Map<String, Object> result = service.updatePatient(
                "P-1", null, payload("gender", "女"), "fix", true, 1L, "reviewer"
        );

        List<Map<String, Object>> rebuilds =
                (List<Map<String, Object>>) result.get("rebuilds");
        assertEquals(2, rebuilds.size());
        assertTrue(rebuilds.stream().allMatch(
                entry -> ((Map<?, ?>) entry.get("job")).get("status").equals("SUCCESS")
        ));
        verify(manualChangeService).create(argThat(request ->
                "PATIENT".equals(request.entityType())
                        && "P-1".equals(request.entityKey())
                        && "UPSERT".equals(request.operation())
        ), eq(1L), eq("reviewer"));
    }

    @Test
    void missingRowReturnsNotFound() {
        when(queryMapper.selectDiagnosisById("missing")).thenReturn(null);

        ResponseStatusException exception = assertThrows(
                ResponseStatusException.class,
                () -> service.updateDiagnosis(
                        "missing", payload("diagnosis_status", "confirmed"),
                        null, false, 1L, "reviewer"
                )
        );

        assertEquals(HttpStatus.NOT_FOUND, exception.getStatusCode());
    }

    private ObjectNode payload(String key, String value) {
        return objectMapper.createObjectNode().put(key, value);
    }

    private Map<String, Object> row(Object... values) {
        Map<String, Object> row = new LinkedHashMap<>();
        for (int index = 0; index < values.length; index += 2) {
            row.put(String.valueOf(values[index]), values[index + 1]);
        }
        return row;
    }

    private Map<String, Object> change(long id) {
        Map<String, Object> change = new LinkedHashMap<>();
        change.put("id", id);
        change.put("status", "ACTIVE");
        return change;
    }
}
