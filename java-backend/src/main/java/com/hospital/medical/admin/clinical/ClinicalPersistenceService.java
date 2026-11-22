package com.hospital.medical.admin.clinical;

import java.math.BigDecimal;
import java.sql.Timestamp;
import java.time.LocalDate;
import java.time.LocalDateTime;
import java.time.format.DateTimeFormatter;
import java.time.format.DateTimeParseException;
import java.util.List;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.hospital.medical.admin.integration.python.dto.ExtractionPayload;
import com.hospital.medical.admin.terminology.TerminologyPersistenceService;

/**
 * Writes one extraction payload into the clinical tables. This mirrors the
 * Python fact/report repository semantics: facts are replaced per visit,
 * report projections are replaced per patient.
 */
@Service
public class ClinicalPersistenceService {

    private static final Pattern NUMBER = Pattern.compile("\\d{2,3}");

    private final JdbcTemplate jdbcTemplate;
    private final ObjectMapper objectMapper;
    private final TerminologyPersistenceService terminologyPersistence;
    private final ArchivePersistenceService archivePersistence;

    public ClinicalPersistenceService(
            JdbcTemplate jdbcTemplate,
            ObjectMapper objectMapper,
            TerminologyPersistenceService terminologyPersistence,
            ArchivePersistenceService archivePersistence
    ) {
        this.jdbcTemplate = jdbcTemplate;
        this.objectMapper = objectMapper;
        this.terminologyPersistence = terminologyPersistence;
        this.archivePersistence = archivePersistence;
    }

    @Transactional
    public void persist(ExtractionPayload payload) {
        if (payload == null || !"success".equals(payload.status())) {
            throw new IllegalArgumentException("only successful extraction payloads can be persisted");
        }

        JsonNode raw = payload.raw() == null ? objectMapper.createObjectNode() : payload.raw();
        JsonNode patient = payload.patient() == null
                ? objectMapper.createObjectNode() : payload.patient();
        JsonNode reportRows = payload.reportRows() == null
                ? objectMapper.createObjectNode() : payload.reportRows();

        String patientId = firstNonBlank(
                payload.patientId(),
                text(raw, "patient_internal_id"),
                text(patient, "patient_id")
        );
        String visitId = firstNonBlank(
                payload.visitId(),
                text(raw, "visit_internal_id")
        );
        if (patientId.isBlank() || visitId.isBlank()) {
            throw new IllegalArgumentException("payload is missing patient_id or visit_id");
        }

        upsertPatient(patientId, patient, raw);
        ensureVisit(visitId);
        replaceFacts(patientId, visitId, raw);
        replaceReportRows(patientId, visitId, reportRows);
        terminologyPersistence.persist(patientId, payload.terminologyTerms());
        archivePersistence.save(visitId, payload);
    }

    private void upsertPatient(String patientId, JsonNode patient, JsonNode raw) {
        jdbcTemplate.update(
                "INSERT INTO patient_info "
                        + "(patient_id, gender, age, masked_name, masked_identifier) "
                        + "VALUES (?, ?, ?, ?, ?) "
                        + "ON DUPLICATE KEY UPDATE gender=VALUES(gender), age=VALUES(age), "
                        + "masked_name=VALUES(masked_name), "
                        + "masked_identifier=VALUES(masked_identifier)",
                patientId,
                firstNonBlank(text(patient, "gender"), text(raw, "gender")),
                firstNonBlank(text(patient, "age"), text(raw, "age")),
                firstNonBlank(
                        text(patient, "masked_name"),
                        text(raw, "masked_name"),
                        text(raw, "name")
                ),
                text(patient, "masked_identifier")
        );
    }

    private void ensureVisit(String visitId) {
        jdbcTemplate.update(
                "INSERT INTO visit (visit_id) VALUES (?) "
                        + "ON DUPLICATE KEY UPDATE visit_id=VALUES(visit_id)",
                visitId
        );
    }

