package com.hospital.medical.admin.review;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotNull;

import java.sql.Timestamp;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.test.context.jdbc.Sql;

import com.hospital.medical.admin.review.dto.ReviewTaskUpsertRow;

/**
 * Executes the review mapper XML against H2 in MySQL mode.
 */
@SpringBootTest(properties = {
        "spring.datasource.url=jdbc:h2:mem:review;MODE=MySQL;"
                + "DATABASE_TO_LOWER=TRUE;DB_CLOSE_DELAY=-1",
        "spring.datasource.driver-class-name=org.h2.Driver",
        "spring.datasource.username=sa",
        "spring.datasource.password=",
        "spring.flyway.enabled=false"
})
@Sql("/db/test/review_mapper_h2.sql")
class ReviewMapperTests {

    @Autowired
    private ReviewTaskMapper taskMapper;

    @Autowired
    private ReviewSyncMapper syncMapper;

    @Autowired
    private JdbcTemplate jdbcTemplate;

    @Test
    void taskQueriesStatsAndActions() {
        jdbcTemplate.update(
                "INSERT INTO patient_info "
                        + "(patient_id, masked_name, masked_identifier) "
                        + "VALUES (?, ?, ?)",
                "P-1", "张*", "8****2"
        );
        jdbcTemplate.update(
                "INSERT INTO patient_info "
                        + "(patient_id, masked_name, masked_identifier) "
                        + "VALUES (?, ?, ?)",
                "P-2", "李*", "1****9"
        );
        jdbcTemplate.update(
                "INSERT INTO visit (visit_id, created_at) VALUES (?, ?)",
                "V-1", Timestamp.valueOf("2026-01-01 08:00:00")
        );

        syncMapper.upsertTask(task(
                "BP_REVIEW", "BP", "BP-1", "P-1", "V-1", "HIGH", 10
        ));
        syncMapper.upsertTask(task(
                "LAB_REVIEW", "LAB", "L-1", "P-1", "V-1", "MEDIUM", 50
        ));
        syncMapper.upsertTask(task(
                "DIAGNOSIS_REVIEW", "DIAGNOSIS", "D-1", "P-2", null, "HIGH", 10
        ));

        assertEquals(3, taskMapper.countAll());
        assertEquals(3, taskMapper.countOpen());
        assertEquals(3, taskMapper.count(null, null, null, null));
        assertEquals(3, taskMapper.count("OPEN", null, null, null));
        assertEquals(3, taskMapper.count("ACTIVE", null, null, null));
        assertEquals(1, taskMapper.count(null, "LAB_REVIEW", null, null));
        assertEquals(2, taskMapper.count(null, null, "P-1", null));
        assertEquals(2, taskMapper.count(null, null, null, "V-1"));
        assertEquals(2, taskMapper.selectPage(
                null, null, null, null, 2, 0
        ).size());
        Map<String, Object> firstTask = taskMapper.selectPage(
                null, null, null, null, 1, 0
        ).get(0);
        assertEquals("张*", firstTask.get("masked_name"));
        assertEquals("8****2", firstTask.get("masked_identifier"));
        assertNotNull(firstTask.get("visit_created_at"));

        assertEquals(1, taskMapper.groupByStatus().size());
        assertEquals(3, taskMapper.groupByType().size());
        Map<String, Long> severities = grouped(taskMapper.groupBySeverity());
        assertEquals(2L, severities.get("HIGH"));
        assertEquals(1L, severities.get("MEDIUM"));
        assertEquals(0, taskMapper.countClosed());
        Map<String, Long> activeSeverities = grouped(taskMapper.groupActiveBySeverity());
        assertEquals(2L, activeSeverities.get("HIGH"));
        assertEquals(1L, activeSeverities.get("MEDIUM"));
        Map<String, Long> activeTypes = grouped(taskMapper.groupActiveByType());
        assertEquals(1L, activeTypes.get("BP_REVIEW"));
        assertEquals(1L, activeTypes.get("LAB_REVIEW"));
        assertEquals(1L, activeTypes.get("DIAGNOSIS_REVIEW"));

        long id = ((Number) taskMapper.selectPage(
                "OPEN", "BP_REVIEW", null, null, 1, 0
        ).get(0).get("id")).longValue();

        assertEquals(1, taskMapper.claim(id, 7L));
        Map<String, Object> claimed = taskMapper.selectById(id);
        assertEquals("CLAIMED", claimed.get("status"));
        assertEquals(7L, ((Number) claimed.get("assigned_to")).longValue());
        assertEquals(3, taskMapper.count("ACTIVE", null, null, null));
        assertEquals(1, taskMapper.count("CLAIMED", null, null, null));

        assertEquals(1, taskMapper.resolve(id, "FIXED", "done"));
        Map<String, Object> resolved = taskMapper.selectById(id);
        assertEquals("RESOLVED", resolved.get("status"));
        assertEquals("FIXED", resolved.get("resolution"));
        assertNotNull(resolved.get("resolved_at"));

        assertEquals(1, taskMapper.reopen(id, "again"));
        assertEquals("OPEN", taskMapper.selectById(id).get("status"));

        assertEquals(1, taskMapper.dismiss(id, "skip"));
        assertEquals("DISMISSED", taskMapper.selectById(id).get("status"));
        assertEquals(1, taskMapper.countClosed());
        assertEquals(2, taskMapper.countOpen());

        assertEquals(1, taskMapper.insertAction(
                id, "COMMENT", 7L, "note", "{}"
        ));
        Integer actions = jdbcTemplate.queryForObject(
                "SELECT COUNT(*) FROM review_action WHERE task_id = ?",
                Integer.class,
                id
        );
        assertEquals(1, actions);
    }

