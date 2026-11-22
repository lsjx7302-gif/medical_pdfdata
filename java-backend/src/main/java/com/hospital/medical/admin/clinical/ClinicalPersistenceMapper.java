package com.hospital.medical.admin.clinical;

import org.apache.ibatis.annotations.Mapper;
import org.apache.ibatis.annotations.Param;

import com.hospital.medical.admin.clinical.dto.BloodPressureRow;
import com.hospital.medical.admin.clinical.dto.ClinicalIndicatorRow;
import com.hospital.medical.admin.clinical.dto.DiagnosisFactRow;
import com.hospital.medical.admin.clinical.dto.DiagnosisInfoRow;
import com.hospital.medical.admin.clinical.dto.LabInfoRow;
import com.hospital.medical.admin.clinical.dto.MedicalEventRow;
import com.hospital.medical.admin.clinical.dto.PatientUpsertRow;
import com.hospital.medical.admin.clinical.dto.SourceDocumentRow;

/**
 * Writes the clinical tables. Statement text lives in
 * {@code mapper/clinical/ClinicalPersistenceMapper.xml}; the service keeps the
 * payload mapping and transaction boundary.
 */
@Mapper
public interface ClinicalPersistenceMapper {

    int upsertPatient(PatientUpsertRow row);

    int ensureVisit(@Param("visitId") String visitId);

    int deleteDiagnosisByVisit(@Param("visitId") String visitId);

    int deleteBloodPressureByVisit(@Param("visitId") String visitId);

    int deleteMedicalEventsByVisit(@Param("visitId") String visitId);

    int deleteSourceDocumentsByVisit(@Param("visitId") String visitId);

    int insertSourceDocument(SourceDocumentRow row);

    int insertMedicalEvent(MedicalEventRow row);

    int insertBloodPressure(BloodPressureRow row);

    int insertDiagnosisFact(DiagnosisFactRow row);

    int deleteDiagnosisInfoByPatient(@Param("patientId") String patientId);

    int deleteClinicalIndicatorsByPatient(@Param("patientId") String patientId);

    int deleteLabInfoByPatient(@Param("patientId") String patientId);

    int insertClinicalIndicator(ClinicalIndicatorRow row);

    int insertDiagnosisInfo(DiagnosisInfoRow row);

    int insertLabInfo(LabInfoRow row);
}
