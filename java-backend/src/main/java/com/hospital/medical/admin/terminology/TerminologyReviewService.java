package com.hospital.medical.admin.terminology;

import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;

import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.transaction.support.TransactionTemplate;
import org.springframework.web.server.ResponseStatusException;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.hospital.medical.admin.audit.AuditService;
import com.hospital.medical.admin.common.PageResponse;
import com.hospital.medical.admin.integration.python.PythonServiceClient;
import com.hospital.medical.admin.integration.python.PythonServiceException;
import com.hospital.medical.admin.integration.python.dto.TerminologyDecisionPlan;
import com.hospital.medical.admin.integration.python.dto.TerminologyDecisionPlanRequest;
import com.hospital.medical.admin.terminology.dto.TerminologyLearnedRow;

/**
 * Terminology review queue and resolution. Python builds the validated write
 * plan (including the normalized learned-term key); Java applies it in one
 * transaction because it is the sole writer of the terminology tables.
 */
@Service
public class TerminologyReviewService {

    private static final Set<String> REVIEW_STATUSES =
            Set.of("approved", "corrected", "rejected");
    private static final Set<String> FILTER_STATUSES =
            Set.of("pending", "pending_confirmation", "approved", "corrected",
                    "rejected", "superseded");

    private final TerminologyReviewMapper mapper;
    private final ObjectMapper objectMapper;
    private final PythonServiceClient pythonClient;
    private final AuditService auditService;
    private final TransactionTemplate transactionTemplate;

    public TerminologyReviewService(
            TerminologyReviewMapper mapper,
            ObjectMapper objectMapper,
            PythonServiceClient pythonClient,
            AuditService auditService,
            PlatformTransactionManager transactionManager
    ) {
        this.mapper = mapper;
        this.objectMapper = objectMapper;
        this.pythonClient = pythonClient;
        this.auditService = auditService;
        this.transactionTemplate = new TransactionTemplate(transactionManager);
    }

    public PageResponse<Map<String, Object>> list(
            String status, int limit, int offset
    ) {
        String effective = status == null || status.isBlank()
                ? null : requireFilterStatus(status);
        long total = mapper.countReviews(effective);
        List<Map<String, Object>> rows = mapper.selectReviews(effective, limit, offset);
        return new PageResponse<>(
                total,
                limit,
                offset,
                rows.stream().map(this::view).toList()
        );
    }

    public Map<String, Object> get(long reviewId) {
        return view(requireReview(reviewId));
    }

    public Map<String, Object> stats() {
        Map<String, Object> result = new LinkedHashMap<>();
        result.put("by_status", grouped(mapper.groupByStatus()));
        result.put("pending", mapper.countByStatus("pending"));
        result.put("pending_confirmation", mapper.countByStatus("pending_confirmation"));
        result.put("pending_distinct_terms", mapper.countPendingDistinctTerms());
        result.put("auto_approved_distinct_terms", mapper.countAutoApprovedDistinctTerms());
        result.put("learned", mapper.countLearned());
        return result;
    }

    /**
     * Enqueue one confirmation review per distinct auto-approved term. Existing
     * open reviews and terms already confirmed in terminology_learned are
     * skipped, so the endpoint is idempotent.
     */
    @Transactional
    public Map<String, Object> enqueueAutoApproved(long actorId, String actorName) {
        List<Map<String, Object>> rows = mapper.selectAutoApprovedToEnqueue();

        int enqueued = 0;
        for (Map<String, Object> row : rows) {
            Object mappingId = row.get("mapping_id");
            if (mappingId == null) {
                continue;
            }
            mapper.insertReview(
                    ((Number) mappingId).longValue(), "pending_confirmation"
            );
            enqueued++;
        }

        Map<String, Object> result = new LinkedHashMap<>();
        result.put("enqueued", enqueued);
        result.put("status", "pending_confirmation");
        result.put("scanned", rows.size());
        auditService.record(
                actorId,
                actorName,
                "TERMINOLOGY_ENQUEUE_AUTO_APPROVED",
                "TERMINOLOGY_REVIEW",
                "auto_approved",
                null,
                null,
                null,
                result
        );
        return result;
    }

    public List<Map<String, Object>> searchConcepts(String keyword, int limit) {
        String like = "%" + (keyword == null ? "" : keyword.trim()) + "%";
        return mapper.searchConcepts(like, limit);
    }

