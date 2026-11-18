package com.hospital.medical.admin.review;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

import org.springframework.http.HttpStatus;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.server.ResponseStatusException;

import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.hospital.medical.admin.common.PageResponse;

/**
 * Review-task queries and human actions. Resolution writes review_action and
 * audit_log; data corrections are layered on top in the next step.
 */
@Service
public class ReviewTaskService {

    private final JdbcTemplate jdbcTemplate;
    private final ObjectMapper objectMapper;

    public ReviewTaskService(JdbcTemplate jdbcTemplate, ObjectMapper objectMapper) {
        this.jdbcTemplate = jdbcTemplate;
        this.objectMapper = objectMapper;
    }

    public PageResponse<Map<String, Object>> list(
            String status, String taskType, String patientId, String visitId,
            int limit, int offset
    ) {
        List<Object> args = new ArrayList<>();
        String where = buildWhere(status, taskType, patientId, visitId, args);
        Long total = jdbcTemplate.queryForObject(
                "SELECT COUNT(*) FROM review_task " + where, Long.class, args.toArray()
        );
        args.add(limit);
        args.add(offset);
        List<Map<String, Object>> items = jdbcTemplate.queryForList(
                "SELECT * FROM review_task " + where
                        + " ORDER BY priority ASC, created_at ASC LIMIT ? OFFSET ?",
                args.toArray()
        );
        return new PageResponse<>(total == null ? 0 : total, limit, offset, items);
    }

    public Map<String, Object> get(long id) {
        Map<String, Object> task = findTask(id);
        if (task == null) {
            throw new ResponseStatusException(HttpStatus.NOT_FOUND, "review task not found");
        }
        return task;
    }

    public Map<String, Object> stats() {
        Map<String, Object> response = new LinkedHashMap<>();
        response.put("total", count("SELECT COUNT(*) FROM review_task"));
        response.put("by_status", grouped("SELECT status, COUNT(*) FROM review_task GROUP BY status"));
        response.put("by_type", grouped(
                "SELECT task_type, COUNT(*) FROM review_task GROUP BY task_type"
        ));
        response.put("by_severity", grouped(
                "SELECT severity, COUNT(*) FROM review_task GROUP BY severity"
        ));
        return response;
    }

    @Transactional
    public Map<String, Object> claim(long id, long actorId, String actorName) {
        Map<String, Object> task = requireTask(id);
        int updated = jdbcTemplate.update(
                "UPDATE review_task SET status = 'CLAIMED', assigned_to = ?, "
                        + "updated_at = NOW() WHERE id = ? AND status IN ('OPEN','CLAIMED')",
                actorId,
                id
        );
        if (updated == 0) {
            throw new ResponseStatusException(HttpStatus.CONFLICT, "task is already resolved");
        }
        writeAction(id, "CLAIM", actorId, "", Map.of("assigned_to", actorId));
        writeAudit(actorId, actorName, "REVIEW_CLAIM", task, Map.of("status", "CLAIMED"));
        return get(id);
    }

    @Transactional
    public Map<String, Object> resolve(
            long id, long actorId, String actorName, String resolution, String comment
    ) {
        Map<String, Object> task = requireTask(id);
        jdbcTemplate.update(
                "UPDATE review_task SET status = 'RESOLVED', resolution = ?, "
                        + "comment_text = ?, resolved_at = NOW(), updated_at = NOW() "
                        + "WHERE id = ?",
                resolution,
                comment,
                id
        );
        writeAction(id, "RESOLVE", actorId, comment,
                Map.of("resolution", resolution));
        writeAudit(actorId, actorName, "REVIEW_RESOLVE", task,
                Map.of("status", "RESOLVED", "resolution", resolution));
        return get(id);
    }

