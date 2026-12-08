package com.hospital.medical.admin.review;

import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.server.ResponseStatusException;

import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.hospital.medical.admin.audit.AuditService;
import com.hospital.medical.admin.clinical.ClinicalQueryMapper;
import com.hospital.medical.admin.clinical.ClinicalQueryService;
import com.hospital.medical.admin.common.PageResponse;
import com.hospital.medical.admin.manualchange.ManualChangeService;
import com.hospital.medical.admin.manualchange.dto.ManualChangeRequest;
import com.hospital.medical.admin.rebuild.RebuildService;
import com.hospital.medical.admin.review.dto.ReviewCorrectionRequest;

/**
 * Review-task queries and human actions. A resolution may carry a correction;
 * in that case Java writes manual_change, asks Python to rebuild the visit and
 * persists the effective result before marking the task RESOLVED.
 */
@Service
public class ReviewTaskService {

    private final ReviewTaskMapper mapper;
    private final ObjectMapper objectMapper;
    private final ManualChangeService manualChangeService;
    private final RebuildService rebuildService;
    private final AuditService auditService;
    private final ClinicalQueryMapper clinicalQueryMapper;
    private final ClinicalQueryService clinicalQueryService;

    public ReviewTaskService(
            ReviewTaskMapper mapper,
            ObjectMapper objectMapper,
            ManualChangeService manualChangeService,
            RebuildService rebuildService,
            AuditService auditService,
            ClinicalQueryMapper clinicalQueryMapper,
            ClinicalQueryService clinicalQueryService
    ) {
        this.mapper = mapper;
        this.objectMapper = objectMapper;
        this.manualChangeService = manualChangeService;
        this.rebuildService = rebuildService;
        this.auditService = auditService;
        this.clinicalQueryMapper = clinicalQueryMapper;
        this.clinicalQueryService = clinicalQueryService;
    }

    public PageResponse<Map<String, Object>> list(
            String status, String taskType, String patientId, String visitId,
            int limit, int offset
    ) {
        String statusFilter = blankToNull(status);
        String taskTypeFilter = blankToNull(taskType);
        String patientIdFilter = blankToNull(patientId);
        String visitIdFilter = blankToNull(visitId);

        long total = mapper.count(
                statusFilter, taskTypeFilter, patientIdFilter, visitIdFilter
        );
        List<Map<String, Object>> items = mapper.selectPage(
                statusFilter, taskTypeFilter, patientIdFilter, visitIdFilter,
                limit, offset
        );
        return new PageResponse<>(total, limit, offset, items);
    }

    public Map<String, Object> get(long id) {
        Map<String, Object> task = mapper.selectById(id);
        if (task == null) {
            throw new ResponseStatusException(HttpStatus.NOT_FOUND, "review task not found");
        }
        return task;
    }

    /**
     * Everything the review detail page needs in one request: the task, the
     * matched clinical row, patient/visit summaries, archive status and (for
     * patient-level ICD tasks) the affected report rows.
     */
    public Map<String, Object> context(long id) {
        Map<String, Object> task = get(id);
        String patientId = text(task, "patient_id");
        String visitId = text(task, "visit_id");
        String entityType = text(task, "entity_type");
        String entityKey = text(task, "entity_key");

        Map<String, Object> result = new LinkedHashMap<>();
        result.put("task", task);
        result.put("patient", patientSummary(patientId));
        result.put("visit", visitSummary(visitId));
        result.put("clinical_row", clinicalRow(entityType, entityKey));
        result.put(
                "archive",
                visitId.isBlank() ? null : clinicalQueryService.archiveStatus(visitId)
        );
        if (!patientId.isBlank() && "DIAGNOSIS_ICD11".equals(entityType)) {
            result.put(
                    "diagnosis_infos",
                    clinicalQueryMapper.selectDiagnosisInfos(patientId)
            );
        }
        return result;
    }

    private Map<String, Object> patientSummary(String patientId) {
        if (patientId.isBlank()) {
            return Map.of();
        }
        List<Map<String, Object>> rows =
                clinicalQueryMapper.selectPatientSummary(patientId);
        return rows.isEmpty() ? Map.of() : rows.get(0);
    }

    private Map<String, Object> visitSummary(String visitId) {
        if (visitId.isBlank()) {
            return Map.of();
        }
        Map<String, Object> row = clinicalQueryMapper.selectVisitSummary(visitId);
        return row == null ? Map.of() : row;
    }

    private Map<String, Object> clinicalRow(String entityType, String entityKey) {
        if (entityKey.isBlank()) {
            return null;
        }
        return switch (entityType) {
            case "BP" -> clinicalQueryMapper.selectBloodPressureById(entityKey);
            case "DIAGNOSIS" -> clinicalQueryMapper.selectDiagnosisById(entityKey);
            case "EVENT" -> clinicalQueryMapper.selectEventById(entityKey);
            case "LAB" -> labRow(entityKey);
            default -> null;
        };
    }

    private Map<String, Object> labRow(String entityKey) {
        if (entityKey.startsWith("LABINFO:")) {
            try {
                return clinicalQueryMapper.selectLabById(
                        Long.parseLong(entityKey.substring("LABINFO:".length()))
                );
            } catch (NumberFormatException exception) {
                return null;
            }
        }
        return clinicalQueryMapper.selectLabBySourceFactId(entityKey);
    }

