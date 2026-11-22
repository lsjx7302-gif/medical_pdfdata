package com.hospital.medical.admin.audit;

import org.springframework.stereotype.Service;

import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.databind.ObjectMapper;

/**
 * Writes the shared audit trail. Callers pass only masked/structured values;
 * full text never belongs in this table.
 */
@Service
public class AuditService {

    private final AuditLogMapper mapper;
    private final ObjectMapper objectMapper;

    public AuditService(AuditLogMapper mapper, ObjectMapper objectMapper) {
        this.mapper = mapper;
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
        mapper.insert(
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
