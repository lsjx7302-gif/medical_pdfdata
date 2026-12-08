package com.hospital.medical.admin.review;

import java.util.List;
import java.util.Map;

import org.apache.ibatis.annotations.Mapper;
import org.apache.ibatis.annotations.Param;

/** SQL access for review-task queries and human actions. */
@Mapper
public interface ReviewTaskMapper {

    long count(
            @Param("status") String status,
            @Param("taskType") String taskType,
            @Param("patientId") String patientId,
            @Param("visitId") String visitId
    );

    List<Map<String, Object>> selectPage(
            @Param("status") String status,
            @Param("taskType") String taskType,
            @Param("patientId") String patientId,
            @Param("visitId") String visitId,
            @Param("limit") int limit,
            @Param("offset") int offset
    );

    Map<String, Object> selectById(@Param("id") long id);

    long countAll();

    long countOpen();

    long countClosed();

    List<Map<String, Object>> groupByStatus();

    List<Map<String, Object>> groupByType();

    List<Map<String, Object>> groupBySeverity();

    List<Map<String, Object>> groupActiveByType();

    List<Map<String, Object>> groupActiveBySeverity();

    int claim(@Param("id") long id, @Param("actorId") long actorId);

    int resolve(
            @Param("id") long id,
            @Param("resolution") String resolution,
            @Param("comment") String comment
    );

    int dismiss(@Param("id") long id, @Param("comment") String comment);

    int reopen(@Param("id") long id, @Param("comment") String comment);

    int insertAction(
            @Param("taskId") long taskId,
            @Param("action") String action,
            @Param("actorId") long actorId,
            @Param("comment") String comment,
            @Param("payloadJson") String payloadJson
    );
}
