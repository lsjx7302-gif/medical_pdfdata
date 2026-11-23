package com.hospital.medical.admin.manualchange;

import java.util.List;
import java.util.Map;

import org.apache.ibatis.annotations.Mapper;
import org.apache.ibatis.annotations.Param;

import com.hospital.medical.admin.manualchange.dto.ManualChangeInsert;
import com.hospital.medical.admin.manualchange.dto.ManualChangeUpdateRow;

/** SQL access for the manual_change correction layer. */
@Mapper
public interface ManualChangeMapper {

    long count(
            @Param("status") String status,
            @Param("entityType") String entityType,
            @Param("patientId") String patientId,
            @Param("visitId") String visitId
    );

    List<Map<String, Object>> selectPage(
            @Param("status") String status,
            @Param("entityType") String entityType,
            @Param("patientId") String patientId,
            @Param("visitId") String visitId,
            @Param("limit") int limit,
            @Param("offset") int offset
    );

    Map<String, Object> selectById(@Param("id") long id);

    Map<String, Object> selectActiveForEntity(
            @Param("entityType") String entityType,
            @Param("entityKey") String entityKey
    );

    int insert(ManualChangeInsert row);

    int updateFields(ManualChangeUpdateRow row);

    int retire(@Param("id") long id, @Param("updatedBy") long updatedBy);

    int reapply(@Param("id") long id, @Param("updatedBy") long updatedBy);

    List<Map<String, Object>> selectActiveForVisit(
            @Param("visitId") String visitId,
            @Param("patientId") String patientId
    );

    List<Map<String, Object>> selectActiveForFile(
            @Param("fileName") String fileName
    );

    List<Map<String, Object>> selectLearnedTerms();

    int markApplied(@Param("id") long id);

    int markOrphaned(@Param("id") long id);

    String selectFileNameForVisit(@Param("visitId") String visitId);

    String selectStructuredJsonForVisit(@Param("visitId") String visitId);
}
