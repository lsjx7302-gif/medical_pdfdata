package com.hospital.medical.admin.clinical;

import java.sql.Timestamp;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;

import com.hospital.medical.admin.common.PageResponse;

/**
 * Read-only clinical queries for the management API. Uses column-name maps so
 * the response stays aligned with the existing Chinese/DB schema and tolerates
 * the optional 0002 review columns.
 */
@Service
public class ClinicalQueryService {

    private final ClinicalQueryMapper mapper;
    private final int archiveRetentionDays;

    public ClinicalQueryService(
            ClinicalQueryMapper mapper,
            @Value("${medical.admin.archive-retention-days:7}") int archiveRetentionDays
    ) {
        this.mapper = mapper;
        this.archiveRetentionDays = archiveRetentionDays;
    }

    /**
     * Patient list search by masked name, masked hospital number or internal
     * patient id. Blank keywords fall back to the unfiltered list.
     */
    public PageResponse<Map<String, Object>> listPatients(
            int limit, int offset, String q
    ) {
        String keyword = q == null || q.isBlank() ? null : q.trim();
        long total = keyword == null
                ? mapper.countPatients()
                : mapper.countPatientsFiltered(keyword);
        List<Map<String, Object>> items = keyword == null
                ? mapper.selectPatients(limit, offset)
                : mapper.selectPatientsFiltered(keyword, limit, offset);
        return new PageResponse<>(total, limit, offset, items);
    }

    public boolean patientExists(String patientId) {
        return mapper.countPatient(patientId) > 0;
    }

    public Map<String, Object> patientDetail(String patientId) {
        Map<String, Object> patient = patientSummary(patientId);
        if (patient.isEmpty()) {
            return null;
        }
        List<Map<String, Object>> visits = listVisitsForPatient(patientId);
        Map<String, Object> reportRows = reportRows(patientId);
        Map<String, Object> response = new LinkedHashMap<>();
        response.put("patient_id", patientId);
        response.put("patient", patient);
        response.put("visits", visits);
        response.put("report_rows", reportRows);
        response.put("counts", Map.of(
                "visits", visits.size(),
                "blood_pressure", size(reportRows, "blood_pressure"),
                "diagnosis", size(reportRows, "diagnosis"),
                "lab_result", size(reportRows, "lab_result")
        ));
        return response;
    }

    public List<Map<String, Object>> listVisitsForPatient(String patientId) {
        return mapper.selectVisitsForPatient(patientId);
    }

    public PageResponse<Map<String, Object>> listVisits(
            int limit, int offset, String patientId
    ) {
        if (patientId == null || patientId.isBlank()) {
            long total = mapper.countVisits();
            List<Map<String, Object>> items = mapper.selectVisits(limit, offset);
            return new PageResponse<>(total, limit, offset, items);
        }

        long total = mapper.countVisitsForPatient(patientId);
        List<Map<String, Object>> items = mapper.selectVisitsPageForPatient(
                patientId, limit, offset
        );
        return new PageResponse<>(total, limit, offset, items);
    }

    public boolean visitExists(String visitId) {
        return mapper.countVisit(visitId) > 0;
    }

    public Map<String, Object> visitDetail(String visitId) {
        if (!visitExists(visitId)) {
            return null;
        }
        String patientId = findPatientIdForVisit(visitId);
        List<Map<String, Object>> events = events(visitId);
        List<Map<String, Object>> bloodPressure = bloodPressure(visitId);
        List<Map<String, Object>> diagnosis = diagnoses(visitId);
        Map<String, Object> reportRows = patientId == null
                ? Map.of() : reportRows(patientId);
        Map<String, Object> response = new LinkedHashMap<>();
        response.put("visit_id", visitId);
        response.put("patient", patientId == null ? Map.of() : patientSummary(patientId));
        response.put("events", events);
        response.put("blood_pressure", bloodPressure);
        response.put("diagnosis", diagnosis);
        response.put("report_rows", reportRows);
        response.put("counts", Map.of(
                "events", events.size(),
                "blood_pressure", bloodPressure.size(),
                "diagnosis", diagnosis.size(),
                "lab_result", size(reportRows, "lab_result")
        ));
        return response;
    }

    public List<Map<String, Object>> events(String visitId) {
        return mapper.selectEvents(visitId);
    }

    public List<Map<String, Object>> bloodPressure(String visitId) {
        return mapper.selectBloodPressures(visitId);
    }

    public List<Map<String, Object>> diagnoses(String visitId) {
        return mapper.selectDiagnoses(visitId);
    }

    public List<Map<String, Object>> labs(String visitId) {
        String patientId = findPatientIdForVisit(visitId);
        if (patientId == null) {
            return List.of();
        }
        // lab_info is patient-scoped (no visit_id in the baseline schema).
        return mapper.selectLabs(patientId);
    }

    public Map<String, Object> reportRowsForVisit(String visitId) {
        String patientId = findPatientIdForVisit(visitId);
        return patientId == null ? Map.of() : reportRows(patientId);
    }

    public Map<String, Object> reportRows(String patientId) {
        Map<String, Object> rows = new LinkedHashMap<>();
        rows.put("blood_pressure", mapper.selectClinicalIndicators(patientId));
        rows.put("diagnosis", mapper.selectDiagnosisInfos(patientId));
        rows.put("lab_result", mapper.selectLabs(patientId));
        return rows;
    }

    public List<Map<String, Object>> sourceDocuments(String visitId) {
        return mapper.selectSourceDocuments(visitId);
    }

    public Map<String, Object> archiveStatus(String visitId) {
        Timestamp createdAt = mapper.selectLatestArchiveCreatedAt(visitId);
        Map<String, Object> response = new LinkedHashMap<>();
        response.put("visit_id", visitId);
        response.put("available", createdAt != null);
        response.put("created_at", createdAt);
        response.put("retention_days", archiveRetentionDays);
        return response;
    }

    private Map<String, Object> patientSummary(String patientId) {
        List<Map<String, Object>> rows = mapper.selectPatientSummary(patientId);
        return rows.isEmpty() ? Map.of() : rows.get(0);
    }

    private String findPatientIdForVisit(String visitId) {
        return mapper.selectPatientIdForVisit(visitId);
    }

    private int size(Map<String, Object> rows, String key) {
        Object value = rows.get(key);
        return value instanceof List<?> list ? list.size() : 0;
    }
}
