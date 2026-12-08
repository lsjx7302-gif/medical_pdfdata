package com.hospital.medical.admin.clinical;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.math.BigDecimal;
import java.sql.Timestamp;
import java.util.List;
import java.util.Map;

import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.test.context.jdbc.Sql;

import com.hospital.medical.admin.clinical.dto.BloodPressureRow;
import com.hospital.medical.admin.clinical.dto.ClinicalIndicatorRow;
import com.hospital.medical.admin.clinical.dto.DiagnosisFactRow;
import com.hospital.medical.admin.clinical.dto.DiagnosisInfoRow;
import com.hospital.medical.admin.clinical.dto.LabInfoRow;
import com.hospital.medical.admin.clinical.dto.MedicalEventRow;
import com.hospital.medical.admin.clinical.dto.PatientUpsertRow;
import com.hospital.medical.admin.clinical.dto.SourceDocumentRow;

/**
 * Executes the clinical mapper XML against H2 in MySQL mode. MySQL-only
 * statements (the archive retention interval delete) are not exercised.
 */
@SpringBootTest(properties = {
        "spring.datasource.url=jdbc:h2:mem:clinical;MODE=MySQL;"
                + "DATABASE_TO_LOWER=TRUE;DB_CLOSE_DELAY=-1",
        "spring.datasource.driver-class-name=org.h2.Driver",
        "spring.datasource.username=sa",
        "spring.datasource.password=",
        "spring.flyway.enabled=false"
})
@Sql("/db/test/clinical_mapper_h2.sql")
class ClinicalMapperTests {

    @Autowired
    private ClinicalQueryMapper queryMapper;

    @Autowired
    private ClinicalPersistenceMapper persistenceMapper;

    @Autowired
    private ArchiveMapper archiveMapper;

    @Autowired
    private JdbcTemplate jdbcTemplate;

    @Test
    void persistsFactsAndServesOrderedQueryMaps() {
        persistenceMapper.upsertPatient(new PatientUpsertRow(
                "P-1", "男", "50", "张*", "ID-1"
        ));
        persistenceMapper.ensureVisit("V-1");
        persistenceMapper.insertSourceDocument(new SourceDocumentRow(
                "SRC-V-1", "P-1", "V-1", "case.pdf", "/tmp/case.pdf", "pdf",
                "hash-1"
        ));
        persistenceMapper.insertMedicalEvent(new MedicalEventRow(
                "E-1", "P-1", "V-1", "入院", "入院记录",
                Timestamp.valueOf("2026-01-01 08:00:00"), null, "day", "内科",
                "医生", 1, 1, "SRC-V-1", 0, 10, "raw", BigDecimal.valueOf(0.9)
        ));
        persistenceMapper.insertBloodPressure(new BloodPressureRow(
                "BP-1", "P-1", "V-1", null, "120", "80", "mmHg",
                Timestamp.valueOf("2026-01-01 08:00:00"), "2026-01-01 08:00",
                "exact", null, null, "text", null, "入院", "内科", "SRC-V-1",
                1, "source", BigDecimal.valueOf(0.9), null, 0, "动态", "已确认",
                null, null, null, null, null, null, null, null, 0, null, 0
        ));
        persistenceMapper.insertDiagnosisFact(new DiagnosisFactRow(
                "D-1", "P-1", "V-1", null, "高血压", "高血压", "BA00",
                "confirmed", "出院", null, null, null, "内科", "入院", "依据",
                1, "text", BigDecimal.valueOf(0.9), null, 0, 0, null, 0,
                "已确认"
        ));

        assertEquals(1, queryMapper.countPatients());
        List<Map<String, Object>> patients = queryMapper.selectPatients(10, 0);
        assertEquals(1, patients.size());
        assertEquals(
                List.of("patient_id", "masked_name", "masked_identifier",
                        "gender", "age", "created_at", "updated_at"),
                List.copyOf(patients.get(0).keySet())
        );
        assertEquals("P-1", patients.get(0).get("patient_id"));
        assertEquals("张*", patients.get(0).get("masked_name"));

        assertEquals("P-1", queryMapper.selectPatientIdForVisit("V-1"));
        assertEquals(1, queryMapper.countVisitsForPatient("P-1"));
        List<Map<String, Object>> visitsForPatient =
                queryMapper.selectVisitsForPatient("P-1");
        assertEquals(1, visitsForPatient.size());
        Map<String, Object> visit = visitsForPatient.get(0);
        assertEquals("内科", visit.get("department"));
        assertNotNull(visit.get("first_event_time"));
        assertEquals(1, ((Number) visit.get("event_count")).intValue());
        assertEquals(1, ((Number) visit.get("blood_pressure_count")).intValue());
        assertEquals(1, ((Number) visit.get("diagnosis_count")).intValue());
        assertEquals(1, queryMapper.selectVisits(10, 0).size());
        assertEquals(1, queryMapper.selectEvents("V-1").size());
        assertEquals(1, queryMapper.selectBloodPressures("V-1").size());
        assertEquals(1, queryMapper.selectDiagnoses("V-1").size());
        assertEquals(1, queryMapper.selectSourceDocuments("V-1").size());

        assertEquals("BP-1", queryMapper.selectBloodPressureById("BP-1").get("bp_id"));
        assertEquals("D-1", queryMapper.selectDiagnosisById("D-1").get("diagnosis_id"));
        assertEquals("E-1", queryMapper.selectEventById("E-1").get("event_id"));
        assertEquals("V-1", queryMapper.selectVisitSummary("V-1").get("visit_id"));
        assertNull(queryMapper.selectVisitSummary("missing"));
        assertNull(queryMapper.selectBloodPressureById("missing"));
    }

