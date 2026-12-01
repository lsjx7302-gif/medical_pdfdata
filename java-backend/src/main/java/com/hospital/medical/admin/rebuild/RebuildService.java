package com.hospital.medical.admin.rebuild;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.UUID;

import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.support.TransactionTemplate;
import org.springframework.web.server.ResponseStatusException;

import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.hospital.medical.admin.audit.AuditService;
import com.hospital.medical.admin.clinical.ClinicalPersistenceService;
import com.hospital.medical.admin.common.PageResponse;
import com.hospital.medical.admin.integration.python.PythonServiceClient;
import com.hospital.medical.admin.integration.python.PythonServiceException;
import com.hospital.medical.admin.integration.python.dto.ExtractionPayload;
import com.hospital.medical.admin.manualchange.ManualChangeService;

/**
 * Rebuilds one visit from the retained archive:
 * archived raw_original + ACTIVE manual changes + learned terminology
 * -> Python stateless rebuild -> Java persistence.
 *
 * The archive is never deleted here. When it has expired the request fails
 * with 409 and manual changes stay ACTIVE for the next extraction.
 */
@Service
public class RebuildService {

    private final RebuildMapper mapper;
    private final ObjectMapper objectMapper;
    private final PythonServiceClient pythonClient;
    private final ClinicalPersistenceService clinicalPersistence;
    private final ManualChangeService manualChangeService;
    private final AuditService auditService;
    private final VisitLockService visitLockService;
    private final TransactionTemplate transactionTemplate;

    public RebuildService(
            RebuildMapper mapper,
            ObjectMapper objectMapper,
            PythonServiceClient pythonClient,
            ClinicalPersistenceService clinicalPersistence,
            ManualChangeService manualChangeService,
            AuditService auditService,
            VisitLockService visitLockService,
            PlatformTransactionManager transactionManager
    ) {
        this.mapper = mapper;
        this.objectMapper = objectMapper;
        this.pythonClient = pythonClient;
        this.clinicalPersistence = clinicalPersistence;
        this.manualChangeService = manualChangeService;
        this.auditService = auditService;
        this.visitLockService = visitLockService;
        this.transactionTemplate = new TransactionTemplate(transactionManager);
    }

