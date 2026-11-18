package com.hospital.medical.admin.clinical.persistence;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.junit.jupiter.api.Assertions.fail;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.HashSet;
import java.util.List;
import java.util.Set;
import java.util.stream.Stream;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.condition.EnabledIfEnvironmentVariable;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.core.env.Environment;
import org.springframework.jdbc.core.JdbcTemplate;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.hospital.medical.admin.integration.python.dto.ExtractionPayload;

/**
 * Compares Java clinical persistence with the payload fixtures produced by the
 * Python extraction pipeline. Run only against a dedicated temporary database.
 */
@SpringBootTest
@EnabledIfEnvironmentVariable(named = "MEDICAL_PARITY_TEST", matches = "true")
class ClinicalPersistenceParityTests {

    private static final Path FIXTURE_DIR = Path.of("src/test/resources/parity");

    @Autowired
    private ClinicalPersistenceService persistenceService;

    @Autowired
    private JdbcTemplate jdbcTemplate;

    @Autowired
    private ObjectMapper objectMapper;

    @Autowired
    private Environment environment;

    @Test
    void persistsAllFixturePayloadsWithMatchingCounts() throws IOException {
        String datasourceUrl = environment.getProperty("spring.datasource.url", "");
        if (!datasourceUrl.toLowerCase().contains("parity")) {
            fail("refusing to run parity test against non-parity database: " + datasourceUrl);
        }
        assertTrue(Files.isDirectory(FIXTURE_DIR), "missing parity fixture directory");

        List<Path> fixtures;
        try (Stream<Path> files = Files.list(FIXTURE_DIR)) {
            fixtures = files.filter(path -> path.toString().endsWith(".json")).toList();
        }
        assertTrue(!fixtures.isEmpty(), "no parity fixtures found");

        clearClinicalTables();

        Set<String> patientIds = new HashSet<>();
        Set<String> visitIds = new HashSet<>();
        int sourceDocuments = 0;
        int events = 0;
        int bloodPressures = 0;
        int diagnoses = 0;
        int clinicalIndicators = 0;
        int diagnosisInfos = 0;
        int labInfos = 0;
        int terminologyMappings = 0;
        int pendingReviews = 0;
        int diagnosisCodeMappings = 0;

        for (Path fixture : fixtures) {
            ExtractionPayload payload = objectMapper.readValue(
                    fixture.toFile(), ExtractionPayload.class
            );
            persistenceService.persist(payload);

            String patientId = payload.patientId();
            String visitId = payload.visitId();
            patientIds.add(patientId);
            visitIds.add(visitId);

            JsonNode raw = payload.raw();
            // Python writes facts with INSERT ... ON DUPLICATE KEY UPDATE, so
            // duplicate IDs inside one payload collapse to one row.
            int fixtureSourceDocuments = uniqueIds(
                    raw, "source_documents", "source_document_id"
            );
            int fixtureEvents = uniqueIds(raw, "medical_events", "event_id");
            int fixtureBloodPressures = uniqueIds(raw, "blood_pressures", "bp_id");
            int fixtureDiagnoses = uniqueIds(raw, "diagnosis_facts", "diagnosis_id");
            int fixtureClinicalIndicators = size(payload.reportRows(), "blood_pressure");
            int fixtureDiagnosisInfos = size(payload.reportRows(), "diagnosis");
            int fixtureLabInfos = size(payload.reportRows(), "lab_result");

            sourceDocuments += fixtureSourceDocuments;
            events += fixtureEvents;
            bloodPressures += fixtureBloodPressures;
            diagnoses += fixtureDiagnoses;
            clinicalIndicators += fixtureClinicalIndicators;
            diagnosisInfos += fixtureDiagnosisInfos;
            labInfos += fixtureLabInfos;

            JsonNode terms = payload.terminologyTerms();
            int fixtureMappings = 0;
            int fixturePending = 0;
            Set<String> fixtureDiagnosisKeys = new HashSet<>();
            if (terms != null && terms.isArray()) {
                for (JsonNode term : terms) {
                    String rawTerm = term.path("raw_term").asText("");
                    if (rawTerm.isBlank()) {
                        continue;
                    }
                    fixtureMappings++;
                    String decision = term.path("decision").asText("unmapped");
                    if ("needs_review".equals(decision) || "unmapped".equals(decision)) {
                        fixturePending++;
                    }
                    String termType = term.path("term_type").asText("unknown");
                    String code = term.path("icd11_selected").path("code").asText("");
                    if ("disease".equals(termType) && !code.isBlank()) {
                        String normalized = term.path("normalized_term").asText("");
                        if (normalized.isBlank()) {
                            normalized = rawTerm;
                        }
                        String release = term.path("icd11_lookup")
                                .path("release_id").asText("");
                        fixtureDiagnosisKeys.add(
                                patientId + "|" + normalized + "|" + code + "|" + release
                        );
                    }
                }
            }
            terminologyMappings += fixtureMappings;
            pendingReviews += fixturePending;
            diagnosisCodeMappings += fixtureDiagnosisKeys.size();

            assertEquals(
                    fixtureMappings,
                    countByPatient("terminology_mapping", patientId),
                    fixture.getFileName() + " terminology_mapping"
            );
            assertEquals(
                    fixturePending,
                    countPendingReviews(patientId),
                    fixture.getFileName() + " terminology_review"
            );
            assertEquals(
                    fixtureDiagnosisKeys.size(),
                    countByPatient("diagnosis_code_mapping", patientId),
                    fixture.getFileName() + " diagnosis_code_mapping"
            );

            assertEquals(
                    fixtureSourceDocuments,
                    countByVisit("source_document", visitId),
                    fixture.getFileName() + " source_document"
            );
            assertEquals(
                    fixtureEvents,
                    countByVisit("medical_event", visitId),
                    fixture.getFileName() + " medical_event"
            );
            assertEquals(
                    fixtureBloodPressures,
                    countByVisit("blood_pressure", visitId),
                    fixture.getFileName() + " blood_pressure"
            );
            assertEquals(
                    fixtureDiagnoses,
                    countByVisit("diagnosis", visitId),
                    fixture.getFileName() + " diagnosis"
            );
            assertEquals(
                    fixtureClinicalIndicators,
                    countByPatient("clinical_indicator", patientId),
                    fixture.getFileName() + " clinical_indicator"
            );
            assertEquals(
                    fixtureDiagnosisInfos,
                    countByPatient("diagnosis_info", patientId),
                    fixture.getFileName() + " diagnosis_info"
            );
            assertEquals(
                    fixtureLabInfos,
                    countByPatient("lab_info", patientId),
                    fixture.getFileName() + " lab_info"
            );
        }

        assertEquals(patientIds.size(), count("patient_info"));
        assertEquals(visitIds.size(), count("visit"));
        assertEquals(sourceDocuments, count("source_document"));
        assertEquals(events, count("medical_event"));
        assertEquals(bloodPressures, count("blood_pressure"));
        assertEquals(diagnoses, count("diagnosis"));
        assertEquals(clinicalIndicators, count("clinical_indicator"));
        assertEquals(diagnosisInfos, count("diagnosis_info"));
        assertEquals(labInfos, count("lab_info"));
        assertEquals(terminologyMappings, count("terminology_mapping"));
        assertEquals(pendingReviews, countPendingReviews());
        assertEquals(diagnosisCodeMappings, count("diagnosis_code_mapping"));
        assertEquals(visitIds.size(), count("medical_record"));

        assertSampleFields(fixtures);
    }

