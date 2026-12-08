package com.hospital.medical.admin.review;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.Mockito.times;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

import java.util.HashMap;
import java.util.List;
import java.util.Map;

import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mockito.ArgumentCaptor;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.hospital.medical.admin.review.dto.ReviewTaskUpsertRow;

@ExtendWith(MockitoExtension.class)
class ReviewSyncServiceTests {

    @Mock
    private ReviewSyncMapper mapper;

    private final ObjectMapper objectMapper = new ObjectMapper();
    private ReviewSyncService service;

    @BeforeEach
    void setUp() {
        service = new ReviewSyncService(mapper, objectMapper);
        when(mapper.selectBloodPressureCandidates()).thenReturn(List.of());
        when(mapper.selectDiagnosisCandidates()).thenReturn(List.of());
        when(mapper.selectEventCandidates()).thenReturn(List.of());
        when(mapper.selectDiagnosisIcdCandidates()).thenReturn(List.of());
        when(mapper.reopenAutoResolved(anyString())).thenReturn(0);
        when(mapper.autoResolveStale(any())).thenReturn(0);
        when(mapper.countOpen()).thenReturn(0);
    }

    @Test
    void labReviewSkipsInferredTimesAndQualitativeUnits() {
        when(mapper.selectLabCandidates()).thenReturn(List.of(
                // Explicit OCR header date: already the best available time.
                lab(1, "血糖", "mmol/L", "医疗事件抬头日期（推定）",
                        "2026-05-20 10:00:00"),
                // Qualitative/computed items have no unit by design.
                lab(2, "尿蛋白", "", "检验附近日期", "2026-05-20 10:00:00"),
                lab(3, "阴离子间隙", "", "检验附近日期", "2026-05-20 10:00:00"),
                // A quantitative item with no unit still needs review.
                lab(4, "血糖", "", "检验附近日期", "2026-05-20 10:00:00"),
                // Missing time remains a HIGH task.
                lab(5, "血糖", "mmol/L", "", null)
        ));

        ReviewSyncService.SyncResult result = service.syncAll();

        assertEquals(2, result.tasksSeen());
        ArgumentCaptor<ReviewTaskUpsertRow> captor =
                ArgumentCaptor.forClass(ReviewTaskUpsertRow.class);
        verify(mapper, times(2)).upsertTask(captor.capture());
        List<ReviewTaskUpsertRow> tasks = captor.getAllValues();

        assertTrue(tasks.stream().anyMatch(row ->
                "LABINFO:4".equals(row.entityKey())
                        && row.ruleCodesJson().contains("LAB_MISSING_UNIT")
                        && "MEDIUM".equals(row.severity())
        ));
        assertTrue(tasks.stream().anyMatch(row ->
                "LABINFO:5".equals(row.entityKey())
                        && row.ruleCodesJson().contains("LAB_MISSING_TIME")
                        && "HIGH".equals(row.severity())
        ));
        assertTrue(tasks.stream().noneMatch(row ->
                row.ruleCodesJson().contains("LAB_ESTIMATED_TIME")
        ));
    }

    @Test
    void dateOnlyInferredBpIsAcceptedButMissingDateIsNot() {
        when(mapper.selectBloodPressureCandidates()).thenReturn(List.of(
                bp(1, "推定时间", "day", "2026-05-01 00:00:00", 0.9, false),
                bp(2, "推定时间", "day", null, 0.9, false),
                bp(3, "时间待确认", "day", "2026-05-01 00:00:00", 0.9, false)
        ));

        ReviewSyncService.SyncResult result = service.syncAll();

        assertEquals(2, result.tasksSeen());
        ArgumentCaptor<ReviewTaskUpsertRow> captor =
                ArgumentCaptor.forClass(ReviewTaskUpsertRow.class);
        verify(mapper, times(2)).upsertTask(captor.capture());
        List<ReviewTaskUpsertRow> tasks = captor.getAllValues();

        assertTrue(tasks.stream().anyMatch(row ->
                "BP-2".equals(row.entityKey())
                        && row.ruleCodesJson().contains("BP_TIME_MISSING")
                        && "HIGH".equals(row.severity())
        ));
        assertTrue(tasks.stream().anyMatch(row ->
                "BP-3".equals(row.entityKey())
                        && row.ruleCodesJson().contains("BP_REVIEW_STATUS")
        ));
        assertTrue(tasks.stream().noneMatch(row ->
                "BP-1".equals(row.entityKey())
        ));
    }

    private Map<String, Object> bp(
            long id, String reviewStatus, String precision,
            String measurementTime, double confidence, boolean duplicate
    ) {
        Map<String, Object> row = new HashMap<>();
        row.put("bp_id", "BP-" + id);
        row.put("patient_id", "P-1");
        row.put("visit_id", "V-1");
        row.put("systolic", "120");
        row.put("diastolic", "80");
        row.put("review_status", reviewStatus);
        row.put("time_precision", precision);
        if (measurementTime != null) {
            row.put("measurement_time", measurementTime);
        }
        row.put("confidence", confidence);
        row.put("is_duplicate", duplicate);
        row.put("source_text", "120/80");
        return row;
    }

    private Map<String, Object> lab(
            long id, String itemName, String unit, String timeSource,
            String measurementTime
    ) {
        Map<String, Object> row = new HashMap<>();
        row.put("lab_id", id);
        row.put("patient_id", "P-1");
        row.put("visit_id", "V-1");
        row.put("item_name", itemName);
        row.put("value", "1.0");
        row.put("unit", unit);
        row.put("time_source", timeSource);
        if (measurementTime != null) {
            row.put("measurement_time", measurementTime);
        }
        row.put("standard_concept_id", "C-1");
        row.put("loinc_code", "L-1");
        row.put("confidence", 0.9);
        row.put("source_fact_id", "");
        return row;
    }
}
