package com.hospital.medical.admin.audit;

import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;

import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.databind.ObjectMapper;

/**
 * Writes the shared audit trail. Callers pass only masked/structured values;
 * full text never belongs in this table.
 */
@Service
public class AuditService {

    private final JdbcTemplate jdbcTemplate;
    private final ObjectMapper objectMapper;

    public AuditService(JdbcTemplate jdbcTemplate, ObjectMapper objectMapper) {
        this.jdbcTemplate = jdbcTemplate;
        this.objectMapper = objectMapper;
    }

    public void record(
            Long actorId,
            String actorName,
            String action,
            String entityType,
            String entityKey,
            String patientId,
            String visitId,
            Object before,
            Object after
    ) {
        jdbcTemplate.update(
                "INSERT INTO audit_log "
                        + "(actor_id, actor_name, action, entity_type, entity_key, "
                        + "patient_id, visit_id, before_json, after_json) "
                        + "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                actorId,
                actorName,
                action,
                entityType,
                entityKey,
                patientId,
                visitId,
                toJson(before),
                toJson(after)
        );
    }

    private String toJson(Object value) {
        if (value == null) {
            return null;
        }
        try {
            return objectMapper.writeValueAsString(value);
        } catch (JsonProcessingException exception) {
            return "{}";
        }
    }
}