    private void assertSampleFields(List<Path> fixtures) throws IOException {
        for (Path fixture : fixtures) {
            ExtractionPayload payload = objectMapper.readValue(
                    fixture.toFile(), ExtractionPayload.class
            );
            JsonNode bpRows = payload.reportRows().get("blood_pressure");
            if (bpRows != null && bpRows.size() > 0) {
                JsonNode row = bpRows.get(0);
                Integer matches = jdbcTemplate.queryForObject(
                        "SELECT COUNT(*) FROM clinical_indicator "
                                + "WHERE patient_id = ? AND blood_pressure_value = ?",
                        Integer.class,
                        payload.patientId(),
                        row.path("血压值").asText("")
                );
                assertTrue(matches != null && matches > 0, fixture.getFileName() + " BP sample");
            }

            JsonNode diagnosisRows = payload.reportRows().get("diagnosis");
            if (diagnosisRows != null && diagnosisRows.size() > 0) {
                JsonNode row = diagnosisRows.get(0);
                Integer matches = jdbcTemplate.queryForObject(
                        "SELECT COUNT(*) FROM diagnosis_info "
                                + "WHERE patient_id = ? AND disease_name = ?",
                        Integer.class,
                        payload.patientId(),
                        row.path("诊断内容").asText("")
                );
                assertTrue(matches != null && matches > 0, fixture.getFileName() + " diagnosis sample");
            }

            JsonNode labRows = payload.reportRows().get("lab_result");
            if (labRows != null && labRows.size() > 0) {
                JsonNode row = labRows.get(0);
                Integer matches = jdbcTemplate.queryForObject(
                        "SELECT COUNT(*) FROM lab_info "
                                + "WHERE patient_id = ? AND item_name = ? AND value = ?",
                        Integer.class,
                        payload.patientId(),
                        row.path("指标名称").asText(""),
                        row.path("数值").asText("")
                );
                assertTrue(matches != null && matches > 0, fixture.getFileName() + " lab sample");
            }
        }
    }