    private void replaceFacts(String patientId, String visitId, JsonNode raw) {
        jdbcTemplate.update("DELETE FROM diagnosis WHERE visit_id = ?", visitId);
        jdbcTemplate.update("DELETE FROM blood_pressure WHERE visit_id = ?", visitId);
        jdbcTemplate.update("DELETE FROM medical_event WHERE visit_id = ?", visitId);
        jdbcTemplate.update("DELETE FROM source_document WHERE visit_id = ?", visitId);

        insertSourceDocuments(patientId, visitId, raw);
        insertMedicalEvents(patientId, visitId, raw);
        insertBloodPressures(patientId, visitId, raw);
        insertDiagnosisFacts(patientId, visitId, raw);
    }

    private void insertSourceDocuments(String patientId, String visitId, JsonNode raw) {
        List<JsonNode> documents = items(raw, "source_documents");
        if (documents.isEmpty()) {
            jdbcTemplate.update(
                    "INSERT INTO source_document "
                            + "(source_document_id, patient_id, visit_id, file_name, pdf_path, "
                            + "document_type, raw_text_hash) "
                            + "VALUES (?, ?, ?, ?, ?, ?, ?) "
                            + "ON DUPLICATE KEY UPDATE patient_id=VALUES(patient_id), "
                            + "visit_id=VALUES(visit_id), file_name=VALUES(file_name), "
                            + "pdf_path=VALUES(pdf_path), document_type=VALUES(document_type), "
                            + "raw_text_hash=VALUES(raw_text_hash)",
                    "SRC-" + visitId, patientId, visitId, "", "", "pdf", ""
            );
            return;
        }
        for (JsonNode document : documents) {
            jdbcTemplate.update(
                    "INSERT INTO source_document "
                            + "(source_document_id, patient_id, visit_id, file_name, pdf_path, "
                            + "document_type, raw_text_hash) "
                            + "VALUES (?, ?, ?, ?, ?, ?, ?) "
                            + "ON DUPLICATE KEY UPDATE patient_id=VALUES(patient_id), "
                            + "visit_id=VALUES(visit_id), file_name=VALUES(file_name), "
                            + "pdf_path=VALUES(pdf_path), document_type=VALUES(document_type), "
                            + "raw_text_hash=VALUES(raw_text_hash)",
                    text(document, "source_document_id"),
                    patientId,
                    visitId,
                    text(document, "file_name"),
                    text(document, "pdf_path"),
                    textOrDefault(document, "document_type", "pdf"),
                    text(document, "raw_text_hash")
            );
        }
    }

    private void insertMedicalEvents(String patientId, String visitId, JsonNode raw) {
        for (JsonNode event : items(raw, "medical_events")) {
            jdbcTemplate.update(
                    "INSERT INTO medical_event "
                            + "(event_id, patient_id, visit_id, event_type, event_title, "
                            + "event_start_time, event_end_time, time_precision, department, "
                            + "doctor, page_start, page_end, source_document_id, source_start, "
                            + "source_end, raw_text, confidence) "
                            + "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
                            + "ON DUPLICATE KEY UPDATE patient_id=VALUES(patient_id), "
                            + "visit_id=VALUES(visit_id), event_type=VALUES(event_type), "
                            + "event_title=VALUES(event_title), "
                            + "event_start_time=VALUES(event_start_time), "
                            + "event_end_time=VALUES(event_end_time), "
                            + "time_precision=VALUES(time_precision), "
                            + "department=VALUES(department), doctor=VALUES(doctor), "
                            + "page_start=VALUES(page_start), page_end=VALUES(page_end), "
                            + "source_document_id=VALUES(source_document_id), "
                            + "source_start=VALUES(source_start), source_end=VALUES(source_end), "
                            + "raw_text=VALUES(raw_text), confidence=VALUES(confidence)",
                    text(event, "event_id"),
                    patientId,
                    visitId,
                    text(event, "event_type"),
                    text(event, "event_title"),
                    timestamp(event, "event_start_time"),
                    timestamp(event, "event_end_time"),
                    text(event, "time_precision"),
                    text(event, "department"),
                    pythonGet(event, "doctor", ""),
                    nullableInt(event, "page_start"),
                    nullableInt(event, "page_end"),
                    nullableText(event, "source_document_id"),
                    nullableInt(event, "source_start"),
                    nullableInt(event, "source_end"),
                    text(event, "raw_text"),
                    decimal(event, "confidence")
            );
        }
    }

