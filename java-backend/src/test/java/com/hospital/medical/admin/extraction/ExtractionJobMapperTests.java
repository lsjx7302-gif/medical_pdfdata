package com.hospital.medical.admin.extraction;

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

@SpringBootTest(properties = {
        "spring.datasource.url=jdbc:h2:mem:extraction;MODE=MySQL;"
                + "DATABASE_TO_LOWER=TRUE;DB_CLOSE_DELAY=-1",
        "spring.datasource.driver-class-name=org.h2.Driver",
        "spring.datasource.username=sa",
        "spring.datasource.password=",
        "spring.flyway.enabled=false"
})
@Sql("/db/test/extraction_job_h2.sql")
class ExtractionJobMapperTests {

    @Autowired
    private ExtractionJobMapper mapper;

    @Autowired
    private JdbcTemplate jdbcTemplate;

    @Test
    void tracksJobLifecycleAndFiltersHistory() {
        jdbcTemplate.update(
                "INSERT INTO patient_info "
                        + "(patient_id, masked_name, masked_identifier) "
                        + "VALUES (?, ?, ?)",
                "P-1", "张*", "8****2"
        );

        assertEquals(1, mapper.insertJob(
                "job-1", "case.pdf", 128, "application/pdf",
                "fast", true, 1L, "reviewer"
        ));
        Map<String, Object> running = mapper.selectJob("job-1");
        assertEquals("RUNNING", running.get("status"));
        assertEquals("case.pdf", running.get("file_name"));
        assertNull(running.get("finished_at"));

        assertEquals(1, mapper.markSucceeded(
                "job-1", "P-1", "V-1", "{\"visit_id\":\"V-1\"}"
        ));
        Map<String, Object> succeeded = mapper.selectJob("job-1");
        assertEquals("SUCCEEDED", succeeded.get("status"));
        assertEquals("P-1", succeeded.get("patient_id"));
        assertEquals("V-1", succeeded.get("visit_id"));
        assertEquals("张*", succeeded.get("masked_name"));
        assertNotNull(succeeded.get("finished_at"));

        assertEquals(1, mapper.insertJob(
                "job-2", "other.pdf", 64, "application/pdf",
                null, null, 1L, "reviewer"
        ));
        assertEquals(1, mapper.markFailed("job-2", "bad pdf"));
        Map<String, Object> failed = mapper.selectJob("job-2");
        assertEquals("FAILED", failed.get("status"));
        assertEquals("bad pdf", failed.get("error_message"));

        assertEquals(2, mapper.countJobs(null, null, null, null));
        assertEquals(1, mapper.countJobs("SUCCEEDED", null, null, null));
        assertEquals(1, mapper.countJobs(null, "P-1", null, null));
        assertEquals(1, mapper.countJobs(null, null, "V-1", null));
        assertEquals(1, mapper.countJobs(null, null, null, "case"));

        List<Map<String, Object>> rows = mapper.selectJobs(
                null, null, null, null, 10, 0
        );
        assertEquals(2, rows.size());
        assertEquals(1L, mapper.countByStatus("SUCCEEDED"));
        assertEquals(2, mapper.selectRecent(5).size());
    }
}
