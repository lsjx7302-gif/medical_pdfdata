package com.hospital.medical.admin.audit;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertNull;

import java.util.List;

import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.test.context.jdbc.Sql;

/**
 * Executes the audit mapper XML against H2 so the SQL is covered in CI without
 * a MySQL server. MySQL-only features are not exercised here.
 */
@SpringBootTest(properties = {
        "spring.datasource.url=jdbc:h2:mem:audit;MODE=MySQL;DB_CLOSE_DELAY=-1",
        "spring.datasource.driver-class-name=org.h2.Driver",
        "spring.datasource.username=sa",
        "spring.datasource.password=",
        "spring.flyway.enabled=false"
})
@Sql("/db/test/audit_log_h2.sql")
class AuditLogMapperTests {

    @Autowired
    private AuditLogMapper mapper;

    @Test
    void insertAndQueryWithFilters() {
        mapper.insert(1L, "Admin", "REVIEW_RESOLVE", "REVIEW_TASK", "42",
                null, null, "{\"status\":\"OPEN\"}", "{\"status\":\"RESOLVED\"}");
        mapper.insert(null, null, "EXTRACTION", "VISIT", "v-1",
                "p-1", "v-1", null, null);

        assertEquals(2, mapper.count(null, null, null, null, null, null));
        assertEquals(
                1, mapper.count(1L, "REVIEW_RESOLVE", null, null, null, null)
        );

        List<AuditLogRow> rows = mapper.selectPage(
                null, null, null, null, null, null, 10, 0
        );
        assertEquals(2, rows.size());

        AuditLogRow extraction = rows.get(0);
        assertEquals("EXTRACTION", extraction.action());
        assertEquals("p-1", extraction.patientId());
        assertEquals("v-1", extraction.visitId());
        assertNull(extraction.beforeJson());
        assertNotNull(extraction.createdAt());

        AuditLogRow review = rows.get(1);
        assertEquals("REVIEW_RESOLVE", review.action());
        assertEquals("Admin", review.actorName());
        assertEquals("{\"status\":\"OPEN\"}", review.beforeJson());
        assertEquals("{\"status\":\"RESOLVED\"}", review.afterJson());
    }

    @Test
    void selectPageReturnsRequestedSlice() {
        for (int index = 0; index < 3; index++) {
            mapper.insert(1L, "Admin", "ACTION_" + index, null, null,
                    null, null, null, null);
        }

        assertEquals(2, mapper.selectPage(
                null, null, null, null, null, null, 2, 0
        ).size());
        assertEquals(1, mapper.selectPage(
                null, null, null, null, null, null, 2, 2
        ).size());
    }
}
