package com.hospital.medical.admin.clinical;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.zip.ZipEntry;
import java.util.zip.ZipOutputStream;

import org.springframework.stereotype.Component;

import com.fasterxml.jackson.databind.JsonNode;

/**
 * Renders archive {@code report_rows} into the same four Chinese CSVs as the
 * Python reporting pipeline. CSV files are UTF-8 with BOM, CRLF line endings,
 * empty columns dropped (time fields kept), and the same display mappings.
 */
@Component
public class CsvExporter {

    private static final List<String> SUMMARY_FIELDS = List.of(
            "文件名", "患者内部编号", "本次住院编号", "脱敏住院号", "脱敏姓名",
            "处理状态", "性别", "年龄", "主诉",
            "识别到的血压条数", "识别到的诊断条数", "识别到的检验条数",
            "数据库保存状态", "错误信息"
    );

    private static final List<String> BP_FIELDS = List.of(
            "文件名", "患者内部编号", "本次住院编号", "脱敏住院号", "脱敏姓名",
            "具体日期时间", "记录时间", "时间来源", "时间精度", "原始时间表达",
            "时间开始", "时间结束", "事件类型", "事件时间", "相对时间",
            "所属章节", "测量类型", "治疗阶段", "置信度",
            "复核状态", "第几次入院", "血压值", "收缩压",
            "舒张压", "来源原文", "原文片段"
    );

    private static final List<String> DIAGNOSIS_FIELDS = List.of(
            "文件名", "患者内部编号", "本次住院编号", "脱敏住院号", "脱敏姓名",
            "诊断科室", "诊断内容", "ICD-11编码", "ICD-11名称", "诊断类型",
            "确定性", "确定性触发词", "具体日期时间", "时间来源", "来源段落",
            "事件类型", "诊断依据"
    );

    private static final List<String> LAB_FIELDS = List.of(
            "文件名", "患者内部编号", "本次住院编号", "脱敏住院号", "脱敏姓名",
            "指标名称", "标准概念ID", "标准名称", "LOINC编码", "LOINC名称",
            "原始值", "数值", "单位",
            "样本类型", "检测时间", "时间精度", "时间来源", "异常标记",
            "参考范围", "来源片段", "事件类型", "所属章节", "置信度"
    );

    private static final Set<String> ALWAYS_KEEP = Set.of(
            "具体日期时间", "记录时间", "时间来源", "时间精度"
    );

    private static final Map<String, String> STATUS = Map.of(
            "success", "成功", "error", "失败", "failed", "失败", "skipped", "跳过"
    );

    private static final Map<String, String> TIME_PRECISION = Map.of(
            "minute", "精确到分钟", "day", "精确到日期", "event", "事件时间",
            "period", "时间段", "year", "精确到年份", "unknown", "未知"
    );

    private static final Map<String, String> TIME_SOURCE = Map.ofEntries(
            Map.entry("explicit", "血压附近明确时间"),
            Map.entry("event_header", "医疗事件标题时间"),
            Map.entry("event_time", "医疗事件时间"),
            Map.entry("record_date_inferred", "按记录日期推定"),
            Map.entry("record_date_inferred_for_dynamic_bp", "按动态血压所在记录日期推定"),
            Map.entry("relative_time", "相对时间"),
            Map.entry("relative_time_in_history", "病史相对时间"),
            Map.entry("relative_time_expression", "相对时间表达"),
            Map.entry("dynamic_bp_explicit_nearby_time", "动态血压附近明确时间"),
            Map.entry("dynamic_bp_progress_note_time", "动态血压所在病程记录日期"),
            Map.entry("dynamic_bp_record_header_time", "按动态血压所在记录抬头日期推定"),
            Map.entry("dynamic_bp_time_unknown", "动态血压时间未识别"),
            Map.entry("dynamic_bp_ocr_repair_time_unknown", "动态血压OCR修正，时间未识别"),
            Map.entry("history_without_measurement_time", "病史未提供测量时间"),
            Map.entry("章节标签/血压前最近时间", "章节标签/血压前最近时间"),
            Map.entry("未识别", "未识别")
    );

    private static final Map<String, String> EVENT_TYPE = Map.ofEntries(
            Map.entry("admission", "入院事件"),
            Map.entry("history", "病史事件"),
            Map.entry("progress_note", "病程记录事件"),
            Map.entry("medical_event", "医疗事件"),
            Map.entry("hospitalization", "住院期间"),
            Map.entry("transfer", "转科/转入事件"),
            Map.entry("discharge", "出院事件"),
            Map.entry("operation", "手术事件"),
            Map.entry("follow_up", "复查事件"),
            Map.entry("relative_event", "相对时间事件"),
            Map.entry("consultation_request", "会诊申请事件"),
            Map.entry("consultation_completion", "会诊完成事件")
    );

