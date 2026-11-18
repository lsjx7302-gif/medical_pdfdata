package com.hospital.medical.admin.clinical.persistence;

import java.util.LinkedHashMap;
import java.util.Map;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;

import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.hospital.medical.admin.integration.python.dto.ExtractionPayload;

/**
 * Stores one full-text/JSON snapshot per visit. Mirrors the Python
 * medical_record retention semantics:
 * positive = keep one snapshot and purge older rows, 0 = do not archive,
 * negative = keep forever.
 */
@Service
public class ArchivePersistenceService {

    private final JdbcTemplate jdbcTemplate;
    private final ObjectMapper objectMapper;
    private final int retentionDays;

    public ArchivePersistenceService(
            JdbcTemplate jdbcTemplate,
            ObjectMapper objectMapper,
            @Value("${medical.admin.archive-retention-days:7}") int retentionDays
    ) {
        this.jdbcTemplate = jdbcTemplate;
        this.objectMapper = objectMapper;
        this.retentionDays = retentionDays;
    }

    public void save(String visitId, ExtractionPayload payload) {
        if (retentionDays == 0) {
            return;
        }

        jdbcTemplate.update("DELETE FROM medical_record WHERE visit_id = ?", visitId);
        if (retentionDays > 0) {
            jdbcTemplate.update(
                    "DELETE FROM medical_record "
                            + "WHERE created_at < NOW() - INTERVAL ? DAY",
                    retentionDays
            );
        }

        Map<String, Object> structured = new LinkedHashMap<>();
        structured.put("file_name", payload.fileName());
        structured.put("pdf_path", payload.pdfPath());
        structured.put("chunks", payload.chunks());
        structured.put("raw", payload.raw());
        structured.put("raw_original", payload.rawOriginal());
        structured.put("report_rows", payload.reportRows());
        structured.put("manual_overlay", payload.overlay());

        String json;
        try {
            json = objectMapper.writeValueAsString(structured);
        } catch (JsonProcessingException exception) {
            json = "{}";
        }

        jdbcTemplate.update(
                "INSERT INTO medical_record "
                        + "(visit_id, raw_text, structured_json, structured_json_version) "
                        + "VALUES (?, ?, ?, ?)",
                visitId,
                payload.rawText() == null ? "" : payload.rawText(),
                json,
                1
        );
    }
}
