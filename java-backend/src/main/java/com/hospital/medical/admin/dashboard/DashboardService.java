package com.hospital.medical.admin.dashboard;

import java.util.LinkedHashMap;
import java.util.Map;

import org.springframework.stereotype.Service;

import com.hospital.medical.admin.clinical.ClinicalQueryMapper;
import com.hospital.medical.admin.extraction.ExtractionJobMapper;
import com.hospital.medical.admin.rebuild.RebuildMapper;
import com.hospital.medical.admin.review.ReviewTaskMapper;
import com.hospital.medical.admin.terminology.TerminologyReviewMapper;

/** Read-only aggregates for the management console home page. */
@Service
public class DashboardService {

    private final ClinicalQueryMapper clinicalQueryMapper;
    private final ReviewTaskMapper reviewTaskMapper;
    private final RebuildMapper rebuildMapper;
    private final TerminologyReviewMapper terminologyReviewMapper;
    private final ExtractionJobMapper extractionJobMapper;

    public DashboardService(
            ClinicalQueryMapper clinicalQueryMapper,
            ReviewTaskMapper reviewTaskMapper,
            RebuildMapper rebuildMapper,
            TerminologyReviewMapper terminologyReviewMapper,
            ExtractionJobMapper extractionJobMapper
    ) {
        this.clinicalQueryMapper = clinicalQueryMapper;
        this.reviewTaskMapper = reviewTaskMapper;
        this.rebuildMapper = rebuildMapper;
        this.terminologyReviewMapper = terminologyReviewMapper;
        this.extractionJobMapper = extractionJobMapper;
    }

    public Map<String, Object> summary() {
        Map<String, Object> result = new LinkedHashMap<>();
        result.put("patients", clinicalQueryMapper.countPatients());
        result.put("visits", clinicalQueryMapper.countVisits());
        result.put("open_review_tasks", reviewTaskMapper.countOpen());
        result.put(
                "pending_terminology_reviews",
                terminologyReviewMapper.countByStatus("pending")
        );
        result.put(
                "pending_confirmation_terminology",
                terminologyReviewMapper.countByStatus("pending_confirmation")
        );
        result.put("failed_rebuild_jobs", rebuildMapper.countByStatus("FAILED"));
        result.put("running_rebuild_jobs", rebuildMapper.countByStatus("RUNNING"));
        result.put("recent_rebuilds", rebuildMapper.selectRecent(5));
        result.put(
                "running_extraction_jobs",
                extractionJobMapper.countByStatus("RUNNING")
        );
        result.put(
                "failed_extraction_jobs",
                extractionJobMapper.countByStatus("FAILED")
        );
        result.put("recent_extractions", extractionJobMapper.selectRecent(5));
        result.put("extraction_history_ready", true);
        return result;
    }
}
