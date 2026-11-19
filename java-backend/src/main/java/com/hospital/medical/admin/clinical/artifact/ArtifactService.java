package com.hospital.medical.admin.clinical.artifact;

import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;

import org.springframework.http.HttpStatus;
import org.springframework.jdbc.core.JdbcTemplate;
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

    private final JdbcTemplate jdbcTemplate;
    private final ObjectMapper objectMapper;

    public ArtifactService(JdbcTemplate jdbcTemplate, ObjectMapper objectMapper) {
        this.jdbcTemplate = jdbcTemplate;
        this.objectMapper = objectMapper;
    }

    public Artifact load(String visitId, String name) {
        String artifact = name == null ? "" : name.trim().toLowerCase(Locale.ROOT);
        if (!ARTIFACTS.contains(artifact)) {
            throw new ResponseStatusException(
                    HttpStatus.NOT_FOUND,
                    "unknown artifact; supported: json, raw, raw_original, report_rows"
            );
        }

        List<Map<String, Object>> rows = jdbcTemplate.queryForList(
                "SELECT structured_json FROM medical_record "
                        + "WHERE visit_id = ? ORDER BY id DESC LIMIT 1",
                visitId
        );
        if (rows.isEmpty()) {
            throw new ResponseStatusException(
                    HttpStatus.NOT_FOUND, "archive not available for this visit"
            );
        }
        Object value = rows.get(0).get("structured_json");
        if (value == null || String.valueOf(value).isBlank()) {
            throw new ResponseStatusException(
                    HttpStatus.NOT_FOUND, "archive has no structured_json"
            );
        }

        JsonNode structured;
        try {
            structured = objectMapper.readTree(String.valueOf(value));
        } catch (Exception exception) {
            throw new ResponseStatusException(
                    HttpStatus.INTERNAL_SERVER_ERROR, "archive structured_json is invalid"
            );
        }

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

    public record Artifact(JsonNode content, String fileName) {
    }
}
