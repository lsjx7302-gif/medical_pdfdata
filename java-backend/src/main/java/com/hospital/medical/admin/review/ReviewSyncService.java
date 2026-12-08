package com.hospital.medical.admin.review;

import java.sql.Timestamp;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;

import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.hospital.medical.admin.review.dto.ReviewTaskUpsertRow;

/**
 * Scans persisted clinical rows and maintains the generic review_task queue.
 * Tasks are deduplicated by entity; rule codes are aggregated on the same row.
 */
@Service
public class ReviewSyncService {

    /**
     * Qualitative/computed items have no unit by design. Asking a reviewer to
     * supply one creates a permanent backlog for values such as urine protein
     * or an anion gap that were never reported with a unit.
     */
    private static final Set<String> UNIT_NOT_REQUIRED = Set.of(
            "尿蛋白", "白细胞酯酶", "阴离子间隙"
    );

    private final ReviewSyncMapper mapper;
    private final ObjectMapper objectMapper;

    public ReviewSyncService(ReviewSyncMapper mapper, ObjectMapper objectMapper) {
        this.mapper = mapper;
        this.objectMapper = objectMapper;
    }

    @Transactional
    public SyncResult syncAll() {
        // review_task.last_seen_at is DATETIME without fractional seconds; keep
        // the cutoff on the same precision so this run's tasks are not treated
        // as stale by the auto-resolve step.
        Timestamp syncStart = new Timestamp((System.currentTimeMillis() / 1000) * 1000);
        List<TaskCandidate> candidates = new ArrayList<>();
        candidates.addAll(bloodPressureCandidates());
        candidates.addAll(diagnosisCandidates());
        candidates.addAll(labCandidates());
        candidates.addAll(eventCandidates());
        candidates.addAll(diagnosisIcdCandidates());

        for (TaskCandidate candidate : candidates) {
            upsert(candidate, syncStart);
        }

        int autoResolved = mapper.autoResolveStale(syncStart);
        int open = mapper.countOpen();
        return new SyncResult(candidates.size(), autoResolved, open);
    }

    private List<TaskCandidate> bloodPressureCandidates() {
        List<Map<String, Object>> rows = mapper.selectBloodPressureCandidates();
        List<TaskCandidate> tasks = new ArrayList<>();
        for (Map<String, Object> row : rows) {
            List<String> rules = new ArrayList<>();
            boolean high = false;
            String reviewStatus = text(row, "review_status");
            String timePrecision = text(row, "time_precision");
            // Date-only inferred BP times are accepted: the value and date are
            // both present, and the business does not require hour/minute for
            // these records. Missing dates and other review statuses still go
            // to review.
            boolean dateOnlyInferred = "推定时间".equals(reviewStatus)
                    && ("day".equals(timePrecision) || "日".equals(timePrecision))
                    && row.get("measurement_time") != null;
            if (!"已确认".equals(reviewStatus)
                    && !"人工确认".equals(reviewStatus)
                    && !dateOnlyInferred) {
                rules.add("BP_REVIEW_STATUS");
                high = true;
            }
            if (row.get("measurement_time") == null) {
                rules.add("BP_TIME_MISSING");
                high = true;
            }
            if (number(row, "confidence") < 0.75) {
                rules.add("BP_LOW_CONFIDENCE");
            }
            if (booleanValue(row, "is_duplicate")) {
                rules.add("BP_DUPLICATE");
            }
            if (rules.isEmpty()) {
                continue;
            }
            tasks.add(new TaskCandidate(
                    "BP_REVIEW",
                    "BP",
                    text(row, "bp_id"),
                    null,
                    text(row, "patient_id"),
                    text(row, "visit_id"),
                    "blood_pressure",
                    text(row, "bp_id"),
                    text(row, "bp_id"),
                    rules,
                    high ? "HIGH" : "MEDIUM",
                    "血压待复核 " + text(row, "systolic") + "/" + text(row, "diastolic"),
                    detail(row, "systolic", "diastolic", "measurement_time",
                            "measurement_type", "review_status", "time_precision",
                            "confidence", "source_text", "page_number")
            ));
        }
        return tasks;
    }

