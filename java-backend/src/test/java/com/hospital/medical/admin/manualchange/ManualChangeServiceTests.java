package com.hospital.medical.admin.manualchange;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertInstanceOf;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;

import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

import org.junit.jupiter.api.Test;
import org.springframework.dao.DuplicateKeyException;
import org.springframework.http.HttpStatus;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.support.KeyHolder;
import org.springframework.web.server.ResponseStatusException;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.hospital.medical.admin.audit.AuditService;
import com.hospital.medical.admin.manualchange.dto.ManualChangeRequest;

class ManualChangeServiceTests {

    private final JdbcTemplate jdbcTemplate = mock(JdbcTemplate.class);
    private final AuditService auditService = mock(AuditService.class);
    private final ObjectMapper objectMapper = new ObjectMapper();
    private final ManualChangeService service =
            new ManualChangeService(jdbcTemplate, objectMapper, auditService);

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
        when(jdbcTemplate.update(
                any(org.springframework.jdbc.core.PreparedStatementCreator.class),
                any(KeyHolder.class)
        )).thenThrow(new DuplicateKeyException("duplicate active change"));

        ResponseStatusException exception = assertThrows(
                ResponseStatusException.class,
                () -> service.create(request("BP", "UPSERT"), 1L, "reviewer")
        );

        assertEquals(HttpStatus.CONFLICT, exception.getStatusCode());
    }

    @Test
    void buildsPythonFriendlyActiveChanges() {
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
        row.put("revision", 2);
        row.put("comment_text", "fix");
        when(jdbcTemplate.queryForList(anyString(), any(Object[].class)))
                .thenReturn(List.of(row));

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
