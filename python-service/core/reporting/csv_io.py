"""CSV writing and the Chinese display mapping."""

import csv
from pathlib import Path
from core.reporting.bp_rows import result_to_bp_rows


BP_REPORT_FIELDNAMES = [
    "文件名", "患者内部编号", "本次住院编号", "脱敏住院号", "脱敏姓名",
    "具体日期时间", "记录时间", "时间来源", "时间精度", "原始时间表达",
    "时间开始", "时间结束", "事件类型", "事件时间", "相对时间",
    "所属章节", "测量类型", "治疗阶段", "置信度",
    "复核状态", "第几次入院", "血压值", "收缩压",
    "舒张压", "来源原文", "原文片段",
]


def write_csv(path, rows, fieldnames):
    path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = _drop_empty_fieldnames(rows, fieldnames)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({key: _csv_display_value(key, row.get(key, "")) for key in fieldnames})


def _drop_empty_fieldnames(rows, fieldnames):
    if not rows:
        return fieldnames
    always_keep = {"具体日期时间", "记录时间", "时间来源", "时间精度"}
    kept = []
    for field in fieldnames:
        if field in always_keep or any(str(row.get(field, "") or "").strip() for row in rows):
            kept.append(field)
    return kept


def _csv_display_value(field, value):
    if value is None:
        return ""
    text = str(value)
    if field == "错误信息":
        text = text.replace("Duplicate entry", "主键重复")
        text = text.replace("for key", "对应唯一键")
        text = text.replace("medical_event", "医疗事件表")
        text = text.replace("PRIMARY", "主键")
        return text
    field_maps = {
        "处理状态": {
            "success": "成功",
            "error": "失败",
            "failed": "失败",
            "skipped": "跳过",
        },
        "数据库保存状态": {
            "success": "成功",
            "error": "失败",
            "failed": "失败",
            "skipped": "跳过",
        },
        "时间精度": {
            "minute": "精确到分钟",
            "day": "精确到日期",
            "event": "事件时间",
            "period": "时间段",
            "year": "精确到年份",
            "unknown": "未知",
        },
        "时间来源": {
            "explicit": "血压附近明确时间",
            "event_header": "医疗事件标题时间",
            "event_time": "医疗事件时间",
            "record_date_inferred": "按记录日期推定",
            "record_date_inferred_for_dynamic_bp": "按动态血压所在记录日期推定",
            "relative_time": "相对时间",
            "relative_time_in_history": "病史相对时间",
            "relative_time_expression": "相对时间表达",
            "dynamic_bp_explicit_nearby_time": "动态血压附近明确时间",
            "dynamic_bp_progress_note_time": "动态血压所在病程记录日期",
            "dynamic_bp_record_header_time": "按动态血压所在记录抬头日期推定",
            "dynamic_bp_time_unknown": "动态血压时间未识别",
            "dynamic_bp_ocr_repair_time_unknown": "动态血压OCR修正，时间未识别",
            "history_without_measurement_time": "病史未提供测量时间",
            "章节标签/血压前最近时间": "章节标签/血压前最近时间",
            "未识别": "未识别",
        },
        "事件类型": {
            "admission": "入院事件",
            "history": "病史事件",
            "progress_note": "病程记录事件",
            "medical_event": "医疗事件",
            "hospitalization": "住院期间",
            "transfer": "转科/转入事件",
            "discharge": "出院事件",
            "operation": "手术事件",
            "follow_up": "复查事件",
            "relative_event": "相对时间事件",
            "consultation_request": "会诊申请事件",
            "consultation_completion": "会诊完成事件",
        },
        "诊断类型": {
            "confirmed": "明确诊断",
            "suspected": "疑似诊断",
            "consultation_diagnosis": "会诊诊断",
            "admission_diagnosis": "入院诊断",
            "discharge_diagnosis": "出院诊断",
            "history_diagnosis": "既往诊断",
            "progress_note_diagnosis": "病程诊断",
            "pre_consultation_diagnosis": "会诊前诊断",
        },
        "确定性": {
            "confirmed": "明确",
            "suspected": "疑似",
            "history": "既往",
            "negated": "否定",
            "ruled_out": "已排除",
        },
        "复核状态": {
            "OCR修正待复核": "文字识别修正待复核",
            "OCR修正/时间待确认": "文字识别修正，时间待确认",
            "OCR修正待复核/时间未识别": "文字识别修正待复核，时间未识别",
            "LLM待复核": "大模型辅助待复核",
        },
    }
    return field_maps.get(field, {}).get(text, text)


def update_overall_blood_pressure_report(output_dir, result, prefix="当前结果"):
    """Replace only this file's BP rows in the overall BP CSV."""
    output_dir = Path(output_dir) / "tables"
    output_dir.mkdir(parents=True, exist_ok=True)
    path = output_dir / f"{prefix}_血压记录表.csv"
    file_name = result.get("file_name") or Path(result.get("pdf_path", "")).name
    rows = []
    if path.exists():
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            rows = [
                row for row in reader
                if row.get("文件名") != file_name
            ]
    new_rows = result_to_bp_rows(result)
    rows.extend(new_rows)
    write_csv(path, rows, BP_REPORT_FIELDNAMES)
    return {"blood_pressure": str(path)}
