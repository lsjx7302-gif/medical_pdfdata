package com.hospital.medical.admin.rebuild;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertNull;

import java.util.List;
import java.util.Map;

import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.test.context.jdbc.Sql;

/** Executes the rebuild mapper XML against H2 in MySQL mode. */
@SpringBootTest(properties = {
        "spring.datasource.url=jdbc:h2:mem:rebuild;MODE=MySQL;"
                + "DATABASE_TO_LOWER=TRUE;DB_CLOSE_DELAY=-1",
        "spring.datasource.driver-class-name=org.h2.Driver",
        "spring.datasource.username=sa",
        "spring.datasource.password=",
        "spring.flyway.enabled=false"
})
@Sql("/db/test/rebuild_mapper_h2.sql")
class RebuildMapperTests {

    @Autowired
    private RebuildMapper mapper;

    @Autowired
    private JdbcTemplate jdbcTemplate;

    @Test
    void jobLifecycleUpdatesTheSameRow() {
        mapper.insertJob("job-1", "V-1", 1L, "MANUAL");

        Map<String, Object> running = mapper.selectJob("job-1");
        assertEquals("RUNNING", running.get("status"));
        assertEquals("MANUAL", running.get("source"));
        assertEquals(1L, ((Number) running.get("requested_by")).longValue());
        assertEquals(1L, mapper.countByStatus("RUNNING"));
        assertEquals(1, mapper.selectRecent(5).size());

        assertEquals(1L, mapper.countJobs(null, null));
        assertEquals(1L, mapper.countJobs("V-1", null));
        assertEquals(0L, mapper.countJobs("V-2", null));
        List<Map<String, Object>> runningJobs = mapper.selectJobs(null, null, 10, 0);
        assertEquals(1, runningJobs.size());
        assertEquals("job-1", runningJobs.get(0).get("id"));

        mapper.updateJobSuccess("job-1", 2, 3, 1, "{\"ok\":true}");
        assertEquals(1L, mapper.countJobs("V-1", "SUCCESS"));
        List<Map<String, Object>> successJobs = mapper.selectJobs(
                "V-1", "SUCCESS", 10, 0
        );
        assertEquals(1, successJobs.size());
        assertEquals("SUCCESS", successJobs.get(0).get("status"));
        Map<String, Object> success = mapper.selectJob("job-1");
        assertEquals("SUCCESS", success.get("status"));
        assertEquals(2L, ((Number) success.get("overlay_revision")).longValue());
        assertEquals(3, ((Number) success.get("applied_count")).intValue());
        assertEquals(1, ((Number) success.get("orphan_count")).intValue());
        assertEquals("{\"ok\":true}", success.get("result_json"));
        assertNotNull(success.get("finished_at"));
        assertEquals(1L, mapper.countByStatus("SUCCESS"));

        mapper.failJob("job-1", "PYTHON_ERROR", "boom");
        Map<String, Object> failed = mapper.selectJob("job-1");
        assertEquals("FAILED", failed.get("status"));
        assertEquals("PYTHON_ERROR", failed.get("error_code"));
        assertEquals("boom", failed.get("error_message"));
        assertEquals(1L, mapper.countByStatus("FAILED"));
        assertEquals(0L, mapper.countJobs("V-1", "SUCCESS"));
        assertEquals(1L, mapper.countJobs("V-1", "FAILED"));

        assertNull(mapper.selectJob("missing"));
    }

    @Test
    void archiveAndPatientLookupsUseTheLatestOrFirstRow() {
        jdbcTemplate.update(
                "INSERT INTO medical_record (visit_id, raw_text, structured_json) "
                        + "VALUES (?, ?, ?)",
                "V-1", "old", "{\"n\":1}"
        );
        jdbcTemplate.update(
                "INSERT INTO medical_record (visit_id, raw_text, structured_json) "
                        + "VALUES (?, ?, ?)",
                "V-1", "new", "{\"n\":2}"
        );

        Map<String, Object> archive = mapper.selectLatestArchive("V-1");
        assertEquals("new", archive.get("raw_text"));
        assertEquals("{\"n\":2}", archive.get("structured_json"));
        assertNull(mapper.selectLatestArchive("missing"));

        jdbcTemplate.update(
                "INSERT INTO source_document "
                        + "(source_document_id, visit_id, patient_id) "
                        + "VALUES (?, ?, ?)",
                "SRC-1", "V-1", "P-1"
        );
        assertEquals("P-1", mapper.selectPatientIdForVisit("V-1"));
        assertNull(mapper.selectPatientIdForVisit("missing"));
    }
}