    private void insertBloodPressures(String patientId, String visitId, JsonNode raw) {
        for (JsonNode bp : items(raw, "blood_pressures")) {
            jdbcTemplate.update(
                    "INSERT INTO blood_pressure "
                            + "(bp_id, patient_id, visit_id, event_id, systolic, diastolic, unit, "
                            + "measurement_time, measurement_time_text, time_precision, record_time, "
                            + "record_time_text, time_source, time_confidence, event_type, department, "
                            + "source_document, page_number, source_text, confidence, "
                            + "duplicate_group_id, is_duplicate, measurement_type, review_status, "
                            + "original_measurement_time, original_value, original_time_source, "
                            + "original_time_precision, original_measurement_type, "
                            + "original_event_type, original_review_status, correction_source, "
                            + "is_manually_corrected, manual_change_id, is_suppressed) "
                            + "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, "
                            + "?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
                            + "ON DUPLICATE KEY UPDATE patient_id=VALUES(patient_id), "
                            + "visit_id=VALUES(visit_id), event_id=VALUES(event_id), "
                            + "systolic=VALUES(systolic), diastolic=VALUES(diastolic), "
                            + "unit=VALUES(unit), measurement_time=VALUES(measurement_time), "
                            + "measurement_time_text=VALUES(measurement_time_text), "
                            + "record_time=VALUES(record_time), record_time_text=VALUES(record_time_text), "
                            + "time_precision=VALUES(time_precision), time_source=VALUES(time_source), "
                            + "time_confidence=VALUES(time_confidence), event_type=VALUES(event_type), "
                            + "department=VALUES(department), source_document=VALUES(source_document), "
                            + "page_number=VALUES(page_number), source_text=VALUES(source_text), "
                            + "confidence=VALUES(confidence), "
                            + "duplicate_group_id=VALUES(duplicate_group_id), "
                            + "is_duplicate=VALUES(is_duplicate), "
                            + "measurement_type=VALUES(measurement_type), "
                            + "review_status=VALUES(review_status), "
                            + "original_measurement_time=VALUES(original_measurement_time), "
                            + "original_value=VALUES(original_value), "
                            + "original_time_source=VALUES(original_time_source), "
                            + "original_time_precision=VALUES(original_time_precision), "
                            + "original_measurement_type=VALUES(original_measurement_type), "
                            + "original_event_type=VALUES(original_event_type), "
                            + "original_review_status=VALUES(original_review_status), "
                            + "correction_source=VALUES(correction_source), "
                            + "is_manually_corrected=VALUES(is_manually_corrected), "
                            + "manual_change_id=VALUES(manual_change_id), "
                            + "is_suppressed=VALUES(is_suppressed)",
                    text(bp, "bp_id"),
                    patientId,
                    visitId,
                    nullableText(bp, "event_id"),
                    text(bp, "systolic"),
                    text(bp, "diastolic"),
                    textOrDefault(bp, "unit", "mmHg"),
                    timestamp(bp, "measurement_time"),
                    text(bp, "measurement_time"),
                    text(bp, "time_precision"),
                    timestamp(bp, "record_time"),
                    text(bp, "record_time"),
                    text(bp, "time_source"),
                    decimal(bp, "time_confidence"),
                    text(bp, "event_type"),
                    text(bp, "department"),
                    text(bp, "source_document_id"),
                    nullableInt(bp, "page_number"),
                    text(bp, "source_text"),
                    decimal(bp, "confidence"),
                    text(bp, "duplicate_group_id"),
                    boolValue(bp, "is_duplicate") ? 1 : 0,
                    text(bp, "measurement_type"),
                    text(bp, "review_status"),
                    timestamp(bp, "original_measurement_time"),
                    text(bp, "original_value"),
                    text(bp, "original_time_source"),
                    text(bp, "original_time_precision"),
                    text(bp, "original_measurement_type"),
                    text(bp, "original_event_type"),
                    text(bp, "original_review_status"),
                    text(bp, "correction_source"),
                    intValue(bp, "is_manually_corrected", 0),
                    nullableLong(bp, "manual_change_id"),
                    suppressed(bp)
            );
        }
    }

