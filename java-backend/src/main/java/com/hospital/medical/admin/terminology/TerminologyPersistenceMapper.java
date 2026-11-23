package com.hospital.medical.admin.terminology;

import java.util.List;

import org.apache.ibatis.annotations.Mapper;
import org.apache.ibatis.annotations.Param;

import com.hospital.medical.admin.terminology.dto.ConceptCodeRow;
import com.hospital.medical.admin.terminology.dto.ConceptRow;
import com.hospital.medical.admin.terminology.dto.DescriptionRow;
import com.hospital.medical.admin.terminology.dto.DiagnosisCodeMappingInsert;
import com.hospital.medical.admin.terminology.dto.TerminologyMappingIcdUpdate;
import com.hospital.medical.admin.terminology.dto.TerminologyMappingInsert;
import com.hospital.medical.admin.terminology.dto.TerminologyMappingRow;
import com.hospital.medical.admin.terminology.dto.TerminologyMappingUpdate;
import com.hospital.medical.admin.terminology.dto.RuleRow;
import com.hospital.medical.admin.terminology.dto.TerminologyPendingReviewRow;

/** Write path for terminology mappings, reviews and diagnosis code mappings. */
@Mapper
public interface TerminologyPersistenceMapper {

    int upsertVersion(
            @Param("versionId") String versionId,
            @Param("systemVersionsJson") String systemVersionsJson
    );

    int deactivateConcepts(@Param("version") String version);

    int deleteConceptCodes(@Param("version") String version);

    int deleteDescriptions(@Param("version") String version);

    int deleteRules(@Param("version") String version);

    int upsertRule(RuleRow row);

    int countConcept(
            @Param("conceptId") String conceptId,
            @Param("version") String version
    );

    int upsertConcept(ConceptRow row);

    int upsertConceptCode(ConceptCodeRow row);

    int upsertDescription(DescriptionRow row);

    TerminologyMappingRow selectLatestMapping(
            @Param("patientId") String patientId,
            @Param("termType") String termType,
            @Param("normalizedTerm") String normalizedTerm,
            @Param("version") String version
    );

    int insertMapping(TerminologyMappingInsert row);

    int updateMappingResult(TerminologyMappingUpdate row);

    int updateMappingIcd(TerminologyMappingIcdUpdate row);

    int supersedePendingForMapping(
            @Param("mappingId") long mappingId,
            @Param("comment") String comment
    );

    int countOpenReviews(
            @Param("termType") String termType,
            @Param("normalizedTerm") String normalizedTerm,
            @Param("version") String version
    );

    int countLearned(
            @Param("termType") String termType,
            @Param("normalizedTerm") String normalizedTerm,
            @Param("version") String version
    );

    int insertReview(
            @Param("mappingId") long mappingId,
            @Param("status") String status
    );

    List<TerminologyPendingReviewRow> selectPendingReviews(
            @Param("patientId") String patientId
    );

    int supersedeReviews(
            @Param("ids") List<Long> ids,
            @Param("comment") String comment
    );

    int countDiagnosisCodeMapping(
            @Param("patientId") String patientId,
            @Param("normalizedTerm") String normalizedTerm,
            @Param("icdCode") String icdCode,
            @Param("releaseId") String releaseId
    );

    int insertDiagnosisCodeMapping(DiagnosisCodeMappingInsert row);
}
