package com.hospital.medical.admin.clinical;

import java.util.List;
import java.util.Locale;
import java.util.Set;

import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.web.server.ResponseStatusException;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;

/**
 * Serves artifacts from the retained medical_record archive. The archive JSON
 * is the same structure written by extraction/rebuild; no new report logic is
 * duplicated here.
 */
@Service
public class ArtifactService {

    private static final Set<String> ARTIFACTS =
            Set.of("json", "raw", "raw_original", "report_rows");

    private final ArchiveMapper mapper;
    private final ObjectMapper objectMapper;
    private final CsvExporter csvExporter;

    public ArtifactService(
            ArchiveMapper mapper,
            ObjectMapper objectMapper,
            CsvExporter csvExporter
    ) {
        this.mapper = mapper;
        this.objectMapper = objectMapper;
        this.csvExporter = csvExporter;
    }

    public Artifact load(String visitId, String name) {
        String artifact = name == null ? "" : name.trim().toLowerCase(Locale.ROOT);
        if (!ARTIFACTS.contains(artifact)) {
            throw new ResponseStatusException(
                    HttpStatus.NOT_FOUND,
                    "unknown artifact; supported: json, raw, raw_original, report_rows"
            );
        }

        JsonNode structured = loadStructured(visitId);
        JsonNode content = switch (artifact) {
            case "json" -> structured;
            case "raw" -> structured.path("raw");
            case "raw_original" -> structured.path("raw_original");
            case "report_rows" -> structured.path("report_rows");
            default -> throw new ResponseStatusException(
                    HttpStatus.NOT_FOUND, "unknown artifact"
            );
        };
        if (content == null || content.isMissingNode() || content.isNull()) {
            throw new ResponseStatusException(
                    HttpStatus.NOT_FOUND, "artifact " + artifact + " is not present"
            );
        }
        return new Artifact(content, visitId + "-" + artifact + ".json");
    }

    public CsvArtifact loadCsv(String visitId) {
        JsonNode structured = loadStructured(visitId);
        JsonNode reportRows = structured.path("report_rows");
        if (reportRows.isMissingNode() || reportRows.isNull()
                || !reportRows.isObject()) {
            throw new ResponseStatusException(
                    HttpStatus.NOT_FOUND, "archive has no report_rows"
            );
        }
        return new CsvArtifact(
                csvExporter.export(reportRows, visitId),
                visitId + "-csv.zip"
        );
    }

    private JsonNode loadStructured(String visitId) {
        List<String> rows = mapper.selectLatestStructuredJson(visitId);
        if (rows.isEmpty()) {
            throw new ResponseStatusException(
                    HttpStatus.NOT_FOUND, "archive not available for this visit"
            );
        }
        String value = rows.get(0);
        if (value == null || value.isBlank()) {
            throw new ResponseStatusException(
                    HttpStatus.NOT_FOUND, "archive has no structured_json"
            );
        }
        try {
            return objectMapper.readTree(value);
        } catch (Exception exception) {
            throw new ResponseStatusException(
                    HttpStatus.INTERNAL_SERVER_ERROR, "archive structured_json is invalid"
            );
        }
    }

    public record Artifact(JsonNode content, String fileName) {
    }

    public record CsvArtifact(byte[] content, String fileName) {
    }
}
