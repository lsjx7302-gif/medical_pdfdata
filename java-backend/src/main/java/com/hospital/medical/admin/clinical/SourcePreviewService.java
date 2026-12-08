package com.hospital.medical.admin.clinical;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.InvalidPathException;
import java.nio.file.Path;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.web.server.ResponseStatusException;

/**
 * Source-text and source-PDF views for the clinical comparison page.
 * The archive is retained for a limited window; original PDFs are upstream
 * input and are only served when they still exist under the configured root.
 */
@Service
public class SourcePreviewService {

    private final ClinicalQueryMapper queryMapper;
    private final ArchiveMapper archiveMapper;
    private final int retentionDays;
    private final Path pdfRoot;

    public SourcePreviewService(
            ClinicalQueryMapper queryMapper,
            ArchiveMapper archiveMapper,
            @Value("${medical.admin.archive-retention-days:7}")
            int retentionDays,
            @Value("${medical.source.pdf-root:../python-service}")
            String pdfRoot
    ) {
        this.queryMapper = queryMapper;
        this.archiveMapper = archiveMapper;
        this.retentionDays = retentionDays;
        this.pdfRoot = Path.of(pdfRoot).toAbsolutePath().normalize();
    }

    public Map<String, Object> sourceText(String visitId) {
        List<Map<String, Object>> rows =
                archiveMapper.selectLatestArchive(visitId);
        Map<String, Object> result = new LinkedHashMap<>();
        result.put("visit_id", visitId);
        result.put("retention_days", retentionDays);
        if (rows.isEmpty()) {
            result.put("available", false);
            result.put("created_at", null);
            result.put("raw_text", "");
            return result;
        }
        Map<String, Object> row = rows.get(0);
        String rawText = text(row.get("raw_text"));
        result.put("available", !rawText.isBlank());
        result.put("created_at", row.get("created_at"));
        result.put("raw_text", rawText);
        return result;
    }

    public SourcePdf sourcePdf(String visitId) {
        List<Map<String, Object>> documents =
                queryMapper.selectSourceDocuments(visitId);
        for (Map<String, Object> document : documents) {
            String pdfPath = text(document.get("pdf_path"));
            if (pdfPath.isBlank()) {
                continue;
            }
            Path candidate;
            try {
                candidate = pdfRoot
                        .resolve(pdfPath.replace('\\', '/'))
                        .normalize();
            } catch (InvalidPathException ignored) {
                continue;
            }
            if (!candidate.startsWith(pdfRoot)
                    || !Files.isRegularFile(candidate)) {
                continue;
            }
            try {
                String fileName = text(document.get("file_name"));
                if (fileName.isBlank()) {
                    fileName = candidate.getFileName().toString();
                }
                return new SourcePdf(
                        fileName, Files.readAllBytes(candidate)
                );
            } catch (IOException exception) {
                throw new ResponseStatusException(
                        HttpStatus.INTERNAL_SERVER_ERROR,
                        "cannot read source PDF",
                        exception
                );
            }
        }
        throw new ResponseStatusException(
                HttpStatus.NOT_FOUND,
                "source PDF is not available; original PDF is upstream input"
        );
    }

    private String text(Object value) {
        return value == null ? "" : String.valueOf(value).trim();
    }

    public record SourcePdf(String fileName, byte[] content) {
    }
}
