package com.hospital.medical.admin.terminology;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.math.BigDecimal;
import java.util.List;
import java.util.Map;

import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.test.context.jdbc.Sql;

import com.hospital.medical.admin.terminology.dto.ConceptCodeRow;
import com.hospital.medical.admin.terminology.dto.ConceptRow;
import com.hospital.medical.admin.terminology.dto.DescriptionRow;
import com.hospital.medical.admin.terminology.dto.DiagnosisCodeMappingInsert;
import com.hospital.medical.admin.terminology.dto.TerminologyLearnedRow;
import com.hospital.medical.admin.terminology.dto.TerminologyMappingIcdUpdate;
import com.hospital.medical.admin.terminology.dto.TerminologyMappingInsert;
import com.hospital.medical.admin.terminology.dto.TerminologyMappingRow;
import com.hospital.medical.admin.terminology.dto.RuleRow;
import com.hospital.medical.admin.terminology.dto.TerminologyMappingUpdate;
import com.hospital.medical.admin.terminology.dto.TerminologyPendingReviewRow;

/**
 * Executes the terminology mapper XML against H2 in MySQL mode.
 */
@SpringBootTest(properties = {
        "spring.datasource.url=jdbc:h2:mem:terminology;MODE=MySQL;"
                + "DATABASE_TO_LOWER=TRUE;DB_CLOSE_DELAY=-1",
        "spring.datasource.driver-class-name=org.h2.Driver",
        "spring.datasource.username=sa",
        "spring.datasource.password=",
        "spring.flyway.enabled=false"
})
@Sql("/db/test/terminology_mapper_h2.sql")
class TerminologyMapperTests {

    @Autowired
    private TerminologyPersistenceMapper persistenceMapper;

    @Autowired
    private TerminologyReviewMapper reviewMapper;

    @Autowired
    private JdbcTemplate jdbcTemplate;