    public Map<String, Object> resolve(
            long reviewId,
            String statusInput,
            String conceptId,
            String comment,
            long actorId,
            String actorName
    ) {
        String status = requireStatus(statusInput);
        String selectedConceptId = blankToNull(conceptId);
        Map<String, Object> row = requireReview(reviewId);
        String reviewStatus = text(row, "review_status");
        if (!"pending".equals(reviewStatus)
                && !"pending_confirmation".equals(reviewStatus)) {
            throw conflict("review is not open");
        }

        String terminologyVersion = text(row, "terminology_version");
        boolean conceptExists = true;
        if (selectedConceptId != null) {
            conceptExists = mapper.countActiveConcept(
                    selectedConceptId, terminologyVersion
            ) > 0;
        }

        String reviewer = actorName == null || actorName.isBlank()
                ? "system" : actorName;
        TerminologyDecisionPlanRequest request = new TerminologyDecisionPlanRequest(
                1,
                reviewId,
                reviewer,
                status,
                selectedConceptId,
                comment == null ? "" : comment,
                new TerminologyDecisionPlanRequest.Review(
                        longValue(row, "mapping_id"),
                        reviewStatus,
                        terminologyVersion,
                        text(row, "term_type"),
                        text(row, "normalized_term"),
                        text(row, "raw_term"),
                        nullableText(row, "current_concept_id")
                ),
                conceptExists
        );

        TerminologyDecisionPlan plan;
        try {
            plan = pythonClient.terminologyDecisionPlan(request);
        } catch (PythonServiceException exception) {
            if (exception.statusCode() == 400 || exception.statusCode() == 422) {
                throw new ResponseStatusException(
                        HttpStatus.UNPROCESSABLE_ENTITY,
                        "terminology decision rejected: " + exception.getMessage(),
                        exception
                );
            }
            throw new ResponseStatusException(
                    HttpStatus.BAD_GATEWAY,
                    "Python terminology decision failed: " + exception.getMessage(),
                    exception
            );
        }

        if (!"success".equals(plan.status()) || plan.decision() == null) {
            throw new ResponseStatusException(
                    HttpStatus.BAD_GATEWAY, "Python returned an invalid decision plan"
            );
        }
        TerminologyDecisionPlan.Decision decision = plan.decision();
        Long mappingId = longValue(row, "mapping_id");
        if (decision.mappingId() == null
                || mappingId == null
                || !mappingId.equals(decision.mappingId())) {
            throw new ResponseStatusException(
                    HttpStatus.BAD_GATEWAY, "decision plan mapping does not match the review"
            );
        }
        TerminologyDecisionPlan.Learned learned = decision.learned();
        if (learned == null) {
            throw new ResponseStatusException(
                    HttpStatus.BAD_GATEWAY, "decision plan is missing the learned term"
            );
        }

        Map<String, Object> before = view(row);
        Map<String, Object> after = new LinkedHashMap<>();
        after.put("review_id", reviewId);
        after.put("mapping_id", decision.mappingId());
        after.put("status", decision.reviewStatus());
        after.put("mapping_decision", decision.mappingDecision());
        after.put("mapping_concept_id", decision.mappingConceptId());
        after.put("learned", learned);

        String patientId = text(row, "patient_id");
        transactionTemplate.executeWithoutResult(transactionStatus -> {
            int updated = mapper.updateReviewResolution(
                    reviewId,
                    decision.reviewStatus(),
                    decision.reviewer(),
                    decision.selectedConceptId(),
                    decision.selectedTerminologyVersion(),
                    decision.commentText()
            );
            if (updated != 1) {
                throw conflict("review was resolved by another reviewer");
            }
            mapper.updateMappingDecision(
                    decision.mappingId(),
                    decision.mappingConceptId(),
                    decision.mappingDecision()
            );
            mapper.upsertLearned(new TerminologyLearnedRow(
                    learned.rawTerm(),
                    learned.normalizedTerm(),
                    learned.matchKey(),
                    learned.termType(),
                    learned.conceptId(),
                    learned.decision(),
                    learned.terminologyVersion(),
                    learned.reviewer(),
                    learned.sourceReviewId(),
                    learned.sourceMappingId(),
                    learned.commentText()
            ));
            auditService.record(
                    actorId,
                    reviewer,
                    "TERMINOLOGY_REVIEW_RESOLVE",
                    "TERMINOLOGY_REVIEW",
                    String.valueOf(reviewId),
                    patientId,
                    null,
                    before,
                    after
            );
        });

        Map<String, Object> result = new LinkedHashMap<>(get(reviewId));
        result.put("mapping_decision", decision.mappingDecision());
        result.put("mapping_concept_id", decision.mappingConceptId());
        result.put("learned", learned);
        return result;
    }

    private Map<String, Object> requireReview(long reviewId) {
        Map<String, Object> review = mapper.selectReviewById(reviewId);
        if (review == null) {
            throw new ResponseStatusException(
                    HttpStatus.NOT_FOUND, "terminology review not found"
            );
        }
        return review;
    }

    private Map<String, Object> view(Map<String, Object> row) {
        Map<String, Object> view = new LinkedHashMap<>(row);
        Object evidence = view.remove("match_evidence");
        JsonNode parsed = parseJson(evidence);
        view.put("evidence", parsed);
        view.put(
                "candidates",
                parsed != null && parsed.path("candidates").isArray()
                        ? parsed.path("candidates")
                        : objectMapper.createArrayNode()
        );
        view.put(
                "icd11_selected",
                parsed != null && parsed.path("icd11_selected").isObject()
                        ? parsed.path("icd11_selected")
                        : objectMapper.createObjectNode()
        );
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

    private String requireStatus(String value) {
        String normalized = value == null
                ? "" : value.trim().toLowerCase(Locale.ROOT);
        if (!REVIEW_STATUSES.contains(normalized)) {
            throw new ResponseStatusException(
                    HttpStatus.BAD_REQUEST,
                    "status must be approved, corrected, or rejected"
            );
        }
        return normalized;
    }

    private String requireFilterStatus(String value) {
        String normalized = value == null
                ? "" : value.trim().toLowerCase(Locale.ROOT);
        if (!FILTER_STATUSES.contains(normalized)) {
            throw new ResponseStatusException(
                    HttpStatus.BAD_REQUEST,
                    "status must be pending, pending_confirmation, approved, "
                            + "corrected, rejected, or superseded"
            );
        }
        return normalized;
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
        return value == null || value.isBlank() ? null : value.trim();
    }

    private Long longValue(Map<String, Object> row, String key) {
        Object value = row.get(key);
        if (value == null) {
            return null;
        }
        if (value instanceof Number number) {
            return number.longValue();
        }
        try {
            return Long.parseLong(String.valueOf(value));
        } catch (NumberFormatException exception) {
            return null;
        }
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

    private ResponseStatusException conflict(String message) {
        return new ResponseStatusException(HttpStatus.CONFLICT, message);
    }
}
