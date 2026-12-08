package com.hospital.medical.admin.dashboard;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;

import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

import org.junit.jupiter.api.Test;

import com.hospital.medical.admin.clinical.ClinicalQueryMapper;
import com.hospital.medical.admin.extraction.ExtractionJobMapper;
import com.hospital.medical.admin.rebuild.RebuildMapper;
import com.hospital.medical.admin.review.ReviewTaskMapper;
import com.hospital.medical.admin.terminology.TerminologyReviewMapper;

class DashboardServiceTests {

    private final ClinicalQueryMapper clinicalQueryMapper =
            mock(ClinicalQueryMapper.class);
    private final ReviewTaskMapper reviewTaskMapper = mock(ReviewTaskMapper.class);
    private final RebuildMapper rebuildMapper = mock(RebuildMapper.class);
    private final TerminologyReviewMapper terminologyReviewMapper =
            mock(TerminologyReviewMapper.class);
    private final ExtractionJobMapper extractionJobMapper =
            mock(ExtractionJobMapper.class);

    private final DashboardService service = new DashboardService(
            clinicalQueryMapper,
            reviewTaskMapper,
            rebuildMapper,
            terminologyReviewMapper,
            extractionJobMapper
    );

    @Test
    void aggregatesManagementCounts() {
        when(clinicalQueryMapper.countPatients()).thenReturn(10L);
        when(clinicalQueryMapper.countVisits()).thenReturn(10L);
        when(reviewTaskMapper.countOpen()).thenReturn(3L);
        when(terminologyReviewMapper.countByStatus("pending")).thenReturn(1L);
        when(terminologyReviewMapper.countByStatus("pending_confirmation"))
                .thenReturn(2L);
        when(rebuildMapper.countByStatus("FAILED")).thenReturn(1L);
        when(rebuildMapper.countByStatus("RUNNING")).thenReturn(0L);
        when(rebuildMapper.selectRecent(5)).thenReturn(List.of(
                row("id", "job-1", "status", "SUCCESS")
        ));
        when(extractionJobMapper.countByStatus("RUNNING")).thenReturn(1L);
        when(extractionJobMapper.countByStatus("FAILED")).thenReturn(2L);
        when(extractionJobMapper.selectRecent(5)).thenReturn(List.of(
                row("id", "extract-1", "status", "SUCCEEDED")
        ));

        Map<String, Object> summary = service.summary();

        assertEquals(10L, summary.get("patients"));
        assertEquals(10L, summary.get("visits"));
        assertEquals(3L, summary.get("open_review_tasks"));
        assertEquals(1L, summary.get("pending_terminology_reviews"));
        assertEquals(2L, summary.get("pending_confirmation_terminology"));
        assertEquals(1L, summary.get("failed_rebuild_jobs"));
        assertEquals(0L, summary.get("running_rebuild_jobs"));
        assertEquals(1, ((List<?>) summary.get("recent_rebuilds")).size());
        assertEquals(1L, summary.get("running_extraction_jobs"));
        assertEquals(2L, summary.get("failed_extraction_jobs"));
        assertEquals(1, ((List<?>) summary.get("recent_extractions")).size());
        assertEquals(true, summary.get("extraction_history_ready"));
    }

    private Map<String, Object> row(Object... values) {
        Map<String, Object> row = new LinkedHashMap<>();
        for (int index = 0; index < values.length; index += 2) {
            row.put(String.valueOf(values[index]), values[index + 1]);
        }
        return row;
    }
}
