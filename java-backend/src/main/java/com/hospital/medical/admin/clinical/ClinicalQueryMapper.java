package com.hospital.medical.admin.clinical;

import java.sql.Timestamp;
import java.util.List;
import java.util.Map;

import org.apache.ibatis.annotations.Mapper;
import org.apache.ibatis.annotations.Param;

/**
 * Read-only clinical queries. SQL lives in
 * {@code mapper/clinical/ClinicalQueryMapper.xml}; results stay as
 * column-name maps so the response contract is unchanged.
 */
@Mapper
public interface ClinicalQueryMapper {

    long countPatients();

    List<Map<String, Object>> selectPatients(
            @Param("limit") int limit,
            @Param("offset") int offset
    );

    long countPatientsFiltered(@Param("q") String q);

    List<Map<String, Object>> selectPatientsFiltered(
            @Param("q") String q,
            @Param("limit") int limit,
            @Param("offset") int offset
    );

    long countPatient(@Param("patientId") String patientId);

    List<Map<String, Object>> selectPatientSummary(
            @Param("patientId") String patientId
    );

    List<Map<String, Object>> selectVisitsForPatient(
            @Param("patientId") String patientId
    );

    long countVisits();

    List<Map<String, Object>> selectVisits(
            @Param("limit") int limit,
            @Param("offset") int offset
    );

    long countVisitsForPatient(@Param("patientId") String patientId);

    List<Map<String, Object>> selectVisitsPageForPatient(
            @Param("patientId") String patientId,
            @Param("limit") int limit,
            @Param("offset") int offset
    );

    long countVisit(@Param("visitId") String visitId);

    List<Map<String, Object>> selectEvents(@Param("visitId") String visitId);

    Map<String, Object> selectEventById(@Param("eventId") String eventId);

    Map<String, Object> selectBloodPressureById(@Param("bpId") String bpId);

    Map<String, Object> selectDiagnosisById(@Param("diagnosisId") String diagnosisId);

    Map<String, Object> selectLabById(@Param("labId") long labId);

    Map<String, Object> selectLabBySourceFactId(
            @Param("sourceFactId") String sourceFactId
    );

    Map<String, Object> selectVisitSummary(@Param("visitId") String visitId);

    List<Map<String, Object>> selectBloodPressures(
            @Param("visitId") String visitId
    );

    List<Map<String, Object>> selectDiagnoses(@Param("visitId") String visitId);

    List<Map<String, Object>> selectLabs(@Param("patientId") String patientId);

    List<Map<String, Object>> selectClinicalIndicators(
            @Param("patientId") String patientId
    );

    List<Map<String, Object>> selectDiagnosisInfos(
            @Param("patientId") String patientId
    );

    List<Map<String, Object>> selectSourceDocuments(
            @Param("visitId") String visitId
    );

    Timestamp selectLatestArchiveCreatedAt(@Param("visitId") String visitId);

    String selectPatientIdForVisit(@Param("visitId") String visitId);
}