    public Map<String, Object> rebuildVisit(
            String visitId,
            long actorId,
            String actorName,
            Long reviewTaskId,
            String comment
    ) {
        if (visitId == null || visitId.isBlank()) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "visit_id is required");
        }
        return visitLockService.withLock(
                visitId,
                () -> doRebuild(visitId, actorId, actorName, reviewTaskId, comment)
        );
    }

    public Map<String, Object> getJob(String jobId) {
        Map<String, Object> row = mapper.selectJob(jobId);
        if (row == null) {
            throw new ResponseStatusException(HttpStatus.NOT_FOUND, "rebuild job not found");
        }
        Map<String, Object> view = new LinkedHashMap<>(row);
        Object result = view.remove("result_json");
        view.put("result", parseJson(result));
        return view;
    }

    public PageResponse<Map<String, Object>> listJobs(
            String visitId, String status, int limit, int offset
    ) {
        String visitFilter = visitId == null || visitId.isBlank()
                ? null : visitId.trim();
        String statusFilter = status == null || status.isBlank()
                ? null : status.trim().toUpperCase(Locale.ROOT);
        long total = mapper.countJobs(visitFilter, statusFilter);
        List<Map<String, Object>> items = mapper.selectJobs(
                visitFilter, statusFilter, limit, offset
        );
        return new PageResponse<>(total, limit, offset, items);
    }

    private Map<String, Object> doRebuild(
            String visitId,
            long actorId,
            String actorName,
            Long reviewTaskId,
            String comment
    ) {
        Archive archive = loadArchive(visitId);
        String patientId = resolvePatientId(visitId, archive.raw());
        String jobId = UUID.randomUUID().toString();
        insertJob(jobId, visitId, actorId, reviewTaskId);

        try {
            List<Map<String, Object>> changes =
                    manualChangeService.activeChangesForVisit(visitId, patientId);
            List<Map<String, Object>> learned = manualChangeService.learnedTerms();

            ExtractionPayload payload = pythonClient.rebuild(
                    archive.rawOriginal(),
                    archive.rawText(),
                    archive.fileName(),
                    archive.pdfPath(),
                    objectMapper.valueToTree(learned),
                    objectMapper.valueToTree(changes)
            );
            if (!"success".equals(payload.status())) {
                throw new PythonServiceException(
                        422, payload.error() == null ? "rebuild failed" : payload.error()
                );
            }
            if (payload.visitId() != null
                    && !payload.visitId().isBlank()
                    && !visitId.equals(payload.visitId())) {
                throw new ResponseStatusException(
                        HttpStatus.CONFLICT,
                        "rebuild payload belongs to a different visit"
                );
            }

            List<Long> applied = longList(payload.overlay(), "applied_change_ids");
            List<Long> orphans = longList(payload.overlay(), "orphan_change_ids");
            int overlayRevision = payload.overlay() == null
                    ? 0 : payload.overlay().path("revision").asInt(0);
            Map<String, Object> summary = summary(
                    payload, visitId, patientId, applied, orphans, overlayRevision
            );

            transactionTemplate.executeWithoutResult(status -> {
                clinicalPersistence.persist(payload);
                manualChangeService.markApplied(applied);
                manualChangeService.markOrphans(orphans);
                updateJobSuccess(
                        jobId, overlayRevision, applied.size(), orphans.size(), summary
                );
                auditService.record(
                        actorId, actorName, "REBUILD_SUCCESS", "VISIT", visitId,
                        patientId, visitId, null, summary
                );
            });
            return getJob(jobId);
        } catch (PythonServiceException exception) {
            failJob(jobId, "PYTHON_ERROR", exception.getMessage());
            throw new ResponseStatusException(
                    HttpStatus.BAD_GATEWAY,
                    "Python rebuild failed: " + exception.getMessage(),
                    exception
            );
        } catch (ResponseStatusException exception) {
            failJob(jobId, "REBUILD_REJECTED", exception.getReason());
            throw exception;
        } catch (RuntimeException exception) {
            failJob(jobId, "REBUILD_FAILED", exception.getMessage());
            throw new ResponseStatusException(
                    HttpStatus.INTERNAL_SERVER_ERROR,
                    "rebuild failed: " + exception.getMessage(),
                    exception
            );
        }
    }

    private Archive loadArchive(String visitId) {
        Map<String, Object> row = mapper.selectLatestArchive(visitId);
        if (row == null) {
            throw new ResponseStatusException(
                    HttpStatus.CONFLICT,
                    "archive unavailable for this visit; manual changes stay ACTIVE "
                            + "and will apply on the next extraction"
            );
        }
        Object structuredValue = row.get("structured_json");
        if (structuredValue == null || String.valueOf(structuredValue).isBlank()) {
            throw new ResponseStatusException(
                    HttpStatus.CONFLICT, "archive has no structured_json"
            );
        }
        JsonNode structured;
        try {
            structured = objectMapper.readTree(String.valueOf(structuredValue));
        } catch (JsonProcessingException exception) {
            throw new ResponseStatusException(
                    HttpStatus.CONFLICT, "archive structured_json is invalid"
            );
        }
        JsonNode raw = structured.path("raw");
        JsonNode rawOriginal = structured.path("raw_original");
        JsonNode source = rawOriginal.isObject() && rawOriginal.size() > 0
                ? rawOriginal : raw;
        if (!source.isObject() || source.size() == 0) {
            throw new ResponseStatusException(
                    HttpStatus.CONFLICT, "archive has no raw extraction payload"
            );
        }
        Object rawText = row.get("raw_text");
        return new Archive(
                source,
                raw,
                rawText == null ? "" : String.valueOf(rawText),
                structured.path("file_name").asText(""),
                structured.path("pdf_path").asText("")
        );
    }

    private String resolvePatientId(String visitId, JsonNode raw) {
        String fromRaw = text(raw, "patient_internal_id");
        if (!fromRaw.isBlank()) {
            return fromRaw;
        }
        String patientId = mapper.selectPatientIdForVisit(visitId);
        return patientId == null ? "" : patientId;
    }

    private void insertJob(String jobId, String visitId, long actorId, Long reviewTaskId) {
        mapper.insertJob(
                jobId,
                visitId,
                actorId,
                reviewTaskId == null ? "MANUAL" : "REVIEW"
        );
    }

    private void updateJobSuccess(
            String jobId,
            int overlayRevision,
            int appliedCount,
            int orphanCount,
            Map<String, Object> summary
    ) {
        mapper.updateJobSuccess(
                jobId,
                overlayRevision,
                appliedCount,
                orphanCount,
                toJson(summary)
        );
    }

    private void failJob(String jobId, String errorCode, String message) {
        String safeMessage = message == null ? "" : message;
        if (safeMessage.length() > 2000) {
            safeMessage = safeMessage.substring(0, 2000);
        }
        mapper.failJob(jobId, errorCode, safeMessage);
    }

    private Map<String, Object> summary(
            ExtractionPayload payload,
            String visitId,
            String patientId,
            List<Long> applied,
            List<Long> orphans,
            int overlayRevision
    ) {
        Map<String, Object> summary = new LinkedHashMap<>();
        summary.put("visit_id", visitId);
        summary.put("patient_id", patientId);
        summary.put("file_name", payload.fileName());
        summary.put("contract_version", payload.contractVersion());
        summary.put("overlay_revision", overlayRevision);
        summary.put("applied_change_ids", applied);
        summary.put("orphan_change_ids", orphans);

        Map<String, Object> counts = new LinkedHashMap<>();
        JsonNode reportRows = payload.reportRows();
        if (reportRows != null) {
            counts.put("blood_pressure", reportRows.path("blood_pressure").size());
            counts.put("diagnosis", reportRows.path("diagnosis").size());
            counts.put("lab_result", reportRows.path("lab_result").size());
            counts.put("summary", reportRows.path("summary").size());
        }
        summary.put("report_row_counts", counts);
        return summary;
    }

    private List<Long> longList(JsonNode overlay, String field) {
        if (overlay == null) {
            return List.of();
        }
        JsonNode values = overlay.get(field);
        if (values == null || !values.isArray()) {
            return List.of();
        }
        List<Long> ids = new ArrayList<>();
        for (JsonNode value : values) {
            if (value.isNumber()) {
                ids.add(value.asLong());
            } else if (value.isTextual() && !value.asText().isBlank()) {
                try {
                    ids.add(Long.parseLong(value.asText().trim()));
                } catch (NumberFormatException ignored) {
                    // The Python overlay returns numeric ids; ignore anything else.
                }
            }
        }
        return ids;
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

    private String text(JsonNode node, String field) {
        if (node == null) {
            return "";
        }
        JsonNode value = node.get(field);
        return value == null || value.isNull() ? "" : value.asText("");
    }

    private String toJson(Object value) {
        try {
            return objectMapper.writeValueAsString(value);
        } catch (JsonProcessingException exception) {
            return "{}";
        }
    }

    private record Archive(
            JsonNode rawOriginal,
            JsonNode raw,
            String rawText,
            String fileName,
            String pdfPath
    ) {
    }
}
