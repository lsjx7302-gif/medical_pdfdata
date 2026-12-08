package com.hospital.medical.admin.review;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.mockito.ArgumentMatchers.anyLong;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.when;

import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

import org.junit.jupiter.api.Test;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.hospital.medical.admin.audit.AuditService;
import com.hospital.medical.admin.clinical.ClinicalQueryMapper;
import com.hospital.medical.admin.clinical.ClinicalQueryService;
import com.hospital.medical.admin.manualchange.ManualChangeService;
import com.hospital.medical.admin.rebuild.RebuildService;

class ReviewTaskServiceContextTests {

    private final ReviewTaskMapper taskMapper = mock(ReviewTaskMapper.class);
    private final ManualChangeService manualChangeService =
            mock(ManualChangeService.class);
    private final RebuildService rebuildService = mock(RebuildService.class);
    private final AuditService auditService = mock(AuditService.class);
    private final ClinicalQueryMapper clinicalQueryMapper =
            mock(ClinicalQueryMapper.class);
    private final ClinicalQueryService clinicalQueryService =
            mock(ClinicalQueryService.class);

    private final ReviewTaskService service = new ReviewTaskService(
            taskMapper,
            new ObjectMapper(),
            manualChangeService,
            rebuildService,
            auditService,
            clinicalQueryMapper,
            clinicalQueryService
    );

    @Test
    void buildsBloodPressureContext() {
        when(taskMapper.selectById(1L)).thenReturn(task(
                "BP", "BP-1", "P-1", "V-1"
        ));
        when(clinicalQueryMapper.selectPatientSummary("P-1"))
                .thenReturn(List.of(row("patient_id", "P-1")));
        when(clinicalQueryMapper.selectVisitSummary("V-1"))
                .thenReturn(row("visit_id", "V-1"));
        when(clinicalQueryMapper.selectBloodPressureById("BP-1"))
                .thenReturn(row("bp_id", "BP-1", "systolic", "120"));
        when(clinicalQueryService.archiveStatus("V-1"))
                .thenReturn(Map.<String, Object>of("available", true));

        Map<String, Object> context = service.context(1L);

        assertEquals("BP", ((Map<?, ?>) context.get("task")).get("entity_type"));
        assertEquals("P-1", ((Map<?, ?>) context.get("patient")).get("patient_id"));
        assertEquals("V-1", ((Map<?, ?>) context.get("visit")).get("visit_id"));
        assertEquals("BP-1", ((Map<?, ?>) context.get("clinical_row")).get("bp_id"));
        assertEquals(
                Boolean.TRUE,
                ((Map<?, ?>) context.get("archive")).get("available")
        );
    }

    @Test
    void resolvesLabInfoEntityKey() {
        when(taskMapper.selectById(2L)).thenReturn(task(
                "LAB", "LABINFO:9", "P-1", "V-1"
        ));
        when(clinicalQueryMapper.selectPatientSummary("P-1"))
                .thenReturn(List.of(row("patient_id", "P-1")));
        when(clinicalQueryMapper.selectVisitSummary("V-1"))
                .thenReturn(row("visit_id", "V-1"));
        when(clinicalQueryMapper.selectLabById(9L))
                .thenReturn(row("lab_id", 9L, "item_name", "血糖"));
        when(clinicalQueryService.archiveStatus("V-1"))
                .thenReturn(Map.<String, Object>of("available", true));

        Map<String, Object> context = service.context(2L);

        assertEquals(
                9L,
                ((Map<?, ?>) context.get("clinical_row")).get("lab_id")
        );
    }

    @Test
    void includesDiagnosisRowsForPatientLevelIcdTask() {
        when(taskMapper.selectById(3L)).thenReturn(task(
                "DIAGNOSIS_ICD11", "DXINFO:P-1", "P-1", ""
        ));
        when(clinicalQueryMapper.selectPatientSummary("P-1"))
                .thenReturn(List.of(row("patient_id", "P-1")));
        when(clinicalQueryMapper.selectDiagnosisInfos("P-1"))
                .thenReturn(List.of(row("disease_name", "高血压")));

        Map<String, Object> context = service.context(3L);

        assertEquals(1, ((List<?>) context.get("diagnosis_infos")).size());
        assertNull(context.get("archive"));
        assertNotNull(context.get("task"));
    }

    @Test
    void missingTaskIsNotFound() {
        when(taskMapper.selectById(9L)).thenReturn(null);

        org.springframework.web.server.ResponseStatusException exception =
                org.junit.jupiter.api.Assertions.assertThrows(
                        org.springframework.web.server.ResponseStatusException.class,
                        () -> service.context(9L)
                );

        assertEquals(
                org.springframework.http.HttpStatus.NOT_FOUND,
                exception.getStatusCode()
        );
        verifyNoInteractions(clinicalQueryMapper, clinicalQueryService);
    }

    private Map<String, Object> task(
            String entityType, String entityKey, String patientId, String visitId
    ) {
        Map<String, Object> task = new LinkedHashMap<>();
        task.put("id", 1L);
        task.put("entity_type", entityType);
        task.put("entity_key", entityKey);
        task.put("patient_id", patientId);
        task.put("visit_id", visitId);
        return task;
    }

    private Map<String, Object> row(Object... values) {
        Map<String, Object> row = new LinkedHashMap<>();
        for (int index = 0; index < values.length; index += 2) {
            row.put(String.valueOf(values[index]), values[index + 1]);
        }
        return row;
    }
}
