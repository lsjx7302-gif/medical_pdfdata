package com.hospital.medical.admin.rebuild;

import java.util.List;
import java.util.Map;

import org.apache.ibatis.annotations.Mapper;
import org.apache.ibatis.annotations.Param;

/** SQL access for rebuild_job, its archive source and patient resolution. */
@Mapper
public interface RebuildMapper {

    Map<String, Object> selectJob(@Param("jobId") String jobId);

    long countByStatus(@Param("status") String status);

    List<Map<String, Object>> selectRecent(@Param("limit") int limit);

    Map<String, Object> selectLatestArchive(@Param("visitId") String visitId);

    String selectPatientIdForVisit(@Param("visitId") String visitId);

    int insertJob(
            @Param("jobId") String jobId,
            @Param("visitId") String visitId,
            @Param("actorId") long actorId,
            @Param("source") String source
    );

    int updateJobSuccess(
            @Param("jobId") String jobId,
            @Param("overlayRevision") int overlayRevision,
            @Param("appliedCount") int appliedCount,
            @Param("orphanCount") int orphanCount,
            @Param("resultJson") String resultJson
    );

    int failJob(
            @Param("jobId") String jobId,
            @Param("errorCode") String errorCode,
            @Param("message") String message
    );
}
