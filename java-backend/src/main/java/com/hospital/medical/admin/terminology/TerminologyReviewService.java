package com.hospital.medical.admin.terminology;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;

import org.springframework.http.HttpStatus;
import org.springframework.jdbc.core.JdbcTemplate;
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

    private static final String REVIEW_SELECT =
            "SELECT r.review_id, r.mapping_id, r.status AS review_status, "
                    + "r.created_at, m.patient_id, m.source_field, m.raw_term, "
                    + "m.normalized_term, m.term_type, "
                    + "m.concept_id AS current_concept_id, m.confidence, "
                    + "m.decision AS mapping_decision, "
                    + "m.match_evidence, m.terminology_version "
                    + "FROM terminology_review r "
                    + "JOIN terminology_mapping m ON m.mapping_id = r.mapping_id ";

    private final JdbcTemplate jdbcTemplate;
    private final ObjectMapper objectMapper;
    private final PythonServiceClient pythonClient;
    private final AuditService auditService;
    private final TransactionTemplate transactionTemplate;

    public TerminologyReviewService(
            JdbcTemplate jdbcTemplate,
            ObjectMapper objectMapper,
            PythonServiceClient pythonClient,
            AuditService auditService,
            PlatformTransactionManager transactionManager
    ) {
        this.jdbcTemplate = jdbcTemplate;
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
        String where = effective == null
                ? "WHERE r.status IN ('pending','pending_confirmation')"
                : "WHERE r.status = ?";

        Long total = effective == null
                ? jdbcTemplate.queryForObject(
                        "SELECT COUNT(*) FROM terminology_review r " + where, Long.class
                )
                : jdbcTemplate.queryForObject(
                        "SELECT COUNT(*) FROM terminology_review r " + where,
                        Long.class,
                        effective
                );
        List<Map<String, Object>> rows = effective == null
                ? jdbcTemplate.queryForList(
                        REVIEW_SELECT + where
                                + " ORDER BY m.confidence DESC, r.created_at LIMIT ? OFFSET ?",
                        limit, offset
                )
                : jdbcTemplate.queryForList(
                        REVIEW_SELECT + where
                                + " ORDER BY m.confidence DESC, r.created_at LIMIT ? OFFSET ?",
                        effective, limit, offset
                );
        return new PageResponse<>(
                total == null ? 0 : total,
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
        result.put("by_status", grouped(
                "SELECT status, COUNT(*) FROM terminology_review GROUP BY status"
        ));
        result.put("pending", count(
                "SELECT COUNT(*) FROM terminology_review WHERE status = 'pending'"
        ));
        result.put("pending_confirmation", count(
                "SELECT COUNT(*) FROM terminology_review "
                        + "WHERE status = 'pending_confirmation'"
        ));
        result.put("pending_distinct_terms", count(
                "SELECT COUNT(DISTINCT CONCAT(m.term_type, ':', "
                        + "COALESCE(m.normalized_term, m.raw_term))) "
                        + "FROM terminology_review r "
                        + "JOIN terminology_mapping m ON m.mapping_id = r.mapping_id "
                        + "WHERE r.status IN ('pending','pending_confirmation')"
        ));
        result.put("auto_approved_distinct_terms", count(
                "SELECT COUNT(*) FROM ("
                        + "SELECT DISTINCT m.term_type, "
                        + "COALESCE(m.normalized_term, m.raw_term), "
                        + "m.terminology_version FROM terminology_mapping m "
                        + "WHERE m.decision = 'auto_approved') t"
        ));
        result.put("learned", count("SELECT COUNT(*) FROM terminology_learned"));
        return result;
    }

    /**
     * Enqueue one confirmation review per distinct auto-approved term. Existing
     * open reviews and terms already confirmed in terminology_learned are
     * skipped, so the endpoint is idempotent.
     */
    @Transactional
    public Map<String, Object> enqueueAutoApproved(long actorId, String actorName) {
        List<Map<String, Object>> rows = jdbcTemplate.queryForList(
                "SELECT m.term_type, COALESCE(m.normalized_term, m.raw_term) "
                        + "AS term_text, m.terminology_version, "
                        + "MIN(m.mapping_id) AS mapping_id "
                        + "FROM terminology_mapping m "
                        + "WHERE m.decision = 'auto_approved' "
                        + "AND NOT EXISTS ("
                        + "  SELECT 1 FROM terminology_review r "
                        + "  JOIN terminology_mapping om ON om.mapping_id = r.mapping_id "
                        + "  WHERE r.status IN ('pending','pending_confirmation') "
                        + "    AND om.term_type = m.term_type "
                        + "    AND COALESCE(om.normalized_term, om.raw_term) "
                        + "        = COALESCE(m.normalized_term, m.raw_term) "
                        + "    AND om.terminology_version = m.terminology_version"
                        + ") "
                        + "AND NOT EXISTS ("
                        + "  SELECT 1 FROM terminology_learned l "
                        + "  WHERE l.term_type = m.term_type "
                        + "    AND l.terminology_version = m.terminology_version "
                        + "    AND (l.normalized_term = COALESCE(m.normalized_term, m.raw_term) "
                        + "      OR l.raw_term = COALESCE(m.normalized_term, m.raw_term))"
                        + ") "
                        + "GROUP BY m.term_type, "
                        + "COALESCE(m.normalized_term, m.raw_term), "
                        + "m.terminology_version"
        );

        int enqueued = 0;
        for (Map<String, Object> row : rows) {
            Object mappingId = row.get("mapping_id");
            if (mappingId == null) {
                continue;
            }
            jdbcTemplate.update(
                    "INSERT INTO terminology_review (mapping_id, status) "
                            + "VALUES (?, 'pending_confirmation')",
                    mappingId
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
        return jdbcTemplate.queryForList(
                "SELECT concept_id, term_type, preferred_name, terminology_version "
                        + "FROM terminology_concept WHERE active = 1 "
                        + "AND (preferred_name LIKE ? OR concept_id LIKE ?) "
                        + "ORDER BY term_type, concept_id LIMIT ?",
                like, like, limit
        );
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
            Integer matches = jdbcTemplate.queryForObject(
                    "SELECT COUNT(*) FROM terminology_concept "
                            + "WHERE concept_id = ? AND terminology_version = ? "
                            + "AND active = 1",
                    Integer.class,
                    selectedConceptId,
                    terminologyVersion
            );
            conceptExists = matches != null && matches > 0;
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
            int updated = jdbcTemplate.update(
                    "UPDATE terminology_review SET status = ?, reviewer = ?, "
                            + "selected_concept_id = ?, selected_terminology_version = ?, "
                            + "comment_text = ?, reviewed_at = NOW() "
                            + "WHERE review_id = ? "
                            + "AND status IN ('pending','pending_confirmation')",
                    decision.reviewStatus(),
                    decision.reviewer(),
                    decision.selectedConceptId(),
                    decision.selectedTerminologyVersion(),
                    decision.commentText(),
                    reviewId
            );
            if (updated != 1) {
                throw conflict("review was resolved by another reviewer");
            }
            jdbcTemplate.update(
                    "UPDATE terminology_mapping SET concept_id = COALESCE(?, concept_id), "
                            + "decision = ? WHERE mapping_id = ?",
                    decision.mappingConceptId(),
                    decision.mappingDecision(),
                    decision.mappingId()
            );
            jdbcTemplate.update(
                    "INSERT INTO terminology_learned "
                            + "(raw_term, normalized_term, match_key, term_type, "
                            + "concept_id, decision, terminology_version, reviewer, "
                            + "source_review_id, source_mapping_id, comment_text) "
                            + "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
                            + "ON DUPLICATE KEY UPDATE raw_term = VALUES(raw_term), "
                            + "normalized_term = VALUES(normalized_term), "
                            + "concept_id = VALUES(concept_id), "
                            + "decision = VALUES(decision), "
                            + "reviewer = VALUES(reviewer), "
                            + "source_review_id = VALUES(source_review_id), "
                            + "source_mapping_id = VALUES(source_mapping_id), "
                            + "comment_text = VALUES(comment_text), "
                            + "updated_at = CURRENT_TIMESTAMP",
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
            );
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
        List<Map<String, Object>> rows = jdbcTemplate.queryForList(
                REVIEW_SELECT + "WHERE r.review_id = ?", reviewId
        );
        if (rows.isEmpty()) {
            throw new ResponseStatusException(HttpStatus.NOT_FOUND, "terminology review not found");
        }
        return rows.get(0);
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

    private ResponseStatusException conflict(String message) {
        return new ResponseStatusException(HttpStatus.CONFLICT, message);
    }
}
