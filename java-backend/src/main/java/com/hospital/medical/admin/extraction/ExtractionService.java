package com.hospital.medical.admin.extraction;

import java.io.IOException;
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
import org.springframework.web.multipart.MultipartFile;
import org.springframework.web.server.ResponseStatusException;

import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.ObjectNode;
import com.hospital.medical.admin.audit.AuditService;
import com.hospital.medical.admin.clinical.ClinicalPersistenceService;
import com.hospital.medical.admin.common.PageResponse;
import com.hospital.medical.admin.integration.python.PythonServiceClient;
import com.hospital.medical.admin.integration.python.PythonServiceException;
import com.hospital.medical.admin.integration.python.dto.ExtractionPayload;
import com.hospital.medical.admin.manualchange.ManualChangeService;

/**
 * Uploads one PDF to the stateless Python extractor and persists the returned
 * payload. Java remains the only writer of clinical tables.
 */
@Service
public class ExtractionService {

    private final ObjectMapper objectMapper;
    private final PythonServiceClient pythonClient;
    private final ClinicalPersistenceService clinicalPersistence;
    private final ManualChangeService manualChangeService;
    private final AuditService auditService;
    private final ExtractionJobMapper jobMapper;
    private final TransactionTemplate transactionTemplate;

    public ExtractionService(
            ObjectMapper objectMapper,
            PythonServiceClient pythonClient,
            ClinicalPersistenceService clinicalPersistence,
            ManualChangeService manualChangeService,
            AuditService auditService,
            ExtractionJobMapper jobMapper,
            PlatformTransactionManager transactionManager
    ) {
        this.objectMapper = objectMapper;
        this.pythonClient = pythonClient;
        this.clinicalPersistence = clinicalPersistence;
        this.manualChangeService = manualChangeService;
        this.auditService = auditService;
        this.jobMapper = jobMapper;
        this.transactionTemplate = new TransactionTemplate(transactionManager);
    }