    @Test
    void persistenceMapperWritesConceptsMappingsReviewsAndCodeMappings() {
        assertEquals(0, persistenceMapper.countConcept("LC-1", "v1"));
        persistenceMapper.upsertConcept(new ConceptRow(
                "LC-1", "disease", "高血压", "定义", "v1"
        ));
        assertEquals(1, persistenceMapper.countConcept("LC-1", "v1"));
        persistenceMapper.upsertConcept(new ConceptRow(
                "LC-1", "disease", "原发性高血压", "定义2", "v1"
        ));
        assertEquals(
                "原发性高血压",
                jdbcTemplate.queryForObject(
                        "SELECT preferred_name FROM terminology_concept "
                                + "WHERE concept_id = ? AND terminology_version = ?",
                        String.class, "LC-1", "v1"
                )
        );

        persistenceMapper.upsertConceptCode(new ConceptCodeRow(
                "LC-1", "v1", "ICD-11", "BA00", "2026", "related", 1
        ));
        persistenceMapper.upsertConceptCode(new ConceptCodeRow(
                "LC-1", "v1", "ICD-11", "BA00", "2026", "equivalent", 0
        ));
        assertEquals(
                1,
                jdbcTemplate.queryForObject(
                        "SELECT COUNT(*) FROM terminology_concept_code",
                        Integer.class
                )
        );

        persistenceMapper.upsertDescription(new DescriptionRow(
                "LC-1-PAYLOAD-PREFERRED", "LC-1", "v1", "高血压", "高血压"
        ));
        assertEquals(
                1,
                jdbcTemplate.queryForObject(
                        "SELECT COUNT(*) FROM terminology_description",
                        Integer.class
                )
        );

        TerminologyMappingInsert insert = mappingInsert(
                "P-1", "高血压", "auto_approved"
        );
        persistenceMapper.insertMapping(insert);
        assertNotNull(insert.getMappingId());
        TerminologyMappingRow latest = persistenceMapper.selectLatestMapping(
                "P-1", "disease", "高血压", "v1"
        );
        assertNotNull(latest);
        assertEquals(insert.getMappingId(), latest.id());
        assertEquals("auto_approved", latest.decision());

        persistenceMapper.updateMappingResult(new TerminologyMappingUpdate(
                "diagnosis", "高血压", "LC-1", BigDecimal.valueOf(0.95),
                "human_corrected", "{\"x\":1}", "BA00", "原发性高血压",
                "http://icd/BA00", "2026", insert.getMappingId()
        ));
        Map<String, Object> updated = jdbcTemplate.queryForMap(
                "SELECT decision, icd11_code FROM terminology_mapping "
                        + "WHERE mapping_id = ?",
                insert.getMappingId()
        );
        assertEquals("human_corrected", updated.get("decision"));
        assertEquals("BA00", updated.get("icd11_code"));

        persistenceMapper.updateMappingIcd(new TerminologyMappingIcdUpdate(
                "BA01", "高血压病", "http://icd/BA01", "2027", "{\"y\":2}",
                insert.getMappingId()
        ));
        assertEquals(
                "BA01",
                jdbcTemplate.queryForObject(
                        "SELECT icd11_code FROM terminology_mapping "
                                + "WHERE mapping_id = ?",
                        String.class, insert.getMappingId()
                )
        );

        long mappingId = insert.getMappingId();
        persistenceMapper.insertReview(mappingId, "pending");
        assertEquals(1, persistenceMapper.countOpenReviews("disease", "高血压", "v1"));
        assertEquals(0, persistenceMapper.countLearned("disease", "高血压", "v1"));

        List<TerminologyPendingReviewRow> pending =
                persistenceMapper.selectPendingReviews("P-1");
        assertEquals(1, pending.size());
        assertEquals("disease", pending.get(0).termType());
        assertEquals("高血压", pending.get(0).normalizedTerm());
        assertEquals("v1", pending.get(0).version());

        persistenceMapper.supersedePendingForMapping(mappingId, "rerun");
        assertEquals(0, persistenceMapper.countOpenReviews("disease", "高血压", "v1"));

        persistenceMapper.insertReview(mappingId, "pending");
        long reviewId = jdbcTemplate.queryForObject(
                "SELECT review_id FROM terminology_review "
                        + "WHERE mapping_id = ? AND status = 'pending' "
                        + "ORDER BY review_id DESC LIMIT 1",
                Long.class, mappingId
        );
        persistenceMapper.supersedeReviews(List.of(reviewId), "stale");
        assertTrue(persistenceMapper.selectPendingReviews("P-1").isEmpty());

        assertEquals(
                0,
                persistenceMapper.countDiagnosisCodeMapping(
                        "P-1", "高血压", "BA01", "2027"
                )
        );
        persistenceMapper.insertDiagnosisCodeMapping(
                new DiagnosisCodeMappingInsert(
                        "P-1", "diagnosis", "高血压", "高血压", "LC-1",
                        "BA01", "高血压病", "http://icd/BA01",
                        "http://icd/foundation/BA01", "2027", "MMS",
                        BigDecimal.valueOf(0.9), BigDecimal.valueOf(0.95),
                        "human_corrected", "{\"z\":3}", "v1"
                )
        );
        assertEquals(
                1,
                persistenceMapper.countDiagnosisCodeMapping(
                        "P-1", "高血压", "BA01", "2027"
                )
        );
    }

    @Test
    void catalogVersionAndRulesUpsert() {
        persistenceMapper.upsertVersion(
                "v1", "{\"ICD-11-MMS\":\"2026-01\"}"
        );
        persistenceMapper.upsertVersion(
                "v1", "{\"ICD-11-MMS\":\"2026-02\"}"
        );
        Map<String, Object> version = jdbcTemplate.queryForMap(
                "SELECT system_versions, status FROM terminology_version "
                        + "WHERE version_id = 'v1'"
        );
        assertEquals("{\"ICD-11-MMS\":\"2026-02\"}", version.get("system_versions"));
        assertEquals("active", version.get("status"));

        persistenceMapper.upsertRule(new RuleRow(
                "r1", "disease", "^x", "", "v1"
        ));
        persistenceMapper.upsertRule(new RuleRow(
                "r1", "disease", "^y", "", "v1"
        ));
        assertEquals(
                1,
                jdbcTemplate.queryForObject(
                        "SELECT COUNT(*) FROM terminology_rule", Integer.class
                )
        );
        assertEquals(
                "^y",
                jdbcTemplate.queryForObject(
                        "SELECT pattern_text FROM terminology_rule "
                                + "WHERE rule_id = 'r1'",
                        String.class
                )
        );
    }