    private List<TaskCandidate> diagnosisCandidates() {
        List<Map<String, Object>> rows = mapper.selectDiagnosisCandidates();
        List<TaskCandidate> tasks = new ArrayList<>();
        for (Map<String, Object> row : rows) {
            List<String> rules = new ArrayList<>();
            boolean high = false;
            if (booleanValue(row, "is_noise")) {
                rules.add("DX_NOISE");
                high = true;
            }
            if (List.of("negated", "ruled_out", "history", "suspected")
                    .contains(text(row, "diagnosis_status"))) {
                rules.add("DX_STATUS");
            }
            if (number(row, "confidence") < 0.75) {
                rules.add("DX_LOW_CONFIDENCE");
            }
            if (booleanValue(row, "is_duplicate")) {
                rules.add("DX_DUPLICATE");
            }
            tasks.add(new TaskCandidate(
                    "DIAGNOSIS_REVIEW",
                    "DIAGNOSIS",
                    text(row, "diagnosis_id"),
                    null,
                    text(row, "patient_id"),
                    text(row, "visit_id"),
                    "diagnosis",
                    text(row, "diagnosis_id"),
                    text(row, "diagnosis_id"),
                    rules,
                    high ? "HIGH" : "MEDIUM",
                    "诊断待复核 " + text(row, "normalized_diagnosis"),
                    detail(row, "normalized_diagnosis", "diagnosis_status",
                            "diagnosis_type", "confidence", "is_noise",
                            "evidence_text", "page_number")
            ));
        }
        return tasks;
    }

    private List<TaskCandidate> labCandidates() {
        List<Map<String, Object>> rows = mapper.selectLabCandidates();
        List<TaskCandidate> tasks = new ArrayList<>();
        for (Map<String, Object> row : rows) {
            List<String> rules = new ArrayList<>();
            boolean high = false;
            if (row.get("measurement_time") == null) {
                rules.add("LAB_MISSING_TIME");
                high = true;
            }
            // A date read from an explicit OCR header label (入院/出院/申请/
            // 完成/应诊时间) is the best available time; do not ask a reviewer
            // to re-confirm it row by row.
            if (text(row, "unit").isBlank()
                    && !UNIT_NOT_REQUIRED.contains(text(row, "item_name"))) {
                rules.add("LAB_MISSING_UNIT");
            }
            if (text(row, "standard_concept_id").isBlank()) {
                rules.add("LAB_MISSING_CONCEPT");
                high = true;
            }
            if (text(row, "loinc_code").isBlank()) {
                rules.add("LAB_MISSING_LOINC");
                high = true;
            }
            if (number(row, "confidence") < 0.75) {
                rules.add("LAB_LOW_CONFIDENCE");
            }
            if (rules.isEmpty()) {
                continue;
            }
            String sourceFactId = text(row, "source_fact_id");
            String entityKey = sourceFactId.isBlank()
                    ? "LABINFO:" + text(row, "lab_id")
                    : sourceFactId;
            String fallback = String.join("|",
                    text(row, "item_name"), text(row, "value"),
                    text(row, "unit"), text(row, "measurement_time")
            );
            tasks.add(new TaskCandidate(
                    "LAB_REVIEW",
                    "LAB",
                    entityKey,
                    fallback,
                    text(row, "patient_id"),
                    text(row, "visit_id"),
                    "lab_info",
                    sourceFactId.isBlank() ? null : sourceFactId,
                    text(row, "lab_id"),
                    rules,
                    high ? "HIGH" : "MEDIUM",
                    "检验待复核 " + text(row, "item_name"),
                    detail(row, "item_name", "value", "unit", "specimen",
                            "measurement_time", "time_source", "confidence",
                            "source_text", "reference_range")
            ));
        }
        return tasks;
    }

