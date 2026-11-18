package com.hospital.medical.admin.rebuild;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.ArgumentMatchers.contains;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.ArgumentMatchers.isNull;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.when;

import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.function.Supplier;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;
import org.springframework.http.HttpStatus;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.TransactionStatus;
import org.springframework.web.server.ResponseStatusException;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.ObjectNode;
import com.hospital.medical.admin.audit.AuditService;
import com.hospital.medical.admin.clinical.persistence.ClinicalPersistenceService;
import com.hospital.medical.admin.integration.python.PythonServiceClient;
import com.hospital.medical.admin.integration.python.dto.ExtractionPayload;
import com.hospital.medical.admin.manualchange.ManualChangeService;

@ExtendWith(MockitoExtension.class)
class RebuildServiceTests {

    @Mock
    private JdbcTemplate jdbcTemplate;
    @Mock
    private PythonServiceClient pythonClient;
    @Mock
    private ClinicalPersistenceService clinicalPersistence;
    @Mock
    private ManualChangeService manualChangeService;
    @Mock
    private AuditService auditService;
    @Mock
    private VisitLockService visitLockService;
    @Mock
    private PlatformTransactionManager transactionManager;

    private final ObjectMapper objectMapper = new ObjectMapper();

    @Test
    void reportsConflictWhenArchiveHasExpired() {
        RebuildService service = service();
        runUnderLock();
        when(jdbcTemplate.queryForList(
                contains("FROM medical_record"), any(Object[].class)
        )).thenReturn(List.of());

        ResponseStatusException exception = assertThrows(
                ResponseStatusException.class,
                () -> service.rebuildVisit("V-1", 1L, "reviewer", null, "")
        );

        assertEquals(HttpStatus.CONFLICT, exception.getStatusCode());
        verifyNoInteractions(pythonClient);
    }

    @Test
    void rebuildsFromRawOriginalAndMarksAppliedChanges() {
        RebuildService service = service();
        runUnderLock();
        when(transactionManager.getTransaction(any()))
                .thenReturn(mock(TransactionStatus.class));

        Map<String, Object> archiveRow = new LinkedHashMap<>();
        archiveRow.put("raw_text", "masked text");
        archiveRow.put(
                "structured_json",
                "{\"file_name\":\"case.pdf\",\"pdf_path\":\"/tmp/case.pdf\","
                        + "\"raw\":{\"patient_internal_id\":\"P-1\",\"raw_marker\":\"effective\"},"
                        + "\"raw_original\":{\"patient_internal_id\":\"P-1\","
                        + "\"raw_marker\":\"original\"}}"
        );
        when(jdbcTemplate.queryForList(
                contains("FROM medical_record"), any(Object[].class)
        )).thenReturn(List.of(archiveRow));

        when(manualChangeService.activeChangesForVisit("V-1", "P-1"))
                .thenReturn(List.of(Map.of("id", 5L, "entity_type", "BP")));
        when(manualChangeService.learnedTerms()).thenReturn(List.of());

        ExtractionPayload payload = payload();
        when(pythonClient.rebuild(
                any(), anyString(), eq("case.pdf"), eq("/tmp/case.pdf"), any(), any()
        )).thenReturn(payload);

        when(jdbcTemplate.queryForList(
                contains("FROM rebuild_job WHERE id"), any(Object[].class)
        )).thenReturn(List.of(Map.of("id", "job-1", "status", "SUCCESS")));

        Map<String, Object> job = service.rebuildVisit(
                "V-1", 1L, "reviewer", null, ""
        );

        assertNotNull(job);
        verify(clinicalPersistence).persist(payload);
        verify(manualChangeService).markApplied(List.of(5L));
        verify(manualChangeService).markOrphans(List.of());
        verify(auditService).record(
                eq(1L), eq("reviewer"), eq("REBUILD_SUCCESS"), eq("VISIT"),
                eq("V-1"), eq("P-1"), eq("V-1"), isNull(), any()
        );
        verify(jdbcTemplate).update(
                contains("INSERT INTO rebuild_job"), any(), eq("V-1"), eq(1L), eq("MANUAL")
        );
        verify(jdbcTemplate).update(
                contains("UPDATE rebuild_job SET status = 'SUCCESS'"),
                eq(1), eq(1), eq(0), anyString(), any()
        );
    }

    private RebuildService service() {
        return new RebuildService(
                jdbcTemplate,
                objectMapper,
                pythonClient,
                clinicalPersistence,
                manualChangeService,
                auditService,
                visitLockService,
                transactionManager
        );
    }

    private void runUnderLock() {
        when(visitLockService.withLock(eq("V-1"), any())).thenAnswer(invocation -> {
            Supplier<?> action = invocation.getArgument(1);
            return action.get();
        });
    }

    private ExtractionPayload payload() {
        ObjectNode overlay = objectMapper.createObjectNode();
        overlay.putArray("applied_change_ids").add(5);
        overlay.putArray("orphan_change_ids");
        overlay.put("revision", 1);
        ObjectNode reportRows = objectMapper.createObjectNode();
        reportRows.putArray("blood_pressure");
        reportRows.putArray("diagnosis");
        reportRows.putArray("lab_result");
        reportRows.putArray("summary");
        return new ExtractionPayload(
                1,
                "success",
                "case.pdf",
                "/tmp/case.pdf",
                0,
                objectMapper.createObjectNode(),
                "P-1",
                "V-1",
                objectMapper.createObjectNode(),
                objectMapper.createObjectNode(),
                "",
                reportRows,
                objectMapper.createObjectNode(),
                objectMapper.createArrayNode(),
                overlay,
                objectMapper.createArrayNode(),
                ""
        );
    }
}
