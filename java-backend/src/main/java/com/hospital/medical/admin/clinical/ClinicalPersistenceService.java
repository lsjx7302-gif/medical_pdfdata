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

import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.hospital.medical.admin.clinical.dto.BloodPressureRow;
import com.hospital.medical.admin.clinical.dto.ClinicalIndicatorRow;
import com.hospital.medical.admin.clinical.dto.DiagnosisFactRow;
import com.hospital.medical.admin.clinical.dto.DiagnosisInfoRow;
import com.hospital.medical.admin.clinical.dto.LabInfoRow;
import com.hospital.medical.admin.clinical.dto.MedicalEventRow;
import com.hospital.medical.admin.clinical.dto.PatientUpsertRow;
import com.hospital.medical.admin.clinical.dto.SourceDocumentRow;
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

    private final ClinicalPersistenceMapper mapper;
    private final ObjectMapper objectMapper;
    private final TerminologyPersistenceService terminologyPersistence;
    private final ArchivePersistenceService archivePersistence;

    public ClinicalPersistenceService(
            ClinicalPersistenceMapper mapper,
            ObjectMapper objectMapper,
            TerminologyPersistenceService terminologyPersistence,
            ArchivePersistenceService archivePersistence
    ) {
        this.mapper = mapper;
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
        mapper.upsertPatient(new PatientUpsertRow(
                patientId,
                firstNonBlank(text(patient, "gender"), text(raw, "gender")),
                firstNonBlank(text(patient, "age"), text(raw, "age")),
                firstNonBlank(
                        text(patient, "masked_name"),
                        text(raw, "masked_name"),
                        text(raw, "name")
                ),
                text(patient, "masked_identifier")
        ));
    }

    private void ensureVisit(String visitId) {
        mapper.ensureVisit(visitId);
    }

    private void replaceFacts(String patientId, String visitId, JsonNode raw) {
        mapper.deleteDiagnosisByVisit(visitId);
        mapper.deleteBloodPressureByVisit(visitId);
        mapper.deleteMedicalEventsByVisit(visitId);
        mapper.deleteSourceDocumentsByVisit(visitId);

        insertSourceDocuments(patientId, visitId, raw);
        insertMedicalEvents(patientId, visitId, raw);
        insertBloodPressures(patientId, visitId, raw);
        insertDiagnosisFacts(patientId, visitId, raw);
    }

    private void insertSourceDocuments(String patientId, String visitId, JsonNode raw) {
        List<JsonNode> documents = items(raw, "source_documents");
        if (documents.isEmpty()) {
            mapper.insertSourceDocument(new SourceDocumentRow(
                    "SRC-" + visitId, patientId, visitId, "", "", "pdf", ""
            ));
            return;
        }
        for (JsonNode document : documents) {
            mapper.insertSourceDocument(new SourceDocumentRow(
                    text(document, "source_document_id"),
                    patientId,
                    visitId,
                    text(document, "file_name"),
                    text(document, "pdf_path"),
                    textOrDefault(document, "document_type", "pdf"),
                    text(document, "raw_text_hash")
            ));
        }
    }

    private void insertMedicalEvents(String patientId, String visitId, JsonNode raw) {
        for (JsonNode event : items(raw, "medical_events")) {
            mapper.insertMedicalEvent(new MedicalEventRow(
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
            ));
        }
    }

    private void insertBloodPressures(String patientId, String visitId, JsonNode raw) {
        for (JsonNode bp : items(raw, "blood_pressures")) {
            mapper.insertBloodPressure(new BloodPressureRow(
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
            ));
        }
    }

    private void insertDiagnosisFacts(String patientId, String visitId, JsonNode raw) {
        for (JsonNode diagnosis : items(raw, "diagnosis_facts")) {
            mapper.insertDiagnosisFact(new DiagnosisFactRow(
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
            ));
        }
    }

    private void replaceReportRows(String patientId, String visitId, JsonNode reportRows) {
        mapper.deleteDiagnosisInfoByPatient(patientId);
        mapper.deleteClinicalIndicatorsByPatient(patientId);
        mapper.deleteLabInfoByPatient(patientId);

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

        mapper.insertClinicalIndicator(new ClinicalIndicatorRow(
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
        ));
    }

    private void insertDiagnosisInfo(String patientId, String visitId, JsonNode row) {
        String diseaseName = text(row, "诊断内容");
        mapper.insertDiagnosisInfo(new DiagnosisInfoRow(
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
        ));
    }

    private void insertLabInfo(String patientId, String visitId, JsonNode row) {
        mapper.insertLabInfo(new LabInfoRow(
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
        ));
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