    @Test
    void catalogSnapshotHelpersDeactivateAndDelete() {
        persistenceMapper.upsertConcept(new ConceptRow(
                "LC-1", "disease", "高血压", "", "v1"
        ));
        persistenceMapper.upsertConceptCode(new ConceptCodeRow(
                "LC-1", "v1", "ICD-10-CM", "I10", "2026", "equivalent", 1
        ));
        persistenceMapper.upsertDescription(new DescriptionRow(
                "LC-1-D001", "LC-1", "v1", "高血压", "高血压"
        ));
        persistenceMapper.upsertRule(new RuleRow(
                "r1", "disease", "^x", "", "v1"
        ));

        persistenceMapper.deactivateConcepts("v1");
        persistenceMapper.deleteConceptCodes("v1");
        persistenceMapper.deleteDescriptions("v1");
        persistenceMapper.deleteRules("v1");

        assertEquals(
                0,
                jdbcTemplate.queryForObject(
                        "SELECT COUNT(*) FROM terminology_concept "
                                + "WHERE terminology_version = 'v1' AND active = 1",
                        Integer.class
                )
        );
        assertEquals(
                0,
                jdbcTemplate.queryForObject(
                        "SELECT COUNT(*) FROM terminology_concept_code "
                                + "WHERE terminology_version = 'v1'",
                        Integer.class
                )
        );
        assertEquals(
                0,
                jdbcTemplate.queryForObject(
                        "SELECT COUNT(*) FROM terminology_description "
                                + "WHERE terminology_version = 'v1'",
                        Integer.class
                )
        );
        assertEquals(
                0,
                jdbcTemplate.queryForObject(
                        "SELECT COUNT(*) FROM terminology_rule "
                                + "WHERE terminology_version = 'v1'",
                        Integer.class
                )
        );
        assertEquals(
                "高血压",
                jdbcTemplate.queryForObject(
                        "SELECT preferred_name FROM terminology_concept "
                                + "WHERE concept_id = 'LC-1' "
                                + "AND terminology_version = 'v1'",
                        String.class
                )
        );
    }

