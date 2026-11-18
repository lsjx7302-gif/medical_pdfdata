package com.hospital.medical.admin.clinical.query;

import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;

import com.hospital.medical.admin.common.PageResponse;

/**
 * Read-only clinical queries for the management API. Uses column-name maps so
 * the response stays aligned with the existing Chinese/DB schema and tolerates
 * the optional 0002 review columns.
 */
@Service
public class ClinicalQueryService {

    private final JdbcTemplate jdbcTemplate;
    private final int archiveRetentionDays;

    public ClinicalQueryService(
            JdbcTemplate jdbcTemplate,
            @Value("${medical.admin.archive-retention-days:7}") int archiveRetentionDays
    ) {
        this.jdbcTemplate = jdbcTemplate;
        this.archiveRetentionDays = archiveRetentionDays;
    }

    public PageResponse<Map<String, Object>> listPatients(int limit, int offset) {
        long total = count("SELECT COUNT(*) FROM patient_info");
        List<Map<String, Object>> items = jdbcTemplate.queryForList(
                "SELECT patient_id, masked_name, masked_identifier, gender, age, "
                        + "created_at, updated_at FROM patient_info "
                        + "ORDER BY created_at DESC, patient_id LIMIT ? OFFSET ?",
                limit, offset
        );
        return new PageResponse<>(total, limit, offset, items);
    }

    public boolean patientExists(String patientId) {
        Integer count = jdbcTemplate.queryForObject(
                "SELECT COUNT(*) FROM patient_info WHERE patient_id = ?",
                Integer.class,
                patientId
        );
        return count != null && count > 0;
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
        return jdbcTemplate.queryForList(
                "SELECT v.visit_id, v.created_at FROM visit v "
                        + "WHERE v.visit_id IN ("
                        + "SELECT visit_id FROM medical_event WHERE patient_id = ? "
                        + "UNION SELECT visit_id FROM blood_pressure WHERE patient_id = ? "
                        + "UNION SELECT visit_id FROM `diagnosis` WHERE patient_id = ?) "
                        + "ORDER BY v.created_at DESC, v.visit_id",
                patientId, patientId, patientId
        );
    }

    public PageResponse<Map<String, Object>> listVisits(
            int limit, int offset, String patientId
    ) {
        if (patientId == null || patientId.isBlank()) {
            long total = count("SELECT COUNT(*) FROM visit");
            List<Map<String, Object>> items = jdbcTemplate.queryForList(
                    "SELECT visit_id, created_at FROM visit "
                            + "ORDER BY created_at DESC, visit_id LIMIT ? OFFSET ?",
                    limit, offset
            );
            return new PageResponse<>(total, limit, offset, items);
        }

        String base = "SELECT v.visit_id, v.created_at FROM visit v "
                + "WHERE v.visit_id IN ("
                + "SELECT visit_id FROM medical_event WHERE patient_id = ? "
                + "UNION SELECT visit_id FROM blood_pressure WHERE patient_id = ? "
                + "UNION SELECT visit_id FROM `diagnosis` WHERE patient_id = ?)";
        Long total = jdbcTemplate.queryForObject(
                "SELECT COUNT(*) FROM (" + base + ") visits", Long.class,
                patientId, patientId, patientId
        );
        List<Map<String, Object>> items = jdbcTemplate.queryForList(
                base + " ORDER BY v.created_at DESC, v.visit_id LIMIT ? OFFSET ?",
                patientId, patientId, patientId, limit, offset
        );
        return new PageResponse<>(total == null ? 0 : total, limit, offset, items);
    }

    public boolean visitExists(String visitId) {
        Integer count = jdbcTemplate.queryForObject(
                "SELECT COUNT(*) FROM visit WHERE visit_id = ?", Integer.class, visitId
        );
        return count != null && count > 0;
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
        return jdbcTemplate.queryForList(
                "SELECT event_id, event_type, event_title, event_start_time, "
                        + "event_end_time, time_precision, department, doctor, "
                        + "page_start, page_end, source_start, source_end, confidence "
                        + "FROM medical_event WHERE visit_id = ? ORDER BY source_start",
                visitId
        );
    }

