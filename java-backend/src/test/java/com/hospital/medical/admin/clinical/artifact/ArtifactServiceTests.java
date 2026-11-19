package com.hospital.medical.admin.clinical.artifact;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.contains;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.when;

import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

import org.junit.jupiter.api.Test;
import org.springframework.http.HttpStatus;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.web.server.ResponseStatusException;

import com.fasterxml.jackson.databind.ObjectMapper;

class ArtifactServiceTests {

    private final JdbcTemplate jdbcTemplate = mock(JdbcTemplate.class);
    private final ObjectMapper objectMapper = new ObjectMapper();
    private final ArtifactService service =
            new ArtifactService(jdbcTemplate, objectMapper);

    @Test
    void rejectsUnknownArtifactBeforeQueryingTheArchive() {
        ResponseStatusException exception = assertThrows(
                ResponseStatusException.class,
                () -> service.load("V-1", "csv")
        );

        assertEquals(HttpStatus.NOT_FOUND, exception.getStatusCode());
        verifyNoInteractions(jdbcTemplate);
    }

    @Test
    void reportsMissingArchive() {
        when(jdbcTemplate.queryForList(
                contains("FROM medical_record"), any(Object[].class)
        )).thenReturn(List.of());

        ResponseStatusException exception = assertThrows(
                ResponseStatusException.class,
                () -> service.load("V-1", "json")
        );

        assertEquals(HttpStatus.NOT_FOUND, exception.getStatusCode());
    }

    @Test
    void returnsRawAndReportRowsFromTheArchive() {
        Map<String, Object> row = new LinkedHashMap<>();
        row.put(
                "structured_json",
                "{\"file_name\":\"case.pdf\","
                        + "\"raw\":{\"patient_internal_id\":\"P-1\"},"
                        + "\"report_rows\":{\"diagnosis\":[{\"诊断内容\":\"高血压\"}]}}"
        );
        when(jdbcTemplate.queryForList(
                contains("FROM medical_record"), any(Object[].class)
        )).thenReturn(List.of(row));

        ArtifactService.Artifact raw = service.load("V-1", "raw");
        ArtifactService.Artifact rows = service.load("V-1", "report_rows");

        assertEquals("P-1", raw.content().path("patient_internal_id").asText());
        assertEquals(
                "高血压",
                rows.content().path("diagnosis").get(0).path("诊断内容").asText()
        );
        assertEquals("V-1-raw.json", raw.fileName());
    }

    @Test
    void reportsMissingArtifactInsideTheArchive() {
        Map<String, Object> row = new LinkedHashMap<>();
        row.put("structured_json", "{\"raw\":{\"patient_internal_id\":\"P-1\"}}");
        when(jdbcTemplate.queryForList(
                contains("FROM medical_record"), any(Object[].class)
        )).thenReturn(List.of(row));

        ResponseStatusException exception = assertThrows(
                ResponseStatusException.class,
                () -> service.load("V-1", "report_rows")
        );

        assertEquals(HttpStatus.NOT_FOUND, exception.getStatusCode());
    }
}