    private static final Map<String, String> DIAGNOSIS_TYPE = Map.ofEntries(
            Map.entry("confirmed", "明确诊断"),
            Map.entry("suspected", "疑似诊断"),
            Map.entry("consultation_diagnosis", "会诊诊断"),
            Map.entry("admission_diagnosis", "入院诊断"),
            Map.entry("discharge_diagnosis", "出院诊断"),
            Map.entry("history_diagnosis", "既往诊断"),
            Map.entry("progress_note_diagnosis", "病程诊断"),
            Map.entry("pre_consultation_diagnosis", "会诊前诊断")
    );

    private static final Map<String, String> CERTAINTY = Map.of(
            "confirmed", "明确", "suspected", "疑似", "history", "既往",
            "negated", "否定", "ruled_out", "已排除"
    );

    private static final Map<String, String> REVIEW_STATUS = Map.of(
            "OCR修正待复核", "文字识别修正待复核",
            "OCR修正/时间待确认", "文字识别修正，时间待确认",
            "OCR修正待复核/时间未识别", "文字识别修正待复核，时间未识别",
            "LLM待复核", "大模型辅助待复核"
    );

    public byte[] export(JsonNode reportRows, String prefix) {
        JsonNode root = reportRows;
        try (ByteArrayOutputStream bytes = new ByteArrayOutputStream();
             ZipOutputStream zip = new ZipOutputStream(
                     bytes, StandardCharsets.UTF_8)) {
            addEntry(zip, prefix + "_总览表.csv",
                    rows(root, "summary"), SUMMARY_FIELDS);
            addEntry(zip, prefix + "_血压记录表.csv",
                    rows(root, "blood_pressure"), BP_FIELDS);
            addEntry(zip, prefix + "_诊断表.csv",
                    rows(root, "diagnosis"), DIAGNOSIS_FIELDS);
            addEntry(zip, prefix + "_检验记录表.csv",
                    rows(root, "lab_result"), LAB_FIELDS);
            zip.finish();
            return bytes.toByteArray();
        } catch (IOException exception) {
            throw new IllegalStateException("cannot build CSV artifact", exception);
        }
    }

    private void addEntry(
            ZipOutputStream zip, String name,
            List<JsonNode> rows, List<String> fields
    ) throws IOException {
        List<String> kept = keptFields(rows, fields);
        StringBuilder content = new StringBuilder("﻿");
        content.append(line(kept, null));
        for (JsonNode row : rows) {
            content.append(line(kept, row));
        }
        zip.putNextEntry(new ZipEntry(name));
        zip.write(content.toString().getBytes(StandardCharsets.UTF_8));
        zip.closeEntry();
    }

    private String line(List<String> fields, JsonNode row) {
        StringBuilder line = new StringBuilder();
        for (int index = 0; index < fields.size(); index++) {
            if (index > 0) {
                line.append(',');
            }
            String field = fields.get(index);
            String value = row == null
                    ? field
                    : display(field, text(row, field));
            line.append(quote(value));
        }
        return line.append("\r\n").toString();
    }

    private List<String> keptFields(List<JsonNode> rows, List<String> fields) {
        if (rows.isEmpty()) {
            return fields;
        }
        List<String> kept = new ArrayList<>();
        for (String field : fields) {
            if (ALWAYS_KEEP.contains(field)
                    || rows.stream().anyMatch(
                            row -> !text(row, field).isBlank())) {
                kept.add(field);
            }
        }
        return kept;
    }

    private List<JsonNode> rows(JsonNode root, String key) {
        JsonNode array = root == null ? null : root.get(key);
        if (array == null || !array.isArray()) {
            return List.of();
        }
        List<JsonNode> rows = new ArrayList<>();
        array.forEach(rows::add);
        return rows;
    }

    private String text(JsonNode row, String field) {
        JsonNode value = row == null ? null : row.get(field);
        if (value == null || value.isNull()) {
            return "";
        }
        return value.isValueNode() ? value.asText() : value.toString();
    }

    private String display(String field, String text) {
        return switch (field) {
            case "处理状态", "数据库保存状态" -> STATUS.getOrDefault(text, text);
            case "时间精度" -> TIME_PRECISION.getOrDefault(text, text);
            case "时间来源" -> TIME_SOURCE.getOrDefault(text, text);
            case "事件类型" -> EVENT_TYPE.getOrDefault(text, text);
            case "诊断类型" -> DIAGNOSIS_TYPE.getOrDefault(text, text);
            case "确定性" -> CERTAINTY.getOrDefault(text, text);
            case "复核状态" -> REVIEW_STATUS.getOrDefault(text, text);
            case "错误信息" -> text
                    .replace("Duplicate entry", "主键重复")
                    .replace("for key", "对应唯一键")
                    .replace("medical_event", "医疗事件表")
                    .replace("PRIMARY", "主键");
            default -> text;
        };
    }

    private String quote(String value) {
        String text = value == null ? "" : value;
        if (text.indexOf(',') >= 0 || text.indexOf('"') >= 0
                || text.indexOf('\n') >= 0 || text.indexOf('\r') >= 0) {
            return '"' + text.replace("\"", "\"\"") + '"';
        }
        return text;
    }
}
