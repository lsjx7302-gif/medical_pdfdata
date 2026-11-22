package com.hospital.medical.admin.manualchange;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertInstanceOf;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.argThat;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.ArgumentMatchers.isNull;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.when;

import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

import org.junit.jupiter.api.Test;
import org.springframework.dao.DuplicateKeyException;
import org.springframework.http.HttpStatus;
import org.springframework.web.server.ResponseStatusException;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.hospital.medical.admin.audit.AuditService;
import com.hospital.medical.admin.manualchange.dto.ManualChangeInsert;
import com.hospital.medical.admin.manualchange.dto.ManualChangePatchRequest;
import com.hospital.medical.admin.manualchange.dto.ManualChangeRequest;

class ManualChangeServiceTests {

    private final ManualChangeMapper mapper = mock(ManualChangeMapper.class);
    private final AuditService auditService = mock(AuditService.class);
    private final ObjectMapper objectMapper = new ObjectMapper();
    private final ManualChangeService service =
            new ManualChangeService(mapper, objectMapper, auditService);

    @Test
    void rejectsUnknownEntityType() {
        ResponseStatusException exception = assertThrows(
                ResponseStatusException.class,
                () -> service.create(request("BAD", "UPSERT"), 1L, "reviewer")
        );

        assertEquals(HttpStatus.BAD_REQUEST, exception.getStatusCode());
    }

    @Test
    void rejectsUnknownOperation() {
        ResponseStatusException exception = assertThrows(
                ResponseStatusException.class,
                () -> service.create(request("BP", "MERGE"), 1L, "reviewer")
        );

        assertEquals(HttpStatus.BAD_REQUEST, exception.getStatusCode());
    }

    @Test
    void rejectsEntityOperationCombinationsTheOverlayCannotApply() {
        assertEquals(
                HttpStatus.BAD_REQUEST,
                assertThrows(
                        ResponseStatusException.class,
                        () -> service.create(request("EVENT", "APPEND"), 1L, "reviewer")
                ).getStatusCode()
        );
        assertEquals(
                HttpStatus.BAD_REQUEST,
                assertThrows(
                        ResponseStatusException.class,
                        () -> service.create(request("PATIENT", "DELETE"), 1L, "reviewer")
                ).getStatusCode()
        );
    }

    @Test
    void mapsDuplicateActiveEntityToConflict() {
        when(mapper.insert(any(ManualChangeInsert.class)))
                .thenThrow(new DuplicateKeyException("duplicate active change"));

        ResponseStatusException exception = assertThrows(
                ResponseStatusException.class,
                () -> service.create(request("BP", "UPSERT"), 1L, "reviewer")
        );

        assertEquals(HttpStatus.CONFLICT, exception.getStatusCode());
    }

    @Test
    void createWritesGeneratedIdBackAndAudits() {
        when(mapper.insert(any(ManualChangeInsert.class))).thenAnswer(invocation -> {
            ManualChangeInsert insert = invocation.getArgument(0);
            insert.setId(5L);
            return 1;
        });
        when(mapper.selectById(5L)).thenReturn(storedRow());

        Map<String, Object> created = service.create(
                request("BP", "UPSERT"), 1L, "reviewer"
        );

        assertEquals(5L, created.get("id"));
        assertEquals("ACTIVE", created.get("status"));
        assertInstanceOf(JsonNode.class, created.get("payload"));
        verify(mapper).insert(argThat(row ->
                "BP".equals(row.getEntityType())
                        && "BP-TEST".equals(row.getEntityKey())
                        && "P-TEST".equals(row.getPatientId())
                        && "V-TEST".equals(row.getVisitId())
                        && "UPSERT".equals(row.getOperation())
                        && row.getPayloadJson().contains("120")
        ));
        verify(auditService).record(
                eq(1L), eq("reviewer"), eq("MANUAL_CHANGE_CREATE"),
                eq("BP"), eq("BP-TEST"), eq("P-TEST"), eq("V-TEST"),
                isNull(), any()
        );
    }

