package com.hospital.medical.admin.manualchange;

import java.nio.charset.StandardCharsets;
import java.sql.PreparedStatement;
import java.sql.Statement;
import java.sql.Types;
import java.util.ArrayList;
import java.util.Collection;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;

import org.springframework.dao.DuplicateKeyException;
import org.springframework.http.HttpStatus;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.support.GeneratedKeyHolder;
import org.springframework.jdbc.support.KeyHolder;
import org.springframework.stereotype.Service;
import org.springframework.web.server.ResponseStatusException;

import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.hospital.medical.admin.audit.AuditService;
import com.hospital.medical.admin.common.PageResponse;
import com.hospital.medical.admin.manualchange.dto.ManualChangePatchRequest;
import com.hospital.medical.admin.manualchange.dto.ManualChangeRequest;

/**
 * Owns the manual-change correction layer. Rows stay here until the Python
 * rebuild applies them; original extraction data is never overwritten in place.
 */
@Service
public class ManualChangeService {

    private static final Set<String> ENTITY_TYPES =
            Set.of("BP", "DIAGNOSIS", "LAB", "EVENT", "PATIENT");
    private static final Set<String> OPERATIONS =
            Set.of("UPSERT", "DELETE", "APPEND");
    private static final Set<String> TARGET_LAYERS =
            Set.of("BOTH");

    private static final String INSERT_SQL =
            "INSERT INTO manual_change "
                    + "(contract_version, entity_type, entity_key, fallback_key, "
                    + "patient_id, visit_id, file_name, operation, target_layer, "
                    + "payload_json, identity_json, status, revision, "
                    + "source_review_task_id, created_by, updated_by, comment_text) "
                    + "VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'ACTIVE', 1, ?, ?, ?, ?)";

    private static final String SELECT_COLUMNS =
            "id, contract_version, entity_type, entity_key, fallback_key, "
                    + "patient_id, visit_id, file_name, operation, target_layer, "
                    + "payload_json, identity_json, status, revision, "
                    + "source_review_task_id, created_by, updated_by, comment_text, "
                    + "orphan_since, last_applied_at, created_at, updated_at";

    private static final String ACTIVE_CHANGE_COLUMNS =
            "id, contract_version, entity_type, entity_key, fallback_key, "
                    + "patient_id, visit_id, file_name, operation, target_layer, "
                    + "payload_json, identity_json, revision, comment_text";

    private final JdbcTemplate jdbcTemplate;
    private final ObjectMapper objectMapper;
    private final AuditService auditService;

    public ManualChangeService(
            JdbcTemplate jdbcTemplate,
            ObjectMapper objectMapper,
            AuditService auditService
    ) {
        this.jdbcTemplate = jdbcTemplate;
        this.objectMapper = objectMapper;
        this.auditService = auditService;
    }

    public PageResponse<Map<String, Object>> list(
            String status, String entityType, String patientId, String visitId,
            int limit, int offset
    ) {
        List<Object> args = new ArrayList<>();
        String where = buildWhere(status, entityType, patientId, visitId, args);
        Long total = jdbcTemplate.queryForObject(
                "SELECT COUNT(*) FROM manual_change " + where,
                Long.class,
                args.toArray()
        );
        args.add(limit);
        args.add(offset);
        List<Map<String, Object>> rows = jdbcTemplate.queryForList(
                "SELECT " + SELECT_COLUMNS + " FROM manual_change " + where
                        + " ORDER BY updated_at DESC, id DESC LIMIT ? OFFSET ?",
                args.toArray()
        );
        return new PageResponse<>(
                total == null ? 0 : total, limit, offset, rows.stream().map(this::view).toList()
        );
    }

    public Map<String, Object> get(long id) {
        return view(requireRow(id));
    }