    private void insertDiagnosisFacts(String patientId, String visitId, JsonNode raw) {
        for (JsonNode diagnosis : items(raw, "diagnosis_facts")) {
            jdbcTemplate.update(
                    "INSERT INTO `diagnosis` "
                            + "(diagnosis_id, patient_id, visit_id, event_id, raw_diagnosis, "
                            + "normalized_diagnosis, diagnosis_code, diagnosis_status, "
                            + "diagnosis_type, diagnosis_time, diagnosis_time_text, time_precision, "
                            + "department, event_type, evidence_text, page_number, time_source, "
                            + "confidence, duplicate_group_id, is_duplicate, is_noise, "
                            + "manual_change_id, is_suppressed, review_status) "
                            + "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, "
                            + "?, ?, ?) "
                            + "ON DUPLICATE KEY UPDATE patient_id=VALUES(patient_id), "
                            + "visit_id=VALUES(visit_id), event_id=VALUES(event_id), "
                            + "raw_diagnosis=VALUES(raw_diagnosis), "
                            + "normalized_diagnosis=VALUES(normalized_diagnosis), "
                            + "diagnosis_code=VALUES(diagnosis_code), "
                            + "diagnosis_status=VALUES(diagnosis_status), "
                            + "diagnosis_type=VALUES(diagnosis_type), "
                            + "diagnosis_time=VALUES(diagnosis_time), "
                            + "diagnosis_time_text=VALUES(diagnosis_time_text), "
                            + "time_precision=VALUES(time_precision), department=VALUES(department), "
                            + "event_type=VALUES(event_type), evidence_text=VALUES(evidence_text), "
                            + "page_number=VALUES(page_number), time_source=VALUES(time_source), "
                            + "confidence=VALUES(confidence), "
                            + "duplicate_group_id=VALUES(duplicate_group_id), "
                            + "is_duplicate=VALUES(is_duplicate), is_noise=VALUES(is_noise), "
                            + "manual_change_id=VALUES(manual_change_id), "
                            + "is_suppressed=VALUES(is_suppressed), review_status=VALUES(review_status)",
                    text(diagnosis, "diagnosis_id"),
                    patientId,
                    visitId,
                    nullableText(diagnosis, "event_id"),
                    text(diagnosis, "raw_diagnosis"),
                    text(diagnosis, "normalized_diagnosis"),
                    text(diagnosis, "diagnosis_code"),
                    text(diagnosis, "diagnosis_status"),
                    text(diagnosis, "diagnosis_type"),
                    timestamp(diagnosis, "diagnosis_time"),
                    text(diagnosis, "diagnosis_time"),
                    text(diagnosis, "time_precision"),
                    text(diagnosis, "department"),
                    text(diagnosis, "event_type"),
                    text(diagnosis, "evidence_text"),
                    nullableInt(diagnosis, "page_number"),
                    text(diagnosis, "time_source"),
                    decimal(diagnosis, "confidence"),
                    text(diagnosis, "duplicate_group_id"),
                    boolValue(diagnosis, "is_duplicate") ? 1 : 0,
                    boolValue(diagnosis, "is_noise") ? 1 : 0,
                    nullableLong(diagnosis, "manual_change_id"),
                    suppressed(diagnosis),
                    nullableText(diagnosis, "review_status")
            );
        }
    }