    @Test
    void syncCandidateQueriesRespectTheirRules() {
        jdbcTemplate.update(
                "INSERT INTO blood_pressure "
                        + "(bp_id, patient_id, visit_id, systolic, diastolic, "
                        + "measurement_time, review_status, time_precision, confidence) "
                        + "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                "BP-1", "P-1", "V-1", "120", "80",
                Timestamp.valueOf("2026-01-01 08:00:00"), "待复核", "day", 0.9
        );
        jdbcTemplate.update(
                "INSERT INTO blood_pressure "
                        + "(bp_id, patient_id, visit_id, systolic, diastolic, "
                        + "measurement_time, review_status, time_precision, confidence) "
                        + "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                "BP-2", "P-1", "V-1", "120", "80",
                Timestamp.valueOf("2026-01-01 08:00:00"), "已确认", "day", 0.9
        );

        jdbcTemplate.update(
                "INSERT INTO `diagnosis` "
                        + "(diagnosis_id, patient_id, visit_id, normalized_diagnosis, "
                        + "diagnosis_status, confidence, is_noise, is_duplicate) "
                        + "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                "D-1", "P-1", "V-1", "高血压", "confirmed", 0.9, 1, 0
        );
        jdbcTemplate.update(
                "INSERT INTO `diagnosis` "
                        + "(diagnosis_id, patient_id, visit_id, normalized_diagnosis, "
                        + "diagnosis_status, confidence, is_noise, is_duplicate) "
                        + "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                "D-2", "P-1", "V-1", "糖尿病", "confirmed", 0.9, 0, 0
        );

        jdbcTemplate.update(
                "INSERT INTO lab_info "
                        + "(patient_id, visit_id, item_name, `value`, `unit`, "
                        + "measurement_time, time_source, confidence) "
                        + "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                "P-1", "V-1", "血糖", "5.6", null,
                null, "text", 0.9
        );
        jdbcTemplate.update(
                "INSERT INTO lab_info "
                        + "(patient_id, visit_id, item_name, `value`, `unit`, "
                        + "measurement_time, time_source, confidence, "
                        + "standard_concept_id, loinc_code) "
                        + "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                "P-1", "V-1", "血糖", "5.6", "mmol/L",
                Timestamp.valueOf("2026-01-01 08:00:00"), "text", 0.9,
                "C-1", "L-1"
        );

        jdbcTemplate.update(
                "INSERT INTO medical_event "
                        + "(event_id, patient_id, visit_id, event_title, confidence) "
                        + "VALUES (?, ?, ?, ?, ?)",
                "E-1", "P-1", "V-1", "低置信事件", 0.5
        );
        jdbcTemplate.update(
                "INSERT INTO medical_event "
                        + "(event_id, patient_id, visit_id, event_title, confidence) "
                        + "VALUES (?, ?, ?, ?, ?)",
                "E-2", "P-1", "V-1", "高置信事件", 0.9
        );

        jdbcTemplate.update(
                "INSERT INTO diagnosis_info (patient_id, disease_name, icd11_code) "
                        + "VALUES (?, ?, ?)",
                "P-1", "高血压", null
        );
        jdbcTemplate.update(
                "INSERT INTO diagnosis_info (patient_id, disease_name, icd11_code) "
                        + "VALUES (?, ?, ?)",
                "P-2", "糖尿病", "BA00"
        );

        assertEquals(1, syncMapper.selectBloodPressureCandidates().size());
        assertEquals(1, syncMapper.selectDiagnosisCandidates().size());
        assertEquals(1, syncMapper.selectLabCandidates().size());
        assertEquals(1, syncMapper.selectEventCandidates().size());

        List<Map<String, Object>> icd = syncMapper.selectDiagnosisIcdCandidates();
        assertEquals(1, icd.size());
        assertEquals("P-1", icd.get(0).get("patient_id"));
        assertEquals(
                1, ((Number) icd.get(0).get("missing_count")).intValue()
        );
    }