    public Map<String, Object> create(
            ManualChangeRequest request, long actorId, String actorName
    ) {
        String entityType = requireChoice(request.entityType(), ENTITY_TYPES, "entity_type");
        String operation = requireChoice(request.operation(), OPERATIONS, "operation");
        validateEntityOperation(entityType, operation);
        String targetLayer = request.targetLayer() == null || request.targetLayer().isBlank()
                ? "BOTH"
                : requireChoice(request.targetLayer(), TARGET_LAYERS, "target_layer");
        String entityKey = requireText(request.entityKey(), "entity_key");
        String visitId = blankToNull(request.visitId());
        String fileName = blankToNull(request.fileName());
        if (fileName == null && visitId != null) {
            fileName = fileNameForVisit(visitId);
        }
        final String insertVisitId = visitId;
        final String insertFileName = fileName;
        String payloadJson = jsonText(
                request.payload() == null ? objectMapper.createObjectNode() : request.payload()
        );
        String identityJson = request.identity() == null
                ? null : jsonText(request.identity());

        KeyHolder keyHolder = new GeneratedKeyHolder();
        try {
            jdbcTemplate.update(connection -> {
                PreparedStatement statement = connection.prepareStatement(
                        INSERT_SQL, Statement.RETURN_GENERATED_KEYS
                );
                statement.setString(1, entityType);
                statement.setString(2, entityKey);
                setNullableString(statement, 3, blankToNull(request.fallbackKey()));
                setNullableString(statement, 4, blankToNull(request.patientId()));
                setNullableString(statement, 5, insertVisitId);
                setNullableString(statement, 6, insertFileName);
                statement.setString(7, operation);
                statement.setString(8, targetLayer);
                statement.setString(9, payloadJson);
                setNullableString(statement, 10, identityJson);
                setNullableLong(statement, 11, request.sourceReviewTaskId());
                statement.setLong(12, actorId);
                statement.setLong(13, actorId);
                setNullableString(statement, 14, blankToNull(request.commentText()));
                return statement;
            }, keyHolder);
        } catch (DuplicateKeyException exception) {
            throw conflict("an ACTIVE manual change already exists for this entity");
        }

        Number key = keyHolder.getKey();
        if (key == null) {
            throw new IllegalStateException("manual change insert did not return an id");
        }
        Map<String, Object> created = get(key.longValue());
        auditService.record(
                actorId, actorName, "MANUAL_CHANGE_CREATE",
                entityType, entityKey, request.patientId(), visitId,
                null, created
        );
        return created;
    }

    public Map<String, Object> update(
            long id, ManualChangePatchRequest patch, long actorId, String actorName
    ) {
        Map<String, Object> before = requireRow(id);
        if ("RETIRED".equals(text(before, "status"))) {
            throw conflict("a retired manual change cannot be edited; reapply it first");
        }

        String entityKey = patch.entityKey() == null
                ? text(before, "entity_key")
                : requireText(patch.entityKey(), "entity_key");
        String operation = patch.operation() == null
                ? text(before, "operation")
                : requireChoice(patch.operation(), OPERATIONS, "operation");
        validateEntityOperation(text(before, "entity_type"), operation);
        String targetLayer = patch.targetLayer() == null
                ? text(before, "target_layer")
                : requireChoice(patch.targetLayer(), TARGET_LAYERS, "target_layer");
        String payloadJson = patch.payload() == null
                ? defaultRawJson(before, "payload_json", "{}")
                : jsonText(patch.payload());
        String identityJson = patch.identity() == null
                ? rawJsonText(before, "identity_json")
                : jsonText(patch.identity());

        try {
            jdbcTemplate.update(
                    "UPDATE manual_change SET entity_key = ?, fallback_key = ?, "
                            + "patient_id = ?, visit_id = ?, file_name = ?, "
                            + "operation = ?, target_layer = ?, payload_json = ?, "
                            + "identity_json = ?, comment_text = ?, revision = revision + 1, "
                            + "updated_by = ?, updated_at = NOW() WHERE id = ?",
                    entityKey,
                    patch.fallbackKey() == null
                            ? nullableText(before, "fallback_key")
                            : blankToNull(patch.fallbackKey()),
                    patch.patientId() == null
                            ? nullableText(before, "patient_id")
                            : blankToNull(patch.patientId()),
                    patch.visitId() == null
                            ? nullableText(before, "visit_id")
                            : blankToNull(patch.visitId()),
                    patch.fileName() == null
                            ? nullableText(before, "file_name")
                            : blankToNull(patch.fileName()),
                    operation,
                    targetLayer,
                    payloadJson,
                    identityJson,
                    patch.commentText() == null
                            ? nullableText(before, "comment_text")
                            : blankToNull(patch.commentText()),
                    actorId,
                    id
            );
        } catch (DuplicateKeyException exception) {
            throw conflict("another ACTIVE manual change already uses this entity key");
        }

        Map<String, Object> after = get(id);
        auditService.record(
                actorId, actorName, "MANUAL_CHANGE_UPDATE",
                text(before, "entity_type"), entityKey,
                text(after, "patient_id"), text(after, "visit_id"),
                view(before), after
        );
        return after;
    }

    public Map<String, Object> retire(long id, long actorId, String actorName) {
        Map<String, Object> before = requireRow(id);
        if ("RETIRED".equals(text(before, "status"))) {
            return view(before);
        }
        jdbcTemplate.update(
                "UPDATE manual_change SET status = 'RETIRED', orphan_since = NULL, "
                        + "updated_by = ?, updated_at = NOW() WHERE id = ?",
                actorId, id
        );
        Map<String, Object> after = get(id);
        auditService.record(
                actorId, actorName, "MANUAL_CHANGE_RETIRE",
                text(before, "entity_type"), text(before, "entity_key"),
                text(before, "patient_id"), text(before, "visit_id"),
                view(before), after
        );
        return after;
    }

