package com.hospital.medical.admin.migration;

import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.junit.jupiter.api.Assertions.fail;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.List;
import java.util.Set;
import java.util.regex.Pattern;
import java.util.stream.Stream;

import org.junit.jupiter.api.Test;

/**
 * Flyway owns only the management tables. The 24 clinical tables are owned by
 * Python/Alembic; a Java migration must never create, alter or drop them.
 */
class SchemaGuardTests {

    private static final Set<String> CLINICAL_TABLES = Set.of(
            "visit", "medical_record", "patient_info", "diagnosis_info", "lab_info",
            "loinc_concept", "loinc_map_to", "loinc_zh_cn",
            "loinc_universal_lab_orders", "loinc_release",
            "clinical_indicator", "source_document", "medical_event",
            "blood_pressure", "diagnosis",
            "terminology_version", "terminology_concept",
            "terminology_concept_code", "terminology_description",
            "terminology_rule", "terminology_mapping",
            "diagnosis_code_mapping", "terminology_review", "terminology_learned"
    );

    @Test
    void flywayMigrationsDoNotTouchClinicalTables() throws IOException {
        Path migrationDir = Path.of("src/main/resources/db/migration");
        assertTrue(Files.isDirectory(migrationDir), "missing Flyway migration directory");

        try (Stream<Path> files = Files.list(migrationDir)) {
            List<Path> sqlFiles = files.filter(path -> path.toString().endsWith(".sql")).toList();
            assertTrue(!sqlFiles.isEmpty(), "no Flyway SQL migrations found");
            for (Path file : sqlFiles) {
                String sql = Files.readString(file);
                for (String table : CLINICAL_TABLES) {
                    Pattern pattern = Pattern.compile(
                            "(?i)\\b(CREATE|ALTER|DROP)\\s+TABLE\\s+"
                                    + "(IF\\s+(NOT\\s+)?EXISTS\\s+)?`?"
                                    + Pattern.quote(table) + "`?\\b"
                    );
                    if (pattern.matcher(sql).find()) {
                        fail("Flyway migration " + file.getFileName()
                                + " contains DDL for clinical table " + table);
                    }
                }
            }
        }
    }
}
