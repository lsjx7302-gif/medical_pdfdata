package com.hospital.medical.admin.manualchange;

import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Collection;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;

import org.springframework.dao.DuplicateKeyException;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.web.server.ResponseStatusException;

import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.hospital.medical.admin.audit.AuditService;
import com.hospital.medical.admin.common.PageResponse;
import com.hospital.medical.admin.manualchange.dto.ManualChangeInsert;
import com.hospital.medical.admin.manualchange.dto.ManualChangePatchRequest;
import com.hospital.medical.admin.manualchange.dto.ManualChangeRequest;
import com.hospital.medical.admin.manualchange.dto.ManualChangeUpdateRow;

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

    private final ManualChangeMapper mapper;
    private final ObjectMapper objectMapper;
    private final AuditService auditService;

    public ManualChangeService(
            ManualChangeMapper mapper,
            ObjectMapper objectMapper,
            AuditService auditService
    ) {
        this.mapper = mapper;
        this.objectMapper = objectMapper;
        this.auditService = auditService;
    }

    public PageResponse<Map<String, Object>> list(
            String status, String entityType, String patientId, String visitId,
            int limit, int offset
    ) {
        String statusFilter = blankToNull(status);
        String entityTypeFilter = blankToNull(entityType);
        String patientIdFilter = blankToNull(patientId);
        String visitIdFilter = blankToNull(visitId);

        long total = mapper.count(
                statusFilter, entityTypeFilter, patientIdFilter, visitIdFilter
        );
        List<Map<String, Object>> rows = mapper.selectPage(
                statusFilter, entityTypeFilter, patientIdFilter, visitIdFilter,
                limit, offset
        );
        return new PageResponse<>(
                total, limit, offset, rows.stream().map(this::view).toList()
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
        String payloadJson = jsonText(
                request.payload() == null ? objectMapper.createObjectNode() : request.payload()
        );
        String identityJson = request.identity() == null
                ? null : jsonText(request.identity());

        ManualChangeInsert insert = new ManualChangeInsert();
        insert.setEntityType(entityType);
        insert.setEntityKey(entityKey);
        insert.setFallbackKey(blankToNull(request.fallbackKey()));
        insert.setPatientId(blankToNull(request.patientId()));
        insert.setVisitId(visitId);
        insert.setFileName(fileName);
        insert.setOperation(operation);
        insert.setTargetLayer(targetLayer);
        insert.setPayloadJson(payloadJson);
        insert.setIdentityJson(identityJson);
        insert.setSourceReviewTaskId(request.sourceReviewTaskId());
        insert.setCreatedBy(actorId);
        insert.setUpdatedBy(actorId);
        insert.setCommentText(blankToNull(request.commentText()));

        try {
            mapper.insert(insert);
        } catch (DuplicateKeyException exception) {
            throw conflict("an ACTIVE manual change already exists for this entity");
        }

        Long key = insert.getId();
        if (key == null) {
            throw new IllegalStateException("manual change insert did not return an id");
        }
        Map<String, Object> created = get(key);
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
            mapper.updateFields(new ManualChangeUpdateRow(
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
            ));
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
        mapper.retire(id, actorId);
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
            mapper.reapply(id, actorId);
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
        String visitFilter = blankToNull(visitId);
        String patientFilter = blankToNull(patientId);
        if (visitFilter == null && patientFilter == null) {
            throw new ResponseStatusException(
                    HttpStatus.BAD_REQUEST, "visit_id or patient_id is required"
            );
        }
        return changeViews(mapper.selectActiveForVisit(visitFilter, patientFilter));
    }

    /**
     * Active changes scoped to a source file. Used when a new extraction of
     * the same PDF arrives; visit ids do not exist yet at that point.
     */
    public List<Map<String, Object>> activeChangesForFile(String fileName) {
        if (fileName == null || fileName.isBlank()) {
            return List.of();
        }
        return changeViews(mapper.selectActiveForFile(fileName));
    }

    private List<Map<String, Object>> changeViews(List<Map<String, Object>> rows) {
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
        return mapper.selectLearnedTerms();
    }

    public void markApplied(Collection<Long> ids) {
        for (Long id : ids) {
            mapper.markApplied(id);
        }
    }

    public void markOrphans(Collection<Long> ids) {
        for (Long id : ids) {
            mapper.markOrphaned(id);
        }
    }

    private Map<String, Object> requireRow(long id) {
        Map<String, Object> row = mapper.selectById(id);
        if (row == null) {
            throw new ResponseStatusException(HttpStatus.NOT_FOUND, "manual change not found");
        }
        return row;
    }

    private String fileNameForVisit(String visitId) {
        String fileName = mapper.selectFileNameForVisit(visitId);
        if (fileName != null && !fileName.isBlank()) {
            return fileName;
        }
        JsonNode structured = parseJson(mapper.selectStructuredJsonForVisit(visitId));
        if (structured != null && structured.path("file_name").isTextual()) {
            String value = structured.path("file_name").asText("");
            return value.isBlank() ? null : value;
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

    private ResponseStatusException conflict(String message) {
        return new ResponseStatusException(HttpStatus.CONFLICT, message);
    }
}