    public Map<String, Object> reapply(long id, long actorId, String actorName) {
        Map<String, Object> before = requireRow(id);
        if ("ACTIVE".equals(text(before, "status"))) {
            return view(before);
        }
        try {
            jdbcTemplate.update(
                    "UPDATE manual_change SET status = 'ACTIVE', orphan_since = NULL, "
                            + "updated_by = ?, updated_at = NOW() WHERE id = ?",
                    actorId, id
            );
        } catch (DuplicateKeyException exception) {
            throw conflict("another ACTIVE manual change already uses this entity key");
        }
        Map<String, Object> after = get(id);
        auditService.record(
                actorId, actorName, "MANUAL_CHANGE_REAPPLY",
                text(before, "entity_type"), text(before, "entity_key"),
                text(before, "patient_id"), text(before, "visit_id"),
                view(before), after
        );
        return after;
    }

    /**
     * Active changes applicable to one visit, shaped for the Python overlay.
     */
    public List<Map<String, Object>> activeChangesForVisit(String visitId, String patientId) {
        List<Object> args = new ArrayList<>();
        StringBuilder where = new StringBuilder("status = 'ACTIVE'");
        if (visitId != null && !visitId.isBlank() && patientId != null && !patientId.isBlank()) {
            where.append(" AND (visit_id = ? OR (visit_id IS NULL AND patient_id = ?))");
            args.add(visitId);
            args.add(patientId);
        } else if (visitId != null && !visitId.isBlank()) {
            where.append(" AND visit_id = ?");
            args.add(visitId);
        } else if (patientId != null && !patientId.isBlank()) {
            where.append(" AND patient_id = ?");
            args.add(patientId);
        } else {
            throw new ResponseStatusException(
                    HttpStatus.BAD_REQUEST, "visit_id or patient_id is required"
            );
        }
        return changeRows(where.toString(), args);
    }

    /**
     * Active changes scoped to a source file. Used when a new extraction of
     * the same PDF arrives; visit ids do not exist yet at that point.
     */
    public List<Map<String, Object>> activeChangesForFile(String fileName) {
        if (fileName == null || fileName.isBlank()) {
            return List.of();
        }
        return changeRows(
                "status = 'ACTIVE' AND file_name = ?", List.of(fileName)
        );
    }

    private List<Map<String, Object>> changeRows(String where, List<Object> args) {
        List<Map<String, Object>> rows = jdbcTemplate.queryForList(
                "SELECT " + ACTIVE_CHANGE_COLUMNS + " FROM manual_change WHERE "
                        + where + " ORDER BY id",
                args.toArray()
        );
        List<Map<String, Object>> changes = new ArrayList<>();
        for (Map<String, Object> row : rows) {
            Map<String, Object> change = new LinkedHashMap<>();
            change.put("id", row.get("id"));
            change.put("contract_version", row.get("contract_version"));
            change.put("entity_type", row.get("entity_type"));
            change.put("entity_key", row.get("entity_key"));
            change.put("fallback_key", row.get("fallback_key"));
            change.put("patient_id", row.get("patient_id"));
            change.put("visit_id", row.get("visit_id"));
            change.put("file_name", row.get("file_name"));
            change.put("operation", row.get("operation"));
            change.put("target_layer", row.get("target_layer"));
            change.put("payload", parseJson(row.get("payload_json")));
            change.put("identity", parseJson(row.get("identity_json")));
            change.put("revision", row.get("revision"));
            change.put("comment_text", row.get("comment_text"));
            changes.add(change);
        }
        return changes;
    }

    public List<Map<String, Object>> learnedTerms() {
        return jdbcTemplate.queryForList(
                "SELECT raw_term, normalized_term, match_key, term_type, concept_id, "
                        + "decision, terminology_version, reviewer, source_review_id, "
                        + "source_mapping_id, comment_text "
                        + "FROM terminology_learned ORDER BY learned_id"
        );
    }

    public void markApplied(Collection<Long> ids) {
        for (Long id : ids) {
            jdbcTemplate.update(
                    "UPDATE manual_change SET last_applied_at = NOW(), updated_at = NOW() "
                            + "WHERE id = ?",
                    id
            );
        }
    }

    public void markOrphans(Collection<Long> ids) {
        for (Long id : ids) {
            jdbcTemplate.update(
                    "UPDATE manual_change SET status = 'ORPHANED', "
                            + "orphan_since = COALESCE(orphan_since, NOW()), "
                            + "updated_at = NOW() WHERE id = ? AND status = 'ACTIVE'",
                    id
            );
        }
    }

