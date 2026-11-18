package com.hospital.medical.admin.manualchange;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotNull;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.condition.EnabledIfEnvironmentVariable;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.dao.DuplicateKeyException;
import org.springframework.jdbc.core.JdbcTemplate;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.hospital.medical.admin.manualchange.dto.ManualChangePatchRequest;
import com.hospital.medical.admin.manualchange.dto.ManualChangeRequest;

/**
 * Management-table integration test. Run with MEDICAL_MANUAL_CHANGE_TEST=true
 * and SPRING_FLYWAY_ENABLED=true against a temporary database.
 */
@SpringBootTest
@EnabledIfEnvironmentVariable(named = "MEDICAL_MANUAL_CHANGE_TEST", matches = "true")
class ManualChangeServiceIntegrationTests {

    @Autowired
    private ManualChangeService service;

    @Autowired
    private JdbcTemplate jdbcTemplate;

    @Autowired
    private ObjectMapper objectMapper;

    @Test
    void lifecycleKeepsOneActiveRowPerEntity() {
        jdbcTemplate.update("DELETE FROM manual_change");
        jdbcTemplate.update("DELETE FROM audit_log");

        ManualChangeRequest request = new ManualChangeRequest(
                "BP", "BP-INT-1", null, "P-INT", "V-INT", "case.pdf",
                "UPSERT", "BOTH",
                objectMapper.createObjectNode().put("systolic", "120"),
                null, null, "integration"
        );

        var created = service.create(request, 1L, "tester");
        long id = ((Number) created.get("id")).longValue();
        assertEquals("ACTIVE", created.get("status"));
        assertEquals(1, ((Number) created.get("revision")).intValue());

        try {
            service.create(request, 1L, "tester");
            throw new AssertionError("duplicate ACTIVE row must be rejected");
        } catch (DuplicateKeyException | org.springframework.web.server.ResponseStatusException expected) {
            assertNotNull(expected);
        }

        var updated = service.update(
                id,
                new ManualChangePatchRequest(
                        null, null, null, null, null, null, null,
                        objectMapper.createObjectNode().put("systolic", "130"),
                        null, "updated"
                ),
                1L, "tester"
        );
        assertEquals(2, ((Number) updated.get("revision")).intValue());
        JsonNode payload = (JsonNode) updated.get("payload");
        assertEquals("130", payload.path("systolic").asText());

        assertEquals("RETIRED", service.retire(id, 1L, "tester").get("status"));
        assertEquals("ACTIVE", service.reapply(id, 1L, "tester").get("status"));

        assertEquals(1, service.activeChangesForVisit("V-INT", "P-INT").size());
        assertNotNull(service.learnedTerms());
    }
}
