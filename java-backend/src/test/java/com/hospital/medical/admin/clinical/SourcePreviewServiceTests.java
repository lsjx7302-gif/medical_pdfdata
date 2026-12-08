package com.hospital.medical.admin.clinical;

import static org.junit.jupiter.api.Assertions.assertArrayEquals;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;

import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.sql.Timestamp;
import java.util.List;
import java.util.Map;
import java.util.UUID;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import org.springframework.http.HttpStatus;
import org.springframework.web.server.ResponseStatusException;

class SourcePreviewServiceTests {

    @TempDir
    Path tempDir;

    private final ClinicalQueryMapper queryMapper =
            mock(ClinicalQueryMapper.class);
    private final ArchiveMapper archiveMapper =
            mock(ArchiveMapper.class);

    @Test
    void returnsRetainedSourceText() {
        when(archiveMapper.selectLatestArchive("V-1")).thenReturn(List.of(
                Map.of(
                        "raw_text", "患者原文",
                        "created_at", Timestamp.valueOf("2026-12-01 10:00:00")
                )
        ));

        Map<String, Object> result = service().sourceText("V-1");

        assertEquals(true, result.get("available"));
        assertEquals("患者原文", result.get("raw_text"));
        assertEquals(7, result.get("retention_days"));
    }

    @Test
    void reportsUnavailableWhenArchiveIsEmpty() {
        when(archiveMapper.selectLatestArchive("V-1")).thenReturn(List.of());

        Map<String, Object> result = service().sourceText("V-1");

        assertEquals(false, result.get("available"));
        assertEquals("", result.get("raw_text"));
    }

    @Test
    void servesSourcePdfWithinTheConfiguredRoot() throws Exception {
        Path pdf = tempDir.resolve("data/raw/pdf/case.pdf");
        Files.createDirectories(pdf.getParent());
        Files.write(pdf, "%PDF-1.4".getBytes(StandardCharsets.UTF_8));
        when(queryMapper.selectSourceDocuments("V-1")).thenReturn(List.of(
                Map.of(
                        "file_name", "case.pdf",
                        "pdf_path", "data\\raw\\pdf\\case.pdf"
                )
        ));

        SourcePreviewService.SourcePdf result = service().sourcePdf("V-1");

        assertEquals("case.pdf", result.fileName());
        assertArrayEquals(
                "%PDF-1.4".getBytes(StandardCharsets.UTF_8),
                result.content()
        );
    }

    @Test
    void rejectsPdfPathsOutsideTheConfiguredRoot() throws Exception {
        Path outside = tempDir.getParent().resolve(
                "outside-" + UUID.randomUUID() + ".pdf"
        );
        Files.write(outside, "%PDF".getBytes(StandardCharsets.UTF_8));
        try {
            when(queryMapper.selectSourceDocuments("V-1")).thenReturn(List.of(
                    Map.of(
                            "file_name", outside.getFileName().toString(),
                            "pdf_path", "../" + outside.getFileName()
                    )
            ));

            ResponseStatusException exception = assertThrows(
                    ResponseStatusException.class,
                    () -> service().sourcePdf("V-1")
            );

            assertEquals(HttpStatus.NOT_FOUND, exception.getStatusCode());
        } finally {
            Files.deleteIfExists(outside);
        }
    }

    @Test
    void reportsMissingSourcePdf() {
        when(queryMapper.selectSourceDocuments("V-1")).thenReturn(List.of(
                Map.of("file_name", "case.pdf", "pdf_path", "")
        ));

        ResponseStatusException exception = assertThrows(
                ResponseStatusException.class,
                () -> service().sourcePdf("V-1")
        );

        assertEquals(HttpStatus.NOT_FOUND, exception.getStatusCode());
        assertTrue(exception.getReason().contains("upstream"));
        assertFalse(exception.getReason().isBlank());
    }

    private SourcePreviewService service() {
        return new SourcePreviewService(
                queryMapper, archiveMapper, 7, tempDir.toString()
        );
    }
}