    private String buildWhere(
            String status, String entityType, String patientId, String visitId,
            List<Object> args
    ) {
        StringBuilder where = new StringBuilder("WHERE 1=1");
        appendFilter(where, args, "status", status);
        appendFilter(where, args, "entity_type", entityType);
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

    private Map<String, Object> requireRow(long id) {
        List<Map<String, Object>> rows = jdbcTemplate.queryForList(
                "SELECT * FROM manual_change WHERE id = ?", id
        );
        if (rows.isEmpty()) {
            throw new ResponseStatusException(HttpStatus.NOT_FOUND, "manual change not found");
        }
        return rows.get(0);
    }

    private String fileNameForVisit(String visitId) {
        List<Map<String, Object>> sources = jdbcTemplate.queryForList(
                "SELECT file_name FROM source_document WHERE visit_id = ? "
                        + "AND file_name IS NOT NULL AND file_name <> '' "
                        + "ORDER BY source_document_id LIMIT 1",
                visitId
        );
        if (!sources.isEmpty()) {
            Object value = sources.get(0).get("file_name");
            if (value != null && !String.valueOf(value).isBlank()) {
                return String.valueOf(value);
            }
        }
        List<Map<String, Object>> records = jdbcTemplate.queryForList(
                "SELECT structured_json FROM medical_record WHERE visit_id = ? "
                        + "ORDER BY id DESC LIMIT 1",
                visitId
        );
        if (records.isEmpty()) {
            return null;
        }
        JsonNode structured = parseJson(records.get(0).get("structured_json"));
        if (structured != null && structured.path("file_name").isTextual()) {
            String fileName = structured.path("file_name").asText("");
            return fileName.isBlank() ? null : fileName;
        }
        return null;
    }

    private Map<String, Object> view(Map<String, Object> row) {
        Map<String, Object> view = new LinkedHashMap<>(row);
        Object payload = view.remove("payload_json");
        Object identity = view.remove("identity_json");
        view.remove("active_unique_key");
        view.put("payload", parseJson(payload));
        view.put("identity", parseJson(identity));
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

    private String jsonText(JsonNode node) {
        try {
            return objectMapper.writeValueAsString(node);
        } catch (JsonProcessingException exception) {
            throw new ResponseStatusException(
                    HttpStatus.BAD_REQUEST, "invalid JSON payload"
            );
        }
    }

    private String requireChoice(String value, Set<String> allowed, String field) {
        String normalized = value == null
                ? "" : value.trim().toUpperCase(Locale.ROOT);
        if (!allowed.contains(normalized)) {
            throw new ResponseStatusException(
                    HttpStatus.BAD_REQUEST, field + " must be one of " + allowed
            );
        }
        return normalized;
    }

    /**
     * Reject combinations the Python overlay cannot apply. Without this the
     * change would be reported as an orphan after a successful rebuild.
     */
    private void validateEntityOperation(String entityType, String operation) {
        if ("EVENT".equals(entityType) && "APPEND".equals(operation)) {
            throw new ResponseStatusException(
                    HttpStatus.BAD_REQUEST, "EVENT changes support UPSERT or DELETE only"
            );
        }
        if ("PATIENT".equals(entityType) && !"UPSERT".equals(operation)) {
            throw new ResponseStatusException(
                    HttpStatus.BAD_REQUEST, "PATIENT changes support UPSERT only"
            );
        }
    }

    private String requireText(String value, String field) {
        if (value == null || value.isBlank()) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, field + " is required");
        }
        return value.trim();
    }

    private String text(Map<String, Object> row, String key) {
        Object value = row.get(key);
        return value == null ? "" : String.valueOf(value);
    }

    private String defaultText(Map<String, Object> row, String key, String fallback) {
        String value = text(row, key);
        return value.isBlank() ? fallback : value;
    }

    private String rawJsonText(Map<String, Object> row, String key) {
        Object value = row.get(key);
        if (value == null) {
            return null;
        }
        if (value instanceof byte[] bytes) {
            return new String(bytes, StandardCharsets.UTF_8);
        }
        return String.valueOf(value);
    }

    private String defaultRawJson(Map<String, Object> row, String key, String fallback) {
        String value = rawJsonText(row, key);
        return value == null || value.isBlank() ? fallback : value;
    }

    private String nullableText(Map<String, Object> row, String key) {
        Object value = row.get(key);
        return value == null ? null : String.valueOf(value);
    }

    private String blankToNull(String value) {
        return value == null || value.isBlank() ? null : value;
    }

    private void setNullableString(PreparedStatement statement, int index, String value)
            throws java.sql.SQLException {
        if (value == null) {
            statement.setNull(index, Types.VARCHAR);
        } else {
            statement.setString(index, value);
        }
    }

    private void setNullableLong(PreparedStatement statement, int index, Long value)
            throws java.sql.SQLException {
        if (value == null) {
            statement.setNull(index, Types.BIGINT);
        } else {
            statement.setLong(index, value);
        }
    }

    private ResponseStatusException conflict(String message) {
        return new ResponseStatusException(HttpStatus.CONFLICT, message);
    }
}
