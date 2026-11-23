package com.hospital.medical.admin.terminology;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.util.Map;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.condition.EnabledIfEnvironmentVariable;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.jdbc.core.JdbcTemplate;

/**
 * Imports the real Python catalog into a populated MySQL database.
 *
 * Run with:
 *   MEDICAL_CATALOG_TEST=true
 *   SPRING_DATASOURCE_URL=jdbc:mysql://127.0.0.1:3306/medical_parity_test...
 *   MEDICAL_PYTHON_SERVICE_TOKEN=<same as MEDICAL_INTERNAL_SERVICE_TOKEN>
 *   mvn test -Dtest=TerminologyCatalogIntegrationTests
 */
@SpringBootTest
@EnabledIfEnvironmentVariable(named = "MEDICAL_CATALOG_TEST", matches = "true")
class TerminologyCatalogIntegrationTests {

    @Autowired
    private TerminologyCatalogService service;

    @Autowired
    private JdbcTemplate jdbcTemplate;

    @Test
    void importsPythonCatalogIntoTheJavaTables() {
        Map<String, Object> summary = service.importCatalog(1L, "tester");

        String version = String.valueOf(summary.get("version"));
        assertNotNull(version);
        assertTrue(((Number) summary.get("concepts")).intValue() > 100);
        assertTrue(((Number) summary.get("concept_codes")).intValue() > 0);
        assertTrue(((Number) summary.get("descriptions")).intValue() > 100);
        assertTrue(((Number) summary.get("rules")).intValue() > 0);

        assertEquals(
                1,
                jdbcTemplate.queryForObject(
                        "SELECT COUNT(*) FROM terminology_version "
                                + "WHERE version_id = ? AND status = 'active'",
                        Integer.class,
                        version
                )
        );
        assertEquals(
                ((Number) summary.get("concepts")).intValue(),
                jdbcTemplate.queryForObject(
                        "SELECT COUNT(*) FROM terminology_concept "
                                + "WHERE terminology_version = ? AND active = 1",
                        Integer.class,
                        version
                )
        );
        assertEquals(
                ((Number) summary.get("descriptions")).intValue(),
                jdbcTemplate.queryForObject(
                        "SELECT COUNT(*) FROM terminology_description "
                                + "WHERE terminology_version = ?",
                        Integer.class,
                        version
                )
        );
        assertEquals(
                ((Number) summary.get("rules")).intValue(),
                jdbcTemplate.queryForObject(
                        "SELECT COUNT(*) FROM terminology_rule "
                                + "WHERE terminology_version = ?",
                        Integer.class,
                        version
                )
        );
        assertEquals(
                "原发性高血压",
                jdbcTemplate.queryForObject(
                        "SELECT preferred_name FROM terminology_concept "
                                + "WHERE concept_id = 'LC-DIS-000001' "
                                + "AND terminology_version = ?",
                        String.class,
                        version
                )
        );
    }
}