    private void replaceReportRows(String patientId, String visitId, JsonNode reportRows) {
        jdbcTemplate.update("DELETE FROM diagnosis_info WHERE patient_id = ?", patientId);
        jdbcTemplate.update("DELETE FROM clinical_indicator WHERE patient_id = ?", patientId);
        jdbcTemplate.update("DELETE FROM lab_info WHERE patient_id = ?", patientId);

        JsonNode diagnosisRows = array(reportRows, "diagnosis");
        String relatedDiagnosis = pickRelatedDiagnosis(diagnosisRows);

        for (JsonNode row : array(reportRows, "blood_pressure")) {
            insertClinicalIndicator(patientId, visitId, row, relatedDiagnosis);
        }
        for (JsonNode row : diagnosisRows) {
            insertDiagnosisInfo(patientId, visitId, row);
        }
        for (JsonNode row : array(reportRows, "lab_result")) {
            insertLabInfo(patientId, visitId, row);
        }
    }

    private void insertClinicalIndicator(
            String patientId, String visitId, JsonNode row, String relatedDiagnosis
    ) {
        Timestamp detectionTime = timestamp(row, "具体日期时间");
        String bloodPressureValue = text(row, "血压值");
        if (bloodPressureValue.isBlank()) {
            String systolic = text(row, "收缩压");
            String diastolic = text(row, "舒张压");
            if (!systolic.isBlank() && !diastolic.isBlank()) {
                bloodPressureValue = systolic + "/" + diastolic + "mmHg";
            }
        }

        jdbcTemplate.update(
                "INSERT INTO clinical_indicator "
                        + "(patient_id, blood_pressure_value, detection_time, abnormal_level, "
                        + "related_diagnosis, measurement_type, treatment_stage, time_source, "
                        + "time_precision, time_text, time_start, time_end, event_type, event_time, "
                        + "relative_time, section_name, source_text, confidence, review_status, "
                        + "trend_timestamp, visit_id, source_fact_id, source_fact_ids_json, "
                        + "source_key, manual_change_id, is_suppressed) "
                        + "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, "
                        + "?, ?, ?, ?, ?)",
                patientId,
                bloodPressureValue,
                detectionTime,
                bpAbnormalLevel(row),
                relatedDiagnosis,
                text(row, "测量类型"),
                text(row, "治疗阶段"),
                text(row, "时间来源"),
                text(row, "时间精度"),
                text(row, "原始时间表达"),
                timestamp(row, "时间开始"),
                timestamp(row, "时间结束"),
                text(row, "事件类型"),
                timestamp(row, "事件时间"),
                text(row, "相对时间"),
                text(row, "所属章节"),
                firstNonBlank(text(row, "来源原文"), text(row, "原文片段")),
                decimal(row, "置信度"),
                textOrDefault(row, "复核状态", "待复核"),
                detectionTime,
                firstNonBlank(text(row, "本次住院编号"), visitId),
                nullableText(row, "source_fact_id"),
                jsonText(row, "source_fact_ids_json"),
                nullableText(row, "source_key"),
                nullableLong(row, "manual_change_id"),
                suppressed(row)
        );
    }

