package com.hospital.medical.admin.manualchange;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.util.List;
import java.util.Map;

import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.test.context.jdbc.Sql;

import com.hospital.medical.admin.manualchange.dto.ManualChangeInsert;
import com.hospital.medical.admin.manualchange.dto.ManualChangeUpdateRow;

/**
 * Executes the manual_change mapper XML against H2 in MySQL mode. The active
 * unique key is enforced by MySQL; duplicate handling is covered by the
 * service unit test.
 */
@SpringBootTest(properties = {
        "spring.datasource.url=jdbc:h2:mem:manualchange;MODE=MySQL;"
                + "DATABASE_TO_LOWER=TRUE;DB_CLOSE_DELAY=-1",
        "spring.datasource.driver-class-name=org.h2.Driver",
        "spring.datasource.username=sa",
        "spring.datasource.password=",
        "spring.flyway.enabled=false"
})
@Sql("/db/test/manual_change_h2.sql")
class ManualChangeMapperTests {

    @Autowired
    private ManualChangeMapper mapper;

    @Autowired
    private JdbcTemplate jdbcTemplate;

    @Test
    void insertGeneratesIdAndReadsBack() {
        ManualChangeInsert row = insert(
                "BP", "BP-1", "P-1", "V-1", "case.pdf"
        );

        assertEquals(1, mapper.insert(row));
        assertNotNull(row.getId());

        Map<String, Object> stored = mapper.selectById(row.getId());
        assertEquals("BP", stored.get("entity_type"));
        assertEquals("ACTIVE", stored.get("status"));
        assertEquals(1, ((Number) stored.get("revision")).intValue());
        assertEquals(1L, ((Number) stored.get("created_by")).longValue());

        Map<String, Object> active = mapper.selectActiveForEntity("BP", "BP-1");
        assertNotNull(active);
        assertEquals(row.getId(), ((Number) active.get("id")).longValue());
        assertEquals("{\"systolic\":\"120\"}", active.get("payload_json"));
    }

    @Test
    void listFiltersAndPaginationWork() {
        ManualChangeInsert bp1 = insert("BP", "BP-1", "P-1", "V-1", "case.pdf");
        ManualChangeInsert bp2 = insert("BP", "BP-2", "P-2", "V-2", "case2.pdf");
        ManualChangeInsert diagnosis = insert(
                "DIAGNOSIS", "D-1", "P-1", "V-1", "case.pdf"
        );
        mapper.insert(bp1);
        mapper.insert(bp2);
        mapper.insert(diagnosis);

        assertEquals(3, mapper.count(null, null, null, null));
        assertEquals(2, mapper.count(null, "BP", null, null));
        assertEquals(2, mapper.count(null, null, "P-1", null));
        assertEquals(1, mapper.count("ACTIVE", "DIAGNOSIS", null, null));
        assertEquals(0, mapper.count("RETIRED", null, null, null));

        assertEquals(2, mapper.selectPage(
                null, "BP", null, null, 10, 0
        ).size());
        assertEquals(1, mapper.selectPage(
                null, "BP", null, null, 1, 0
        ).size());
        assertEquals(1, mapper.selectPage(
                null, "BP", null, null, 1, 1
        ).size());

        mapper.retire(bp2.getId(), 2L);
        assertEquals(1, mapper.count("ACTIVE", "BP", null, null));
        assertEquals(1, mapper.count("RETIRED", "BP", null, null));
        assertEquals(
                "RETIRED", mapper.selectById(bp2.getId()).get("status")
        );
        assertNull(mapper.selectActiveForEntity("BP", "BP-2"));
    }

    @Test
    void updateRetireAndReapplyChangeTheRow() {
        ManualChangeInsert row = insert(
                "BP", "BP-1", "P-1", "V-1", "case.pdf"
        );
        mapper.insert(row);

        mapper.updateFields(new ManualChangeUpdateRow(
                "BP-9", null, "P-9", "V-9", "new.pdf", "DELETE", "BOTH",
                "{\"systolic\":\"130\"}", "{\"note\":\"x\"}", "updated",
                2L, row.getId()
        ));

        Map<String, Object> updated = mapper.selectById(row.getId());
        assertEquals("BP-9", updated.get("entity_key"));
        assertEquals("DELETE", updated.get("operation"));
        assertEquals(2, ((Number) updated.get("revision")).intValue());
        assertEquals(2L, ((Number) updated.get("updated_by")).longValue());

        mapper.retire(row.getId(), 2L);
        Map<String, Object> retired = mapper.selectById(row.getId());
        assertEquals("RETIRED", retired.get("status"));
        assertEquals(null, retired.get("orphan_since"));

        mapper.reapply(row.getId(), 2L);
        assertEquals(
                "ACTIVE", mapper.selectById(row.getId()).get("status")
        );
    }