    private List<TaskCandidate> eventCandidates() {
        List<Map<String, Object>> rows = mapper.selectEventCandidates();
        List<TaskCandidate> tasks = new ArrayList<>();
        for (Map<String, Object> row : rows) {
            tasks.add(new TaskCandidate(
                    "EVENT_REVIEW",
                    "EVENT",
                    text(row, "event_id"),
                    null,
                    text(row, "patient_id"),
                    text(row, "visit_id"),
                    "medical_event",
                    text(row, "event_id"),
                    text(row, "event_id"),
                    List.of("EVENT_LOW_CONFIDENCE"),
                    "MEDIUM",
                    "事件待复核 " + text(row, "event_title"),
                    detail(row, "event_type", "event_title", "department",
                            "doctor", "confidence", "page_start")
            ));
        }
        return tasks;
    }

    private List<TaskCandidate> diagnosisIcdCandidates() {
        List<Map<String, Object>> rows = mapper.selectDiagnosisIcdCandidates();
        List<TaskCandidate> tasks = new ArrayList<>();
        for (Map<String, Object> row : rows) {
            String patientId = text(row, "patient_id");
            tasks.add(new TaskCandidate(
                    "DIAGNOSIS_ICD11",
                    "DIAGNOSIS_ICD11",
                    "DXINFO:" + patientId,
                    null,
                    patientId,
                    null,
                    "diagnosis_info",
                    null,
                    patientId,
                    List.of("DX_ICD11_UNMATCHED"),
                    "HIGH",
                    "诊断 ICD-11 未匹配（" + text(row, "missing_count") + " 条）",
                    detail(row, "names", "missing_count")
            ));
        }
        return tasks;
    }

    private void upsert(TaskCandidate candidate, Timestamp syncStart) {
        String entityKey = truncate(candidate.entityKey(), 128);
        String fallbackKey = truncate(candidate.fallbackKey(), 128);
        String dedupeKey = truncate(candidate.entityType() + ":" + entityKey, 191);
        mapper.upsertTask(new ReviewTaskUpsertRow(
                candidate.taskType(),
                candidate.entityType(),
                entityKey,
                fallbackKey,
                candidate.patientId(),
                candidate.visitId(),
                candidate.sourceTable(),
                truncate(candidate.sourceFactId(), 128),
                truncate(candidate.sourceRowId(), 128),
                toJson(candidate.ruleCodes()),
                candidate.severity(),
                priority(candidate.severity()),
                truncate(candidate.title(), 255),
                toJson(candidate.detail()),
                dedupeKey,
                syncStart
        ));
        mapper.reopenAutoResolved(dedupeKey);
    }

    private int priority(String severity) {
        return switch (severity) {
            case "HIGH" -> 10;
            case "MEDIUM" -> 50;
            default -> 100;
        };
    }

    private Map<String, Object> detail(Map<String, Object> row, String... fields) {
        Map<String, Object> detail = new LinkedHashMap<>();
        for (String field : fields) {
            detail.put(field, row.get(field));
        }
        return detail;
    }

    private String toJson(Object value) {
        try {
            return objectMapper.writeValueAsString(value);
        } catch (JsonProcessingException exception) {
            return "[]";
        }
    }

    private String truncate(String value, int maximum) {
        if (value == null) {
            return null;
        }
        return value.length() <= maximum ? value : value.substring(0, maximum);
    }

    private String text(Map<String, Object> row, String key) {
        Object value = row.get(key);
        return value == null ? "" : String.valueOf(value);
    }

    private double number(Map<String, Object> row, String key) {
        Object value = row.get(key);
        if (value instanceof Number number) {
            return number.doubleValue();
        }
        try {
            return value == null ? 0 : Double.parseDouble(String.valueOf(value));
        } catch (NumberFormatException exception) {
            return 0;
        }
    }

    private boolean booleanValue(Map<String, Object> row, String key) {
        Object value = row.get(key);
        if (value instanceof Boolean bool) {
            return bool;
        }
        if (value instanceof Number number) {
            return number.intValue() != 0;
        }
        return value != null && "1".equals(String.valueOf(value));
    }

    public record SyncResult(int tasksSeen, int autoResolved, int openTasks) {
    }

    private record TaskCandidate(
            String taskType,
            String entityType,
            String entityKey,
            String fallbackKey,
            String patientId,
            String visitId,
            String sourceTable,
            String sourceFactId,
            String sourceRowId,
            List<String> ruleCodes,
            String severity,
            String title,
            Map<String, Object> detail
    ) {
    }
}