    private void insertDiagnosisInfo(String patientId, String visitId, JsonNode row) {
        String diseaseName = text(row, "诊断内容");
        jdbcTemplate.update(
                "INSERT INTO diagnosis_info "
                        + "(patient_id, disease_name, icd11_code, icd11_title, department, "
                        + "diagnosis_time, diagnosis_type, certainty, time_source, source_section, "
                        + "event_type, diagnosis_basis, visit_id, source_fact_id, "
                        + "source_fact_ids_json, source_key, is_noise, review_status, confidence, "
                        + "manual_change_id, is_suppressed) "
                        + "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                patientId,
                diseaseName,
                text(row, "ICD-11编码"),
                text(row, "ICD-11名称"),
                text(row, "诊断科室"),
                timestamp(row, "具体日期时间"),
                text(row, "诊断类型"),
                text(row, "确定性"),
                text(row, "时间来源"),
                text(row, "来源段落"),
                text(row, "事件类型"),
                firstNonBlank(text(row, "诊断依据"), diseaseName),
                firstNonBlank(text(row, "本次住院编号"), visitId),
                nullableText(row, "source_fact_id"),
                jsonText(row, "source_fact_ids_json"),
                nullableText(row, "source_key"),
                0,
                nullableText(row, "review_status"),
                decimal(row, "confidence"),
                nullableLong(row, "manual_change_id"),
                suppressed(row)
        );
    }

    private void insertLabInfo(String patientId, String visitId, JsonNode row) {
        jdbcTemplate.update(
                "INSERT INTO lab_info "
                        + "(patient_id, item_name, standard_concept_id, standard_name, "
                        + "raw_value, value, unit, specimen, measurement_time, time_precision, "
                        + "time_source, abnormal_flag, reference_range, source_text, event_type, "
                        + "section_name, confidence, loinc_code, loinc_title, visit_id, "
                        + "source_fact_id, source_key, review_status, manual_change_id, is_suppressed) "
                        + "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, "
                        + "?, ?, ?, ?)",
                patientId,
                text(row, "指标名称"),
                text(row, "标准概念ID"),
                text(row, "标准名称"),
                text(row, "原始值"),
                text(row, "数值"),
                text(row, "单位"),
                text(row, "样本类型"),
                timestamp(row, "检测时间"),
                text(row, "时间精度"),
                text(row, "时间来源"),
                text(row, "异常标记"),
                text(row, "参考范围"),
                text(row, "来源片段"),
                text(row, "事件类型"),
                text(row, "所属章节"),
                decimal(row, "置信度"),
                text(row, "LOINC编码"),
                text(row, "LOINC名称"),
                firstNonBlank(text(row, "本次住院编号"), visitId),
                nullableText(row, "source_fact_id"),
                nullableText(row, "source_key"),
                nullableText(row, "review_status"),
                nullableLong(row, "manual_change_id"),
                suppressed(row)
        );
    }

    private String pickRelatedDiagnosis(JsonNode diagnosisRows) {
        for (JsonNode row : diagnosisRows) {
            String name = text(row, "诊断内容");
            if (name.contains("高血压")) {
                return name;
            }
        }
        return "";
    }

    private String bpAbnormalLevel(JsonNode row) {
        int systolic = maxNumber(text(row, "收缩压"));
        int diastolic = maxNumber(text(row, "舒张压"));
        if (systolic >= 180 || diastolic >= 120) {
            return "危急";
        }
        if (systolic >= 140 || diastolic >= 90) {
            return "高";
        }
        if (systolic >= 130 || diastolic >= 80) {
            return "偏高";
        }
        if (systolic < 90 || diastolic < 60) {
            return "偏低";
        }
        return "正常";
    }

    private int maxNumber(String value) {
        Matcher matcher = NUMBER.matcher(value == null ? "" : value);
        int maximum = 0;
        while (matcher.find()) {
            maximum = Math.max(maximum, Integer.parseInt(matcher.group()));
        }
        return maximum;
    }

    private int suppressed(JsonNode node) {
        return boolValue(node, "_manual_suppressed") || boolValue(node, "is_suppressed") ? 1 : 0;
    }

    private List<JsonNode> items(JsonNode parent, String field) {
        JsonNode array = parent == null ? null : parent.get(field);
        if (array == null || !array.isArray()) {
            return List.of();
        }
        return toList(array);
    }

