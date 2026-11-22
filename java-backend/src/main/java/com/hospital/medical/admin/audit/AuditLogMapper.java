package com.hospital.medical.admin.audit;

import java.util.List;

import org.apache.ibatis.annotations.Mapper;
import org.apache.ibatis.annotations.Param;

/**
 * SQL access for the audit trail. The statements live in
 * {@code mapper/audit/AuditLogMapper.xml}; services keep only orchestration.
 */
@Mapper
public interface AuditLogMapper {

    long count(
            @Param("actorId") Long actorId,
            @Param("action") String action,
            @Param("entityType") String entityType,
            @Param("entityKey") String entityKey,
            @Param("patientId") String patientId,
            @Param("visitId") String visitId
    );

    List<AuditLogRow> selectPage(
            @Param("actorId") Long actorId,
            @Param("action") String action,
            @Param("entityType") String entityType,
            @Param("entityKey") String entityKey,
            @Param("patientId") String patientId,
            @Param("visitId") String visitId,
            @Param("limit") int limit,
            @Param("offset") int offset
    );

    int insert(
            @Param("actorId") Long actorId,
            @Param("actorName") String actorName,
            @Param("action") String action,
            @Param("entityType") String entityType,
            @Param("entityKey") String entityKey,
            @Param("patientId") String patientId,
            @Param("visitId") String visitId,
            @Param("beforeJson") String beforeJson,
            @Param("afterJson") String afterJson
    );
}
