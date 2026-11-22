package com.hospital.medical.admin.terminology;

import java.util.List;
import java.util.Map;

import org.apache.ibatis.annotations.Mapper;
import org.apache.ibatis.annotations.Param;

import com.hospital.medical.admin.terminology.dto.TerminologyLearnedRow;

/** SQL access for the terminology review queue and decision application. */
@Mapper
public interface TerminologyReviewMapper {

    long countReviews(@Param("status") String status);

    List<Map<String, Object>> selectReviews(
            @Param("status") String status,
            @Param("limit") int limit,
            @Param("offset") int offset
    );

    Map<String, Object> selectReviewById(@Param("reviewId") long reviewId);

    List<Map<String, Object>> groupByStatus();

    long countByStatus(@Param("status") String status);

    long countPendingDistinctTerms();

    long countAutoApprovedDistinctTerms();

    long countLearned();

    List<Map<String, Object>> selectAutoApprovedToEnqueue();

    int insertReview(
            @Param("mappingId") long mappingId,
            @Param("status") String status
    );

    List<Map<String, Object>> searchConcepts(
            @Param("like") String like,
            @Param("limit") int limit
    );

    int countActiveConcept(
            @Param("conceptId") String conceptId,
            @Param("version") String version
    );

    int updateReviewResolution(
            @Param("reviewId") long reviewId,
            @Param("status") String status,
            @Param("reviewer") String reviewer,
            @Param("selectedConceptId") String selectedConceptId,
            @Param("selectedTerminologyVersion") String selectedTerminologyVersion,
            @Param("comment") String comment
    );

    int updateMappingDecision(
            @Param("mappingId") long mappingId,
            @Param("conceptId") String conceptId,
            @Param("decision") String decision
    );

    int upsertLearned(TerminologyLearnedRow row);
}