    private JsonNode array(JsonNode parent, String field) {
        JsonNode array = parent == null ? null : parent.get(field);
        return array == null || !array.isArray() ? objectMapper.createArrayNode() : array;
    }

    private List<JsonNode> toList(JsonNode array) {
        java.util.ArrayList<JsonNode> values = new java.util.ArrayList<>();
        array.forEach(values::add);
        return values;
    }

    private String text(JsonNode node, String field) {
        JsonNode value = node == null ? null : node.get(field);
        if (value == null || value.isNull()) {
            return "";
        }
        return value.asText("");
    }

    /**
     * Mimic Python's dict.get(field, default): absent key -> default,
     * present JSON null -> SQL NULL, present value -> string.
     */
    private String pythonGet(JsonNode node, String field, String defaultValue) {
        JsonNode value = node == null ? null : node.get(field);
        if (value == null) {
            return defaultValue;
        }
        if (value.isNull()) {
            return null;
        }
        return value.asText("");
    }

    private String textOrDefault(JsonNode node, String field, String defaultValue) {
        String value = text(node, field);
        return value.isBlank() ? defaultValue : value;
    }

    private String nullableText(JsonNode node, String field) {
        String value = text(node, field);
        return value.isBlank() ? null : value;
    }

    private Integer nullableInt(JsonNode node, String field) {
        JsonNode value = node == null ? null : node.get(field);
        if (value == null || value.isNull() || value.asText("").isBlank()) {
            return null;
        }
        return value.asInt();
    }

    private Long nullableLong(JsonNode node, String field) {
        JsonNode value = node == null ? null : node.get(field);
        if (value == null || value.isNull() || value.asText("").isBlank()) {
            return null;
        }
        return value.asLong();
    }

    private int intValue(JsonNode node, String field, int defaultValue) {
        JsonNode value = node == null ? null : node.get(field);
        return value == null || value.isNull() ? defaultValue : value.asInt(defaultValue);
    }

    private boolean boolValue(JsonNode node, String field) {
        JsonNode value = node == null ? null : node.get(field);
        return value != null && !value.isNull() && value.asBoolean(false);
    }

    private Timestamp timestamp(JsonNode node, String field) {
        return timestamp(text(node, field));
    }

    private Timestamp timestamp(String value) {
        if (value == null || value.isBlank()) {
            return null;
        }
        String text = value.trim();
        for (String pattern : List.of(
                "yyyy-MM-dd HH:mm:ss", "yyyy-MM-dd HH:mm", "yyyy-MM-dd"
        )) {
            try {
                if ("yyyy-MM-dd".equals(pattern)) {
                    return Timestamp.valueOf(
                            LocalDate.parse(text, DateTimeFormatter.ofPattern(pattern))
                                    .atStartOfDay()
                    );
                }
                return Timestamp.valueOf(
                        LocalDateTime.parse(text, DateTimeFormatter.ofPattern(pattern))
                );
            } catch (DateTimeParseException ignored) {
                // Try the next accepted shape.
            }
        }
        return null;
    }

    private BigDecimal decimal(JsonNode node, String field) {
        String value = text(node, field);
        if (value.isBlank()) {
            return null;
        }
        try {
            return BigDecimal.valueOf(Double.parseDouble(value));
        } catch (NumberFormatException exception) {
            return null;
        }
    }

    private String jsonText(JsonNode node, String field) {
        JsonNode value = node == null ? null : node.get(field);
        if (value == null || value.isNull()) {
            return null;
        }
        if (value.isTextual()) {
            return value.asText();
        }
        try {
            return objectMapper.writeValueAsString(value);
        } catch (JsonProcessingException exception) {
            return null;
        }
    }

    private String firstNonBlank(String... values) {
        for (String value : values) {
            if (value != null && !value.isBlank()) {
                return value;
            }
        }
        return "";
    }
}