    @Test
    void reviewMapperScopesStatsEnqueueAndDecisionApplication() {
        persistenceMapper.upsertConcept(new ConceptRow(
                "LC-1", "disease", "高血压", "", "v1"
        ));
        persistenceMapper.upsertConcept(new ConceptRow(
                "LC-2", "disease", "糖尿病", "", "v1"
        ));

        TerminologyMappingInsert first = mappingInsert(
                "P-1", "高血压", "auto_approved"
        );
        TerminologyMappingInsert second = mappingInsert(
                "P-1", "糖尿病", "auto_approved"
        );
        TerminologyMappingInsert third = mappingInsert(
                "P-2", "冠心病", "auto_approved"
        );
        persistenceMapper.insertMapping(first);
        persistenceMapper.insertMapping(second);
        persistenceMapper.insertMapping(third);

        persistenceMapper.insertReview(first.getMappingId(), "pending");
        persistenceMapper.insertReview(second.getMappingId(), "pending_confirmation");
        long firstReviewId = jdbcTemplate.queryForObject(
                "SELECT review_id FROM terminology_review WHERE mapping_id = ?",
                Long.class, first.getMappingId()
        );
        reviewMapper.upsertLearned(new TerminologyLearnedRow(
                "糖尿病", "糖尿病", "糖尿病", "disease", "LC-2",
                "human_approved", "v1", "reviewer", null,
                second.getMappingId(), "learned"
        ));

        assertEquals(2, reviewMapper.countReviews(null));
        assertEquals(1, reviewMapper.countReviews("pending"));
        assertEquals(1, reviewMapper.countReviews("pending_confirmation"));

        List<Map<String, Object>> reviews = reviewMapper.selectReviews(null, 10, 0);
        assertEquals(2, reviews.size());
        assertTrue(reviews.stream().anyMatch(
                row -> "pending".equals(row.get("review_status"))
        ));

        Map<String, Object> review = reviewMapper.selectReviewById(firstReviewId);
        assertEquals("P-1", review.get("patient_id"));
        assertEquals("pending", review.get("review_status"));

        assertEquals(2, reviewMapper.groupByStatus().size());
        assertEquals(1, reviewMapper.countByStatus("pending"));
        assertEquals(2, reviewMapper.countPendingDistinctTerms());
        assertEquals(3, reviewMapper.countAutoApprovedDistinctTerms());
        assertEquals(1, reviewMapper.countLearned());

        List<Map<String, Object>> enqueue = reviewMapper.selectAutoApprovedToEnqueue();
        assertEquals(1, enqueue.size());
        assertEquals(
                third.getMappingId(),
                ((Number) enqueue.get(0).get("mapping_id")).longValue()
        );

        assertEquals(1, reviewMapper.searchConcepts("%高%", 10).size());
        assertEquals(1, reviewMapper.countActiveConcept("LC-1", "v1"));
        assertEquals(0, reviewMapper.countActiveConcept("missing", "v1"));

        assertEquals(1, reviewMapper.updateReviewResolution(
                firstReviewId, "approved", "reviewer", "LC-1", "v1", "ok"
        ));
        Map<String, Object> resolved = reviewMapper.selectReviewById(firstReviewId);
        assertEquals("approved", resolved.get("review_status"));
        assertEquals(
                "reviewer",
                jdbcTemplate.queryForObject(
                        "SELECT reviewer FROM terminology_review WHERE review_id = ?",
                        String.class, firstReviewId
                )
        );

        assertEquals(1, reviewMapper.updateMappingDecision(
                first.getMappingId(), "LC-1", "human_approved"
        ));
        assertEquals(
                "human_approved",
                jdbcTemplate.queryForObject(
                        "SELECT decision FROM terminology_mapping "
                                + "WHERE mapping_id = ?",
                        String.class, first.getMappingId()
                )
        );

        reviewMapper.upsertLearned(new TerminologyLearnedRow(
                "高血压", "高血压", "高血压", "disease", "LC-1",
                "human_approved", "v1", "reviewer", firstReviewId,
                first.getMappingId(), "learned"
        ));
        reviewMapper.upsertLearned(new TerminologyLearnedRow(
                "高血压", "高血压", "高血压", "disease", "LC-1",
                "human_corrected", "v1", "reviewer", firstReviewId,
                first.getMappingId(), "updated"
        ));
        assertEquals(2, reviewMapper.countLearned());
        assertEquals(
                "human_corrected",
                jdbcTemplate.queryForObject(
                        "SELECT decision FROM terminology_learned "
                                + "WHERE term_type = 'disease' AND match_key = '高血压'",
                        String.class
                )
        );
    }

    private TerminologyMappingInsert mappingInsert(
            String patientId, String normalizedTerm, String decision
    ) {
        TerminologyMappingInsert row = new TerminologyMappingInsert();
        row.setPatientId(patientId);
        row.setSourceField("diagnosis");
        row.setRawTerm(normalizedTerm);
        row.setNormalizedTerm(normalizedTerm);
        row.setTermType("disease");
        row.setConfidence(BigDecimal.valueOf(0.9));
        row.setDecision(decision);
        row.setMatchEvidence("{}");
        row.setTerminologyVersion("v1");
        row.setIcd11Code("BA00");
        row.setIcd11Title("title");
        row.setIcd11Uri("uri");
        row.setIcd11ReleaseId("2026");
        return row;
    }
}