    @Test
    void createFallsBackToArchiveFileName() {
        when(mapper.selectFileNameForVisit("V-TEST")).thenReturn(null);
        when(mapper.selectStructuredJsonForVisit("V-TEST"))
                .thenReturn("{\"file_name\":\"archive.pdf\"}");
        when(mapper.insert(any(ManualChangeInsert.class))).thenAnswer(invocation -> {
            ManualChangeInsert insert = invocation.getArgument(0);
            insert.setId(6L);
            return 1;
        });
        when(mapper.selectById(6L)).thenReturn(storedRow());

        ManualChangeRequest request = new ManualChangeRequest(
                "BP", "BP-TEST", null, "P-TEST", "V-TEST", null,
                "UPSERT", "BOTH",
                objectMapper.createObjectNode().put("systolic", "120"),
                null, null, "test"
        );
        service.create(request, 1L, "reviewer");

        verify(mapper).insert(argThat(row ->
                "archive.pdf".equals(row.getFileName())
        ));
    }

    @Test
    void updateResolvesFieldsAndBumpsRevision() {
        Map<String, Object> before = storedRow();
        Map<String, Object> after = storedRow();
        after.put("revision", 2);
        after.put("payload_json", "{\"systolic\":\"130\"}");
        when(mapper.selectById(5L)).thenReturn(before, after);

        Map<String, Object> updated = service.update(
                5L,
                new ManualChangePatchRequest(
                        null, null, null, null, null, null, null,
                        objectMapper.createObjectNode().put("systolic", "130"),
                        null, "updated"
                ),
                1L, "reviewer"
        );

        assertEquals(2, updated.get("revision"));
        assertEquals(
                "130",
                ((JsonNode) updated.get("payload")).path("systolic").asText()
        );
        verify(mapper).updateFields(argThat(row ->
                "BP-1".equals(row.entityKey())
                        && "UPSERT".equals(row.operation())
                        && "BOTH".equals(row.targetLayer())
                        && row.payloadJson().contains("130")
                        && "updated".equals(row.commentText())
                        && row.updatedBy() == 1L
                        && row.id() == 5L
        ));
    }

    @Test
    void buildsPythonFriendlyActiveChanges() {
        when(mapper.selectActiveForVisit("V-1", "P-1"))
                .thenReturn(List.of(storedRow()));

        List<Map<String, Object>> changes =
                service.activeChangesForVisit("V-1", "P-1");

        assertEquals(1, changes.size());
        assertEquals(5L, changes.get(0).get("id"));
        assertEquals("UPSERT", changes.get(0).get("operation"));
        assertInstanceOf(JsonNode.class, changes.get(0).get("payload"));
        assertEquals(
                "120",
                ((JsonNode) changes.get(0).get("payload")).path("systolic").asText()
        );
    }

    @Test
    void activeChangesRequireAVisitOrPatientScope() {
        ResponseStatusException exception = assertThrows(
                ResponseStatusException.class,
                () -> service.activeChangesForVisit(" ", null)
        );

        assertEquals(HttpStatus.BAD_REQUEST, exception.getStatusCode());
        verifyNoInteractions(mapper);
    }

    @Test
    void blankFileScopeReturnsEmptyWithoutQuerying() {
        assertTrue(service.activeChangesForFile(" ").isEmpty());
        verifyNoInteractions(mapper);
    }

    private Map<String, Object> storedRow() {
        Map<String, Object> row = new LinkedHashMap<>();
        row.put("id", 5L);
        row.put("contract_version", 1);
        row.put("entity_type", "BP");
        row.put("entity_key", "BP-1");
        row.put("fallback_key", null);
        row.put("patient_id", "P-1");
        row.put("visit_id", "V-1");
        row.put("file_name", "case.pdf");
        row.put("operation", "UPSERT");
        row.put("target_layer", "BOTH");
        row.put("payload_json", "{\"systolic\":\"120\"}");
        row.put("identity_json", null);
        row.put("status", "ACTIVE");
        row.put("revision", 1);
        row.put("comment_text", "fix");
        return row;
    }

    private ManualChangeRequest request(String entityType, String operation) {
        return new ManualChangeRequest(
                entityType,
                "BP-TEST",
                null,
                "P-TEST",
                "V-TEST",
                "case.pdf",
                operation,
                "BOTH",
                objectMapper.createObjectNode().put("systolic", "120"),
                null,
                null,
                "test"
        );
    }
}
