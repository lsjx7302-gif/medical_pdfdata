package com.hospital.medical.admin.clinical;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.io.ByteArrayInputStream;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.zip.ZipEntry;
import java.util.zip.ZipInputStream;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.condition.EnabledIfEnvironmentVariable;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.jdbc.core.JdbcTemplate;

/**
 * Exports CSV from a real medical_record archive.
 *
 * Run with:
 *   MEDICAL_CSV_TEST=true
 *   SPRING_DATASOURCE_URL=jdbc:mysql://127.0.0.1:3306/medical_parity_test...
 *   mvn test -Dtest=CsvArtifactIntegrationTests
 */
@SpringBootTest
@EnabledIfEnvironmentVariable(named = "MEDICAL_CSV_TEST", matches = "true")
class CsvArtifactIntegrationTests {

    @Autowired
    private ArtifactService artifactService;

    @Autowired
    private JdbcTemplate jdbcTemplate;

    @Test
    void exportsFourCsvFilesFromRealArchive() throws IOException {
        String visitId = jdbcTemplate.queryForObject(
                "SELECT visit_id FROM medical_record ORDER BY id LIMIT 1",
                String.class
        );
        assertNotNull(visitId);

        ArtifactService.CsvArtifact csv = artifactService.loadCsv(visitId);

        assertEquals(visitId + "-csv.zip", csv.fileName());
        Map<String, String> files = unzip(csv.content());
        assertEquals(4, files.size());
        assertTrue(files.keySet().containsAll(List.of(
                visitId + "_总览表.csv",
                visitId + "_血压记录表.csv",
                visitId + "_诊断表.csv",
                visitId + "_检验记录表.csv"
        )));
        files.values().forEach(content -> assertTrue(content.startsWith("﻿")));
        assertTrue(files.get(visitId + "_诊断表.csv").contains("诊断内容"));
    }

    private Map<String, String> unzip(byte[] content) throws IOException {
        Map<String, String> files = new LinkedHashMap<>();
        try (ZipInputStream zip = new ZipInputStream(
                new ByteArrayInputStream(content), StandardCharsets.UTF_8)) {
            ZipEntry entry;
            while ((entry = zip.getNextEntry()) != null) {
                files.put(
                        entry.getName(),
                        new String(zip.readAllBytes(), StandardCharsets.UTF_8)
                );
            }
        }
        return files;
    }
}
