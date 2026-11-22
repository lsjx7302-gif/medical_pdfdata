package com.hospital.medical.admin.review;

import java.sql.Timestamp;
import java.util.List;
import java.util.Map;

import org.apache.ibatis.annotations.Mapper;
import org.apache.ibatis.annotations.Param;

import com.hospital.medical.admin.review.dto.ReviewTaskUpsertRow;

/** Clinical scan and review_task maintenance for the review sync job. */
@Mapper
public interface ReviewSyncMapper {

    List<Map<String, Object>> selectBloodPressureCandidates();

    List<Map<String, Object>> selectDiagnosisCandidates();

    List<Map<String, Object>> selectLabCandidates();

    List<Map<String, Object>> selectEventCandidates();

    List<Map<String, Object>> selectDiagnosisIcdCandidates();

    int upsertTask(ReviewTaskUpsertRow row);

    int reopenAutoResolved(@Param("dedupeKey") String dedupeKey);

    int autoResolveStale(@Param("syncStart") Timestamp syncStart);

    int countOpen();
}
