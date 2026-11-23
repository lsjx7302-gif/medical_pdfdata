package com.hospital.medical.admin.clinical;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.when;

import java.util.Collections;
import java.util.List;

import org.junit.jupiter.api.Test;
import org.springframework.http.HttpStatus;
import org.springframework.web.server.ResponseStatusException;

import com.fasterxml.jackson.databind.ObjectMapper;

class ArtifactServiceTests {

    private final ArchiveMapper mapper = mock(ArchiveMapper.class);
    private final ObjectMapper objectMapper = new ObjectMapper();
    private final ArtifactService service =
            new ArtifactService(mapper, objectMapper, new CsvExporter());

    @Test
    void rejectsUnknownArtifactBeforeQueryingTheArchive() {
        ResponseStatusException exception = assertThrows(
                ResponseStatusException.class,
                () -> service.load("V-1", "csv")
        );

        assertEquals(HttpStatus.NOT_FOUND, exception.getStatusCode());
        verifyNoInteractions(mapper);
    }

    @Test
    void reportsMissingArchive() {
        when(mapper.selectLatestStructuredJson("V-1")).thenReturn(List.of());

        ResponseStatusException exception = assertThrows(
                ResponseStatusException.class,
                () -> service.load("V-1", "json")
        );

        assertEquals(HttpStatus.NOT_FOUND, exception.getStatusCode());
    }

    @Test
    void returnsRawAndReportRowsFromTheArchive() {
        when(mapper.selectLatestStructuredJson("V-1")).thenReturn(List.of(
                "{\"file_name\":\"case.pdf\","
                        + "\"raw\":{\"patient_internal_id\":\"P-1\"},"
                        + "\"report_rows\":{\"diagnosis\":[{\"诊断内容\":\"高血压\"}]}}"
        ));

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
        when(mapper.selectLatestStructuredJson("V-1")).thenReturn(List.of(
                "{\"raw\":{\"patient_internal_id\":\"P-1\"}}"
        ));

        ResponseStatusException exception = assertThrows(
                ResponseStatusException.class,
                () -> service.load("V-1", "report_rows")
        );

        assertEquals(HttpStatus.NOT_FOUND, exception.getStatusCode());
    }

    @Test
    void buildsCsvZipFromArchivedReportRows() {
        when(mapper.selectLatestStructuredJson("V-1")).thenReturn(List.of(
                "{\"report_rows\":{\"summary\":[],\"blood_pressure\":[],"
                        + "\"diagnosis\":[],\"lab_result\":[]}}"
        ));

        ArtifactService.CsvArtifact csv = service.loadCsv("V-1");

        assertEquals("V-1-csv.zip", csv.fileName());
        assertTrue(csv.content().length > 0);
    }

    @Test
    void rejectsCsvWithoutReportRows() {
        when(mapper.selectLatestStructuredJson("V-1")).thenReturn(List.of(
                "{\"raw\":{\"patient_internal_id\":\"P-1\"}}"
        ));

        ResponseStatusException exception = assertThrows(
                ResponseStatusException.class,
                () -> service.loadCsv("V-1")
        );

        assertEquals(HttpStatus.NOT_FOUND, exception.getStatusCode());
    }

    @Test
    void reportsBlankStructuredJson() {
        when(mapper.selectLatestStructuredJson("V-1")).thenReturn(
                Collections.singletonList(" ")
        );

        ResponseStatusException exception = assertThrows(
                ResponseStatusException.class,
                () -> service.load("V-1", "json")
        );

        assertEquals(HttpStatus.NOT_FOUND, exception.getStatusCode());
    }
}