    public List<Map<String, Object>> bloodPressure(String visitId) {
        return jdbcTemplate.queryForList(
                "SELECT * FROM blood_pressure WHERE visit_id = ? "
                        + "ORDER BY measurement_time",
                visitId
        );
    }

    public List<Map<String, Object>> diagnoses(String visitId) {
        return jdbcTemplate.queryForList(
                "SELECT * FROM `diagnosis` WHERE visit_id = ? "
                        + "ORDER BY diagnosis_time",
                visitId
        );
    }

    public List<Map<String, Object>> labs(String visitId) {
        String patientId = findPatientIdForVisit(visitId);
        if (patientId == null) {
            return List.of();
        }
        // lab_info is patient-scoped (no visit_id in the baseline schema).
        return jdbcTemplate.queryForList(
                "SELECT * FROM lab_info WHERE patient_id = ? "
                        + "ORDER BY measurement_time",
                patientId
        );
    }

    public Map<String, Object> reportRowsForVisit(String visitId) {
        String patientId = findPatientIdForVisit(visitId);
        return patientId == null ? Map.of() : reportRows(patientId);
    }

    public Map<String, Object> reportRows(String patientId) {
        Map<String, Object> rows = new LinkedHashMap<>();
        rows.put("blood_pressure", jdbcTemplate.queryForList(
                "SELECT * FROM clinical_indicator WHERE patient_id = ? "
                        + "ORDER BY detection_time",
                patientId
        ));
        rows.put("diagnosis", jdbcTemplate.queryForList(
                "SELECT * FROM diagnosis_info WHERE patient_id = ? "
                        + "ORDER BY diagnosis_time",
                patientId
        ));
        rows.put("lab_result", jdbcTemplate.queryForList(
                "SELECT * FROM lab_info WHERE patient_id = ? "
                        + "ORDER BY measurement_time",
                patientId
        ));
        return rows;
    }

    public List<Map<String, Object>> sourceDocuments(String visitId) {
        return jdbcTemplate.queryForList(
                "SELECT source_document_id, file_name, pdf_path, document_type, "
                        + "raw_text_hash, created_at FROM source_document "
                        + "WHERE visit_id = ? ORDER BY source_document_id",
                visitId
        );
    }

    public Map<String, Object> archiveStatus(String visitId) {
        List<Map<String, Object>> rows = jdbcTemplate.queryForList(
                "SELECT created_at FROM medical_record WHERE visit_id = ? "
                        + "ORDER BY created_at DESC LIMIT 1",
                visitId
        );
        Map<String, Object> response = new LinkedHashMap<>();
        response.put("visit_id", visitId);
        response.put("available", !rows.isEmpty());
        response.put("created_at", rows.isEmpty() ? null : rows.get(0).get("created_at"));
        response.put("retention_days", archiveRetentionDays);
        return response;
    }

    private Map<String, Object> patientSummary(String patientId) {
        List<Map<String, Object>> rows = jdbcTemplate.queryForList(
                "SELECT patient_id, masked_name, masked_identifier, gender, age, "
                        + "created_at, updated_at FROM patient_info WHERE patient_id = ?",
                patientId
        );
        return rows.isEmpty() ? Map.of() : rows.get(0);
    }

    private String findPatientIdForVisit(String visitId) {
        String sql = "SELECT patient_id FROM `%s` WHERE visit_id = ? LIMIT 1";
        for (String table : List.of(
                "medical_event", "blood_pressure", "diagnosis", "source_document"
        )) {
            List<Map<String, Object>> rows = jdbcTemplate.queryForList(
                    String.format(sql, table), visitId
            );
            if (!rows.isEmpty()) {
                Object value = rows.get(0).get("patient_id");
                if (value != null) {
                    return String.valueOf(value);
                }
            }
        }
        return null;
    }

    private long count(String sql) {
        Long value = jdbcTemplate.queryForObject(sql, Long.class);
        return value == null ? 0 : value;
    }

    private int size(Map<String, Object> rows, String key) {
        Object value = rows.get(key);
        return value instanceof List<?> list ? list.size() : 0;
    }
}
