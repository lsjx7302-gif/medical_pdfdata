package com.hospital.medical.admin.audit;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.hospital.medical.admin.common.PageResponse;

/** Read-only audit trail query. */
@Service
public class AuditQueryService {

    private final JdbcTemplate jdbcTemplate;
    private final ObjectMapper objectMapper;

    public AuditQueryService(JdbcTemplate jdbcTemplate, ObjectMapper objectMapper) {
        this.jdbcTemplate = jdbcTemplate;
        this.objectMapper = objectMapper;
    }

    public PageResponse<Map<String, Object>> list(
            Long actorId,
            String action,
            String entityType,
            String entityKey,
            String patientId,
            String visitId,
            int limit,
            int offset
    ) {
        List<Object> args = new ArrayList<>();
        StringBuilder where = new StringBuilder("WHERE 1=1");
        append(where, args, "actor_id", actorId);
        append(where, args, "action", action);
        append(where, args, "entity_type", entityType);
        append(where, args, "entity_key", entityKey);
        append(where, args, "patient_id", patientId);
        append(where, args, "visit_id", visitId);

        Long total = jdbcTemplate.queryForObject(
                "SELECT COUNT(*) FROM audit_log " + where,
                Long.class,
                args.toArray()
        );
        args.add(limit);
        args.add(offset);
        List<Map<String, Object>> rows = jdbcTemplate.queryForList(
                "SELECT * FROM audit_log " + where
                        + " ORDER BY created_at DESC, id DESC LIMIT ? OFFSET ?",
                args.toArray()
        );
        return new PageResponse<>(
                total == null ? 0 : total,
                limit,
                offset,
                rows.stream().map(this::view).toList()
        );
    }

    private void append(
            StringBuilder where, List<Object> args, String column, Object value
    ) {
        if (value == null) {
            return;
        }
        if (value instanceof String text && text.isBlank()) {
            return;
        }
        where.append(" AND ").append(column).append(" = ?");
        args.add(value);
    }

    private Map<String, Object> view(Map<String, Object> row) {
        Map<String, Object> view = new LinkedHashMap<>(row);
        Object before = view.remove("before_json");
        Object after = view.remove("after_json");
        view.put("before", parseJson(before));
        view.put("after", parseJson(after));
        return view;
    }

    private JsonNode parseJson(Object value) {
        if (value == null) {
            return null;
        }
        try {
            if (value instanceof byte[] bytes) {
                return objectMapper.readTree(bytes);
            }
            return objectMapper.readTree(String.valueOf(value));
        } catch (Exception exception) {
            return objectMapper.getNodeFactory().textNode(String.valueOf(value));
        }
    }
}
