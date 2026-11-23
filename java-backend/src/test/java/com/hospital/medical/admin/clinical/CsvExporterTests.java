package com.hospital.medical.admin.clinical;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.io.ByteArrayInputStream;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.zip.ZipEntry;
import java.util.zip.ZipInputStream;

import org.junit.jupiter.api.Test;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.ObjectNode;

class CsvExporterTests {

    private final ObjectMapper objectMapper = new ObjectMapper();
    private final CsvExporter exporter = new CsvExporter();

    @Test
    void exportsFourCsvFilesWithBomAndDisplayMappings() throws IOException {
        ObjectNode root = objectMapper.createObjectNode();
        ObjectNode summary = root.putArray("summary").addObject();
        summary.put("文件名", "case.pdf");
        summary.put("处理状态", "success");
        summary.put("错误信息", "Duplicate entry 'x' for key 'PRIMARY'");

        ObjectNode bp = root.putArray("blood_pressure").addObject();
        bp.put("文件名", "case.pdf");
        bp.put("复核状态", "OCR修正待复核");
        bp.put("时间精度", "minute");
        bp.put("血压值", "120/80mmHg");
        bp.put("来源原文", "血压 120/80, \"复查\"");
        bp.put("具体日期时间", "");
        bp.put("治疗阶段", "");

        ObjectNode diagnosis = root.putArray("diagnosis").addObject();
        diagnosis.put("文件名", "case.pdf");
        diagnosis.put("诊断内容", "高血压");
        diagnosis.put("诊断类型", "discharge_diagnosis");
        diagnosis.put("确定性", "confirmed");
        diagnosis.put("时间来源", "event_header");

        ObjectNode lab = root.putArray("lab_result").addObject();
        lab.put("文件名", "case.pdf");
        lab.put("指标名称", "空腹血糖");
        lab.put("数值", "5.6");
        lab.put("时间来源", "record_date_inferred");
        lab.put("时间精度", "day");

        Map<String, String> files = unzip(exporter.export(root, "V-1"));

        assertEquals(4, files.size());
        assertTrue(files.containsKey("V-1_总览表.csv"));
        assertTrue(files.containsKey("V-1_血压记录表.csv"));
        assertTrue(files.containsKey("V-1_诊断表.csv"));
        assertTrue(files.containsKey("V-1_检验记录表.csv"));
        files.values().forEach(content -> assertTrue(content.startsWith("﻿")));

        String summaryCsv = files.get("V-1_总览表.csv");
        assertTrue(summaryCsv.contains("成功"));
        assertTrue(summaryCsv.contains("主键重复"));
        assertTrue(summaryCsv.contains("对应唯一键"));

        String bpCsv = files.get("V-1_血压记录表.csv");
        assertTrue(bpCsv.contains("文字识别修正待复核"));
        assertTrue(bpCsv.contains("精确到分钟"));
        assertTrue(bpCsv.contains("具体日期时间"));
        assertFalse(bpCsv.contains("治疗阶段"));
        assertTrue(bpCsv.contains("\"血压 120/80, \"\"复查\"\"\""));

        String diagnosisCsv = files.get("V-1_诊断表.csv");
        assertTrue(diagnosisCsv.contains("出院诊断"));
        assertTrue(diagnosisCsv.contains("明确"));
        assertTrue(diagnosisCsv.contains("医疗事件标题时间"));

        String labCsv = files.get("V-1_检验记录表.csv");
        assertTrue(labCsv.contains("按记录日期推定"));
        assertTrue(labCsv.contains("精确到日期"));
    }

    @Test
    void emptyReportRowsStillWriteFullHeaders() throws IOException {
        ObjectNode root = objectMapper.createObjectNode();
        root.putArray("summary");
        root.putArray("blood_pressure");
        root.putArray("diagnosis");
        root.putArray("lab_result");

        Map<String, String> files = unzip(exporter.export(root, "V-1"));

        assertEquals(4, files.size());
        assertTrue(files.get("V-1_血压记录表.csv").contains("治疗阶段"));
        assertTrue(files.get("V-1_检验记录表.csv").contains("参考范围"));
    }

    private Map<String, String> unzip(byte[] content) throws IOException {
        Map<String, String> files = new LinkedHashMap<>();
        try (ZipInputStream zip = new ZipInputStream(
                new ByteArrayInputStream(content), StandardCharsets.UTF_8)) {
            ZipEntry entry;
            while ((entry = zip.getNextEntry()) != null) {
                files.put(
                        entry.getName(),
                        new String(zip.readAllBytes(), StandardCharsets.UTF_8)
                );
            }
        }
        return files;
    }
}
