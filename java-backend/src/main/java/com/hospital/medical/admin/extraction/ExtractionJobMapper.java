package com.hospital.medical.admin.extraction;

import java.util.List;
import java.util.Map;

import org.apache.ibatis.annotations.Mapper;
import org.apache.ibatis.annotations.Param;

/** SQL access for the extraction_job history table (BE-10). */
@Mapper
public interface ExtractionJobMapper {

    int insertJob(
            @Param("jobId") String jobId,
            @Param("fileName") String fileName,
            @Param("fileSize") long fileSize,
            @Param("contentType") String contentType,
            @Param("mode") String mode,
            @Param("bpLlm") Boolean bpLlm,
            @Param("requestedBy") long requestedBy,
            @Param("requestedByName") String requestedByName
    );

    int markSucceeded(
            @Param("jobId") String jobId,
            @Param("patientId") String patientId,
            @Param("visitId") String visitId,
            @Param("summaryJson") String summaryJson
    );

    int markFailed(
            @Param("jobId") String jobId,
            @Param("errorMessage") String errorMessage
    );

    Map<String, Object> selectJob(@Param("jobId") String jobId);

    long countJobs(
            @Param("status") String status,
            @Param("patientId") String patientId,
            @Param("visitId") String visitId,
            @Param("q") String q
    );

    List<Map<String, Object>> selectJobs(
            @Param("status") String status,
            @Param("patientId") String patientId,
            @Param("visitId") String visitId,
            @Param("q") String q,
            @Param("limit") int limit,
            @Param("offset") int offset
    );

    long countByStatus(@Param("status") String status);

    List<Map<String, Object>> selectRecent(@Param("limit") int limit);
}