    public Map<String, Object> extract(
            MultipartFile file,
            String mode,
            Boolean bpLlm,
            long actorId,
            String actorName
    ) {
        if (file == null || file.isEmpty()) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "file is required");
        }
        String fileName = file.getOriginalFilename();
        if (fileName == null || fileName.isBlank()) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "file name is required");
        }
        if (!fileName.toLowerCase(Locale.ROOT).endsWith(".pdf")) {
            throw new ResponseStatusException(
                    HttpStatus.UNPROCESSABLE_ENTITY, "only PDF files are accepted"
            );
        }

        byte[] content;
        try {
            content = file.getBytes();
        } catch (IOException exception) {
            throw new ResponseStatusException(
                    HttpStatus.BAD_REQUEST, "cannot read uploaded file", exception
            );
        }

        String jobId = UUID.randomUUID().toString();
        // 医疗数据默认使用精确模式；上传接口未显式指定模式时不得退回快速模式。
        String normalizedMode =
                mode == null || mode.isBlank() ? "accurate" : mode.trim();
        jobMapper.insertJob(
                jobId, fileName, content.length, file.getContentType(),
                normalizedMode, bpLlm, actorId, actorName
        );

        try {
            List<Map<String, Object>> learned = manualChangeService.learnedTerms();
            List<Map<String, Object>> changes =
                    manualChangeService.activeChangesForFile(fileName);

            ExtractionPayload payload = pythonClient.extract(
                    content,
                    fileName,
                    file.getContentType(),
                    normalizedMode,
                    bpLlm,
                    objectMapper.valueToTree(learned),
                    objectMapper.valueToTree(changes)
            );

            if (!"success".equals(payload.status())) {
                throw new ResponseStatusException(
                        HttpStatus.UNPROCESSABLE_ENTITY,
                        payload.error() == null ? "extraction failed" : payload.error()
                );
            }

            // The internal Python endpoint writes uploads to a request-scoped temp
            // directory. Never persist that transient path into source_document or
            // the archive; the original PDF is an upstream input, not an archive.
            ExtractionPayload effective = withoutTemporaryPath(payload);

            List<Long> applied =
                    longList(effective.overlay(), "applied_change_ids");
            List<Long> orphans =
                    longList(effective.overlay(), "orphan_change_ids");
            Map<String, Object> summary = summary(effective, applied, orphans);
            summary.put("job_id", jobId);
            addPatientIdentity(summary, effective);
            String summaryJson = toJson(summary);

            transactionTemplate.executeWithoutResult(status -> {
                clinicalPersistence.persist(effective);
                manualChangeService.markApplied(applied);
                manualChangeService.markOrphans(orphans);
                jobMapper.markSucceeded(
                        jobId, effective.patientId(), effective.visitId(),
                        summaryJson
                );
                auditService.record(
                        actorId, actorName, "EXTRACTION_SUCCESS", "VISIT",
                        effective.visitId(), effective.patientId(), effective.visitId(),
                        null, summary
                );
            });
            return summary;
        } catch (PythonServiceException exception) {
            markFailedQuietly(jobId, exception.getMessage());
            if (exception.statusCode() == 400 || exception.statusCode() == 422) {
                throw new ResponseStatusException(
                        HttpStatus.UNPROCESSABLE_ENTITY,
                        "extraction failed: " + exception.getMessage(),
                        exception
                );
            }
            throw new ResponseStatusException(
                    HttpStatus.BAD_GATEWAY,
                    "Python extraction failed: " + exception.getMessage(),
                    exception
            );
        } catch (ResponseStatusException exception) {
            markFailedQuietly(jobId, exception.getReason());
            throw exception;
        } catch (RuntimeException exception) {
            markFailedQuietly(jobId, exception.getMessage());
            throw exception;
        }
    }

    public PageResponse<Map<String, Object>> listJobs(
            int limit,
            int offset,
            String status,
            String patientId,
            String visitId,
            String q
    ) {
        String statusFilter = blankToNull(status);
        String patientFilter = blankToNull(patientId);
        String visitFilter = blankToNull(visitId);
        String keyword = blankToNull(q);
        long total = jobMapper.countJobs(
                statusFilter, patientFilter, visitFilter, keyword
        );
        List<Map<String, Object>> items = jobMapper.selectJobs(
                statusFilter, patientFilter, visitFilter, keyword,
                limit, offset
        ).stream().map(this::jobView).toList();
        return new PageResponse<>(total, limit, offset, items);
    }

    public Map<String, Object> jobDetail(String jobId) {
        Map<String, Object> row = jobMapper.selectJob(jobId);
        if (row == null) {
            throw new ResponseStatusException(
                    HttpStatus.NOT_FOUND, "extraction job not found"
            );
        }
        return jobView(row);
    }

    private void addPatientIdentity(
            Map<String, Object> summary, ExtractionPayload payload
    ) {
        JsonNode patient = payload.patient();
        if (patient == null || !patient.isObject()) {
            return;
        }
        summary.put("masked_name", patient.path("masked_name").asText(""));
        summary.put(
                "masked_identifier",
                patient.path("masked_identifier").asText("")
        );
    }

    private String toJson(Object value) {
        try {
            return objectMapper.writeValueAsString(value);
        } catch (JsonProcessingException exception) {
            throw new ResponseStatusException(
                    HttpStatus.INTERNAL_SERVER_ERROR,
                    "cannot serialize extraction summary",
                    exception
            );
        }
    }

    private Map<String, Object> jobView(Map<String, Object> row) {
        Map<String, Object> view = new LinkedHashMap<>(row);
        Object raw = row.get("summary_json");
        if (raw instanceof String text && !text.isBlank()) {
            try {
                view.put("summary", objectMapper.readValue(text, Map.class));
            } catch (JsonProcessingException ignored) {
                // Keep the raw summary_json; the UI can still show the job.
            }
        }
        return view;
    }

    private String blankToNull(String value) {
        return value == null || value.isBlank() ? null : value.trim();
    }

    private void markFailedQuietly(String jobId, String message) {
        try {
            jobMapper.markFailed(
                    jobId,
                    message == null || message.isBlank()
                            ? "extraction failed"
                            : message
            );
        } catch (RuntimeException ignored) {
            // Preserve the original extraction error.
        }
    }

    private Map<String, Object> summary(
            ExtractionPayload payload, List<Long> applied, List<Long> orphans
    ) {
        Map<String, Object> summary = new LinkedHashMap<>();
        summary.put("contract_version", payload.contractVersion());
        summary.put("status", payload.status());
        summary.put("file_name", payload.fileName());
        summary.put("pdf_path", payload.pdfPath());
        summary.put("chunks", payload.chunks());
        summary.put("patient_id", payload.patientId());
        summary.put("visit_id", payload.visitId());
        JsonNode overlay = payload.overlay();
        summary.put(
                "overlay_revision",
                overlay == null ? 0 : overlay.path("revision").asInt(0)
        );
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

    private List<Long> longList(JsonNode overlay, String field) {        if (overlay == null) {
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

    private ExtractionPayload withoutTemporaryPath(ExtractionPayload payload) {
        return new ExtractionPayload(
                payload.contractVersion(),
                payload.status(),
                payload.fileName(),
                "",
                payload.chunks(),
                payload.patient(),
                payload.patientId(),
                payload.visitId(),
                sanitizeRaw(payload.raw()),
                sanitizeRaw(payload.rawOriginal()),
                payload.rawText(),
                payload.reportRows(),
                payload.factIds(),
                payload.terminologyTerms(),
                payload.overlay(),
                payload.warnings(),
                payload.error()
        );
    }

    /**
     * The raw payload also carries source_document.pdf_path, which points at
     * the same request-scoped temp file for uploads. Clear it everywhere so
     * neither the archive nor source_document records a dead path.
     */
    private JsonNode sanitizeRaw(JsonNode raw) {
        if (raw == null || !raw.isObject()) {
            return raw;
        }
        ObjectNode copy = raw.deepCopy();
        JsonNode documents = copy.get("source_documents");
        if (documents != null && documents.isArray()) {
            for (JsonNode document : documents) {
                if (document.isObject()) {
                    ((ObjectNode) document).put("pdf_path", "");
                }
            }
        }
        return copy;
    }
}