    @Test
    void persistsReportRowsAndArchivesTheVisit() {
        persistenceMapper.insertClinicalIndicator(new ClinicalIndicatorRow(
                "P-1", "120/80mmHg", Timestamp.valueOf("2026-01-01 08:00:00"),
                "正常", "", "", "", "", "", "", null, null, "", null, "",
                "", "source", BigDecimal.valueOf(0.9), "待复核",
                Timestamp.valueOf("2026-01-01 08:00:00"), "V-1", null, null,
                null, null, 0
        ));
        persistenceMapper.insertDiagnosisInfo(new DiagnosisInfoRow(
                "P-1", "高血压", "BA00", "原发性高血压", "内科", null,
                "出院", "confirmed", "", "", "", "依据", "V-1", null, null,
                null, 0, "已确认", BigDecimal.valueOf(0.9), null, 0
        ));
        persistenceMapper.insertLabInfo(new LabInfoRow(
                "P-1", "血糖", "C-1", "血糖", "5.6", "5.6", "mmol/L", "血清",
                null, "", "", "正常", "", "", "", "",
                BigDecimal.valueOf(0.9), "LOINC-1", "Glucose", "V-1", "LAB-1",
                null, "已确认", null, 0
        ));

        assertEquals(1, queryMapper.selectClinicalIndicators("P-1").size());
        assertEquals(1, queryMapper.selectDiagnosisInfos("P-1").size());
        assertEquals(1, queryMapper.selectLabs("P-1").size());

        Long labId = jdbcTemplate.queryForObject(
                "SELECT lab_id FROM lab_info LIMIT 1", Long.class
        );
        assertEquals("血糖", queryMapper.selectLabById(labId).get("item_name"));
        assertEquals(
                "血糖",
                queryMapper.selectLabBySourceFactId("LAB-1").get("item_name")
        );

        archiveMapper.insertArchive("V-1", "raw text", "{\"raw\":{}}", 1);
        assertEquals(
                List.of("{\"raw\":{}}"),
                archiveMapper.selectLatestStructuredJson("V-1")
        );
        assertEquals(
                "raw text",
                archiveMapper.selectLatestArchive("V-1").get(0).get("raw_text")
        );
        assertNotNull(queryMapper.selectLatestArchiveCreatedAt("V-1"));

        archiveMapper.deleteByVisitId("V-1");
        assertTrue(archiveMapper.selectLatestStructuredJson("V-1").isEmpty());
    }

    @Test
    void deletesArchivesOlderThanTheRetentionWindow() {
        archiveMapper.insertArchive("V-OLD", "old", "{}", 1);
        archiveMapper.insertArchive("V-NEW", "new", "{}", 1);
        jdbcTemplate.update(
                "UPDATE medical_record "
                        + "SET created_at = TIMESTAMPADD(DAY, -30, NOW()) "
                        + "WHERE visit_id = ?",
                "V-OLD"
        );

        archiveMapper.deleteOlderThanDays(7);

        assertTrue(archiveMapper.selectLatestStructuredJson("V-OLD").isEmpty());
        assertEquals(
                List.of("{}"),
                archiveMapper.selectLatestStructuredJson("V-NEW")
        );
    }

    @Test
    void filtersPatientsByMaskedNameIdentifierAndPatientId() {
        persistenceMapper.upsertPatient(new PatientUpsertRow(
                "P-1", "男", "50", "张*", "8****2"
        ));
        persistenceMapper.upsertPatient(new PatientUpsertRow(
                "P-2", "女", "40", "李*", "1****9"
        ));

        assertEquals(1, queryMapper.countPatientsFiltered("张"));
        List<Map<String, Object>> byName =
                queryMapper.selectPatientsFiltered("张", 10, 0);
        assertEquals(1, byName.size());
        assertEquals("P-1", byName.get(0).get("patient_id"));

        assertEquals(1, queryMapper.countPatientsFiltered("8****2"));
        assertEquals(1, queryMapper.countPatientsFiltered("P-2"));
        assertEquals(0, queryMapper.countPatientsFiltered("不存在"));
    }

    @Test
    void upsertPatientUpdatesExistingRows() {
        persistenceMapper.upsertPatient(new PatientUpsertRow(
                "P-1", "男", "50", "张*", "ID-1"
        ));
        persistenceMapper.upsertPatient(new PatientUpsertRow(
                "P-1", "男", "51", "李*", "ID-2"
        ));

        assertEquals(1, queryMapper.countPatients());
        Map<String, Object> patient = queryMapper.selectPatientSummary("P-1").get(0);
        assertEquals("51", patient.get("age"));
        assertEquals("李*", patient.get("masked_name"));
    }
}
