package com.hospital.medical.admin.rebuild;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.util.Map;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.condition.EnabledIfEnvironmentVariable;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.jdbc.core.JdbcTemplate;

import com.fasterxml.jackson.databind.JsonNode;

/**
 * End-to-end rebuild against a populated database and a running Python service.
 *
 * Run with:
 *   MEDICAL_REBUILD_TEST=true
 *   SPRING_DATASOURCE_URL=jdbc:mysql://127.0.0.1:3306/medical_parity_test...
 *   MEDICAL_PYTHON_SERVICE_TOKEN=<same as MEDICAL_INTERNAL_SERVICE_TOKEN>
 *   mvn test -Dtest=RebuildIntegrationTests
 */
@SpringBootTest
@EnabledIfEnvironmentVariable(named = "MEDICAL_REBUILD_TEST", matches = "true")
class RebuildIntegrationTests {

    @Autowired
    private RebuildService rebuildService;

    @Autowired
    private JdbcTemplate jdbcTemplate;

    @Test
    void rebuildsArchivedVisitThroughPythonAndWritesTheJob() {
        String visitId = jdbcTemplate.queryForObject(
                "SELECT visit_id FROM medical_record ORDER BY id LIMIT 1",
                String.class
        );
        assertNotNull(visitId);

        Map<String, Object> job = rebuildService.rebuildVisit(
                visitId, 1L, "tester", null, "integration rebuild"
        );

        assertEquals("SUCCESS", job.get("status"));
        assertNotNull(job.get("result"));

        Map<String, Object> stored = jdbcTemplate.queryForMap(
                "SELECT status, finished_at, result_json FROM rebuild_job "
                        + "WHERE id = ?",
                job.get("id")
        );
        assertEquals("SUCCESS", stored.get("status"));
        assertNotNull(stored.get("finished_at"));
        assertNotNull(stored.get("result_json"));

        JsonNode result = (JsonNode) job.get("result");
        assertEquals(visitId, result.path("visit_id").asText());
        assertTrue(result.path("report_row_counts").isObject());

        Integer events = jdbcTemplate.queryForObject(
                "SELECT COUNT(*) FROM medical_event WHERE visit_id = ?",
                Integer.class,
                visitId
        );
        assertTrue(events != null && events > 0);
    }
}