    private void clearClinicalTables() {
        jdbcTemplate.execute("SET FOREIGN_KEY_CHECKS=0");
        for (String table : List.of(
                "terminology_review", "terminology_learned",
                "diagnosis_code_mapping", "terminology_mapping",
                "diagnosis_info", "clinical_indicator", "lab_info",
                "diagnosis", "blood_pressure", "medical_event",
                "source_document", "medical_record", "visit", "patient_info"
        )) {
            jdbcTemplate.update("DELETE FROM " + table);
        }
        jdbcTemplate.execute("SET FOREIGN_KEY_CHECKS=1");
    }

    private int count(String table) {
        Integer value = jdbcTemplate.queryForObject(
                "SELECT COUNT(*) FROM " + table, Integer.class
        );
        return value == null ? 0 : value;
    }

    private int countByVisit(String table, String visitId) {
        Integer value = jdbcTemplate.queryForObject(
                "SELECT COUNT(*) FROM " + table + " WHERE visit_id = ?",
                Integer.class,
                visitId
        );
        return value == null ? 0 : value;
    }

    private int countByPatient(String table, String patientId) {
        Integer value = jdbcTemplate.queryForObject(
                "SELECT COUNT(*) FROM " + table + " WHERE patient_id = ?",
                Integer.class,
                patientId
        );
        return value == null ? 0 : value;
    }

    private int countPendingReviews(String patientId) {
        Integer value = jdbcTemplate.queryForObject(
                "SELECT COUNT(*) FROM terminology_review r "
                        + "JOIN terminology_mapping m ON m.mapping_id = r.mapping_id "
                        + "WHERE m.patient_id = ? AND r.status = 'pending'",
                Integer.class,
                patientId
        );
        return value == null ? 0 : value;
    }

    private int countPendingReviews() {
        Integer value = jdbcTemplate.queryForObject(
                "SELECT COUNT(*) FROM terminology_review WHERE status = 'pending'",
                Integer.class
        );
        return value == null ? 0 : value;
    }

    private int size(JsonNode parent, String field) {
        if (parent == null) {
            return 0;
        }
        JsonNode value = parent.get(field);
        return value != null && value.isArray() ? value.size() : 0;
    }

    private int uniqueIds(JsonNode parent, String arrayField, String idField) {
        if (parent == null) {
            return 0;
        }
        JsonNode array = parent.get(arrayField);
        if (array == null || !array.isArray()) {
            return 0;
        }
        Set<String> ids = new HashSet<>();
        for (JsonNode item : array) {
            String id = item.path(idField).asText("");
            if (!id.isBlank()) {
                ids.add(id);
            }
        }
        return ids.size();
    }
}