    @Transactional
    public Map<String, Object> dismiss(long id, long actorId, String actorName, String comment) {
        Map<String, Object> task = requireTask(id);
        jdbcTemplate.update(
                "UPDATE review_task SET status = 'DISMISSED', resolution = 'SKIPPED', "
                        + "comment_text = ?, resolved_at = NOW(), updated_at = NOW() "
                        + "WHERE id = ?",
                comment,
                id
        );
        writeAction(id, "DISMISS", actorId, comment, Map.of("resolution", "SKIPPED"));
        writeAudit(actorId, actorName, "REVIEW_DISMISS", task,
                Map.of("status", "DISMISSED"));
        return get(id);
    }

    @Transactional
    public Map<String, Object> reopen(long id, long actorId, String actorName, String comment) {
        Map<String, Object> task = requireTask(id);
        jdbcTemplate.update(
                "UPDATE review_task SET status = 'OPEN', resolution = NULL, "
                        + "resolved_at = NULL, assigned_to = NULL, comment_text = ?, "
                        + "updated_at = NOW() WHERE id = ?",
                comment,
                id
        );
        writeAction(id, "REOPEN", actorId, comment, Map.of());
        writeAudit(actorId, actorName, "REVIEW_REOPEN", task, Map.of("status", "OPEN"));
        return get(id);
    }

    @Transactional
    public Map<String, Object> comment(long id, long actorId, String comment) {
        requireTask(id);
        writeAction(id, "COMMENT", actorId, comment, Map.of());
        return get(id);
    }

    private String buildWhere(
            String status, String taskType, String patientId, String visitId,
            List<Object> args
    ) {
        StringBuilder where = new StringBuilder("WHERE 1=1");
        appendFilter(where, args, "status", status);
        appendFilter(where, args, "task_type", taskType);
        appendFilter(where, args, "patient_id", patientId);
        appendFilter(where, args, "visit_id", visitId);
        return where.toString();
    }

    private void appendFilter(
            StringBuilder where, List<Object> args, String column, String value
    ) {
        if (value == null || value.isBlank()) {
            return;
        }
        where.append(" AND ").append(column).append(" = ?");
        args.add(value);
    }

    private Map<String, Object> requireTask(long id) {
        Map<String, Object> task = findTask(id);
        if (task == null) {
            throw new ResponseStatusException(HttpStatus.NOT_FOUND, "review task not found");
        }
        return task;
    }

    private Map<String, Object> findTask(long id) {
        List<Map<String, Object>> rows = jdbcTemplate.queryForList(
                "SELECT * FROM review_task WHERE id = ?", id
        );
        return rows.isEmpty() ? null : rows.get(0);
    }

    private void writeAction(
            long taskId, String action, long actorId, String comment, Map<String, Object> payload
    ) {
        jdbcTemplate.update(
                "INSERT INTO review_action "
                        + "(task_id, action, actor_id, comment_text, payload_json) "
                        + "VALUES (?, ?, ?, ?, ?)",
                taskId,
                action,
                actorId,
                comment,
                toJson(payload)
        );
    }

    private void writeAudit(
            long actorId, String actorName, String action,
            Map<String, Object> before, Map<String, Object> after
    ) {
        jdbcTemplate.update(
                "INSERT INTO audit_log "
                        + "(actor_id, actor_name, action, entity_type, entity_key, "
                        + "patient_id, visit_id, before_json, after_json) "
                        + "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                actorId,
                actorName,
                action,
                text(before, "entity_type"),
                text(before, "entity_key"),
                text(before, "patient_id"),
                text(before, "visit_id"),
                toJson(before),
                toJson(after)
        );
    }

    private long count(String sql) {
        Long value = jdbcTemplate.queryForObject(sql, Long.class);
        return value == null ? 0 : value;
    }

    private Map<String, Long> grouped(String sql) {
        Map<String, Long> result = new LinkedHashMap<>();
        jdbcTemplate.query(sql, resultSet -> {
            result.put(resultSet.getString(1), resultSet.getLong(2));
        });
        return result;
    }

    private String text(Map<String, Object> row, String key) {
        Object value = row.get(key);
        return value == null ? "" : String.valueOf(value);
    }

    private String toJson(Object value) {
        try {
            return objectMapper.writeValueAsString(value);
        } catch (JsonProcessingException exception) {
            return "{}";
        }
    }
}