    @Test
    void activeQueriesApplyVisitPatientAndFileScopes() {
        mapper.insert(insert("BP", "BP-1", "P-1", "V-1", "case.pdf"));
        mapper.insert(insert("DIAGNOSIS", "D-1", "P-1", null, "case.pdf"));
        mapper.insert(insert("LAB", "L-1", "P-2", "V-2", "other.pdf"));

        assertEquals(2, mapper.selectActiveForVisit("V-1", "P-1").size());
        assertEquals(1, mapper.selectActiveForVisit("V-1", null).size());
        assertEquals(2, mapper.selectActiveForVisit(null, "P-1").size());
        assertEquals(0, mapper.selectActiveForVisit(null, null).size());
        assertEquals(2, mapper.selectActiveForFile("case.pdf").size());
        assertEquals(1, mapper.selectActiveForFile("other.pdf").size());
    }

    @Test
    void markAppliedAndOrphanedUpdateTimestamps() {
        ManualChangeInsert row = insert(
                "BP", "BP-1", "P-1", "V-1", "case.pdf"
        );
        mapper.insert(row);

        assertEquals(1, mapper.markApplied(row.getId()));
        assertNotNull(mapper.selectById(row.getId()).get("last_applied_at"));

        assertEquals(1, mapper.markOrphaned(row.getId()));
        Map<String, Object> orphaned = mapper.selectById(row.getId());
        assertEquals("ORPHANED", orphaned.get("status"));
        assertNotNull(orphaned.get("orphan_since"));
        assertEquals(0, mapper.markOrphaned(row.getId()));
    }

    @Test
    void lookupQueriesReachSourceDocumentArchiveAndLearnedTerms() {
        jdbcTemplate.update(
                "INSERT INTO source_document "
                        + "(source_document_id, visit_id, file_name) "
                        + "VALUES (?, ?, ?)",
                "SRC-1", "V-1", "case.pdf"
        );
        jdbcTemplate.update(
                "INSERT INTO medical_record (visit_id, structured_json) "
                        + "VALUES (?, ?)",
                "V-1", "{\"file_name\":\"archive.pdf\"}"
        );
        jdbcTemplate.update(
                "INSERT INTO terminology_learned "
                        + "(raw_term, normalized_term, match_key, term_type, "
                        + "concept_id, decision, terminology_version, reviewer, "
                        + "source_review_id, source_mapping_id, comment_text) "
                        + "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                "高血压", "高血压", "高血压", "disease", "BA00", "approved",
                "v1", "reviewer", 11L, 22L, "learned"
        );

        assertEquals("case.pdf", mapper.selectFileNameForVisit("V-1"));
        assertEquals(
                "{\"file_name\":\"archive.pdf\"}",
                mapper.selectStructuredJsonForVisit("V-1")
        );
        List<Map<String, Object>> learned = mapper.selectLearnedTerms();
        assertEquals(1, learned.size());
        assertEquals("高血压", learned.get(0).get("raw_term"));
        assertTrue(learned.get(0).containsKey("decision"));
    }

    private ManualChangeInsert insert(
            String entityType, String entityKey, String patientId,
            String visitId, String fileName
    ) {
        ManualChangeInsert row = new ManualChangeInsert();
        row.setEntityType(entityType);
        row.setEntityKey(entityKey);
        row.setPatientId(patientId);
        row.setVisitId(visitId);
        row.setFileName(fileName);
        row.setOperation("UPSERT");
        row.setTargetLayer("BOTH");
        row.setPayloadJson("{\"systolic\":\"120\"}");
        row.setCreatedBy(1L);
        row.setUpdatedBy(1L);
        row.setCommentText("test");
        return row;
    }
}
