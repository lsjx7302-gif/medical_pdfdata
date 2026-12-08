package com.hospital.medical.admin.clinical;

import java.util.List;
import java.util.Map;

import org.apache.ibatis.annotations.Mapper;
import org.apache.ibatis.annotations.Param;

/** SQL access for the medical_record archive. */
@Mapper
public interface ArchiveMapper {

    int deleteByVisitId(@Param("visitId") String visitId);

    int deleteOlderThanDays(@Param("retentionDays") int retentionDays);

    int insertArchive(
            @Param("visitId") String visitId,
            @Param("rawText") String rawText,
            @Param("structuredJson") String structuredJson,
            @Param("version") int version
    );

    List<String> selectLatestStructuredJson(@Param("visitId") String visitId);

    List<Map<String, Object>> selectLatestArchive(
            @Param("visitId") String visitId
    );
}