    @Test
    void upsertDeduplicatesAndAutoResolveReopens() {
        assertEquals(1, syncMapper.upsertTask(task(
                "BP_REVIEW", "BP", "BP-1", "P-1", "V-1", "MEDIUM", 50
        )));
        assertEquals(1, taskMapper.countAll());
        long id = ((Number) taskMapper.selectPage(
                null, null, null, null, 1, 0
        ).get(0).get("id")).longValue();

        syncMapper.upsertTask(task(
                "BP_REVIEW", "BP", "BP-1", "P-1", "V-1", "HIGH", 10
        ));
        assertEquals(1, taskMapper.countAll());
        Map<String, Object> updated = taskMapper.selectById(id);
        assertEquals("HIGH", updated.get("severity"));
        assertEquals(10, ((Number) updated.get("priority")).intValue());

        jdbcTemplate.update(
                "UPDATE review_task "
                        + "SET last_seen_at = TIMESTAMPADD(DAY, -1, NOW()) "
                        + "WHERE dedupe_key = ?",
                "BP:BP-1"
        );
        assertEquals(1, syncMapper.autoResolveStale(
                new Timestamp(System.currentTimeMillis())
        ));
        assertEquals(
                "AUTO_RESOLVED", taskMapper.selectById(id).get("status")
        );
        assertEquals(0, syncMapper.countOpen());

        syncMapper.upsertTask(task(
                "BP_REVIEW", "BP", "BP-1", "P-1", "V-1", "HIGH", 10
        ));
        syncMapper.reopenAutoResolved("BP:BP-1");
        assertEquals("OPEN", taskMapper.selectById(id).get("status"));
        assertEquals(1, syncMapper.countOpen());
    }

    private ReviewTaskUpsertRow task(
            String taskType, String entityType, String entityKey,
            String patientId, String visitId, String severity, int priority
    ) {
        return new ReviewTaskUpsertRow(
                taskType,
                entityType,
                entityKey,
                null,
                patientId,
                visitId,
                "clinical",
                null,
                null,
                "[\"RULE\"]",
                severity,
                priority,
                "task " + entityKey,
                "{\"key\":\"value\"}",
                entityType + ":" + entityKey,
                Timestamp.valueOf("2026-01-01 00:00:00")
        );
    }

    private Map<String, Long> grouped(List<Map<String, Object>> rows) {
        Map<String, Long> result = new LinkedHashMap<>();
        for (Map<String, Object> row : rows) {
            result.put(
                    String.valueOf(row.get("group_key")),
                    ((Number) row.get("group_total")).longValue()
            );
        }
        return result;
    }
}