    public Map<String, Object> stats() {
        Map<String, Object> response = new LinkedHashMap<>();
        response.put("total", mapper.countAll());
        response.put("active", mapper.countOpen());
        response.put("closed", mapper.countClosed());
        response.put("by_status", grouped(mapper.groupByStatus()));
        response.put("by_type", grouped(mapper.groupByType()));
        response.put("by_severity", grouped(mapper.groupBySeverity()));
        response.put("active_by_type", grouped(mapper.groupActiveByType()));
        response.put("active_by_severity", grouped(mapper.groupActiveBySeverity()));
        return response;
    }

    @Transactional
    public Map<String, Object> claim(long id, long actorId, String actorName) {
        Map<String, Object> task = requireTask(id);
        int updated = mapper.claim(id, actorId);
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
        mapper.resolve(id, resolution, comment);
        writeAction(id, "RESOLVE", actorId, comment,
                Map.of("resolution", resolution));
        writeAudit(actorId, actorName, "REVIEW_RESOLVE", task,
                Map.of("status", "RESOLVED", "resolution", resolution));
        return get(id);
    }

    /**
     * Resolve a task by writing a manual change and rebuilding its visit.
     *
     * This method is intentionally not transactional: if the rebuild fails the
     * manual change must stay ACTIVE for the next extraction, while the task
     * remains open. The persisted rebuild itself is transactional.
     */
    public Map<String, Object> resolveWithCorrection(
            long id,
            long actorId,
            String actorName,
            String resolution,
            String comment,
            ReviewCorrectionRequest correction
    ) {
        Map<String, Object> task = requireTask(id);
        String visitId = text(task, "visit_id");
        String entityType = text(task, "entity_type");
        String entityKey = text(task, "entity_key");
        if (visitId.isBlank()) {
            throw new ResponseStatusException(
                    HttpStatus.CONFLICT,
                    "review task has no visit scope; create the manual change and rebuild manually"
            );
        }
        if (entityType.isBlank() || entityKey.isBlank()) {
            throw new ResponseStatusException(
                    HttpStatus.CONFLICT, "review task is missing entity_type or entity_key"
            );
        }

        ManualChangeRequest changeRequest = new ManualChangeRequest(
                entityType,
                entityKey,
                nullableText(task, "fallback_key"),
                nullableText(task, "patient_id"),
                visitId,
                null,
                correction.operation(),
                "BOTH",
                correction.payload(),
                correction.identity(),
                id,
                firstNonBlank(correction.comment(), comment, "review " + id)
        );
        Map<String, Object> change = manualChangeService.create(
                changeRequest, actorId, actorName
        );
        long changeId = ((Number) change.get("id")).longValue();

        rebuildService.rebuildVisit(visitId, actorId, actorName, id, comment);

        Map<String, Object> applied = manualChangeService.get(changeId);
        if ("ORPHANED".equals(text(applied, "status"))) {
            throw new ResponseStatusException(
                    HttpStatus.CONFLICT,
                    "correction did not match any record; the manual change is ORPHANED"
            );
        }

        return resolve(
                id,
                actorId,
                actorName,
                firstNonBlank(resolution, "CORRECTION_APPLIED"),
                comment == null ? "" : comment
        );
    }

    @Transactional
    public Map<String, Object> dismiss(long id, long actorId, String actorName, String comment) {
        Map<String, Object> task = requireTask(id);
        mapper.dismiss(id, comment);
        writeAction(id, "DISMISS", actorId, comment, Map.of("resolution", "SKIPPED"));
        writeAudit(actorId, actorName, "REVIEW_DISMISS", task,
                Map.of("status", "DISMISSED"));
        return get(id);
    }

    @Transactional
    public Map<String, Object> reopen(long id, long actorId, String actorName, String comment) {
        Map<String, Object> task = requireTask(id);
        mapper.reopen(id, comment);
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

    private Map<String, Object> requireTask(long id) {
        Map<String, Object> task = mapper.selectById(id);
        if (task == null) {
            throw new ResponseStatusException(HttpStatus.NOT_FOUND, "review task not found");
        }
        return task;
    }

    private void writeAction(
            long taskId, String action, long actorId, String comment, Map<String, Object> payload
    ) {
        mapper.insertAction(taskId, action, actorId, comment, toJson(payload));
    }

    private void writeAudit(
            long actorId, String actorName, String action,
            Map<String, Object> before, Map<String, Object> after
    ) {
        auditService.record(
                actorId,
                actorName,
                action,
                text(before, "entity_type"),
                text(before, "entity_key"),
                text(before, "patient_id"),
                text(before, "visit_id"),
                before,
                after
        );
    }

    private Map<String, Long> grouped(List<Map<String, Object>> rows) {
        Map<String, Long> result = new LinkedHashMap<>();
        for (Map<String, Object> row : rows) {
            Object key = row.get("group_key");
            Object total = row.get("group_total");
            result.put(
                    key == null ? null : String.valueOf(key),
                    total == null ? 0L : ((Number) total).longValue()
            );
        }
        return result;
    }

    private String text(Map<String, Object> row, String key) {
        Object value = row.get(key);
        return value == null ? "" : String.valueOf(value);
    }

    private String nullableText(Map<String, Object> row, String key) {
        Object value = row.get(key);
        return value == null ? null : String.valueOf(value);
    }

    private String blankToNull(String value) {
        return value == null || value.isBlank() ? null : value;
    }

    private String firstNonBlank(String... values) {
        for (String value : values) {
            if (value != null && !value.isBlank()) {
                return value;
            }
        }
        return "";
    }

    private String toJson(Object value) {
        try {
            return objectMapper.writeValueAsString(value);
        } catch (JsonProcessingException exception) {
            return "{}";
        }
    }
}
