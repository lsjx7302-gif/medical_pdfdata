"""Assembles the summary / blood-pressure / diagnosis rows used by JSON, CSV and MySQL."""

from pathlib import Path
from core.reporting.bp_rows import _prepared_bp_row_has_complete_pair, result_to_bp_rows
from core.reporting.csv_io import write_csv
from core.reporting.diagnosis_rows import result_to_diagnosis_rows
from core.reporting.lab_rows import result_to_lab_rows
from core.reporting.labels import _display_identifiers


def result_to_summary_row(result):
    raw = result.get("raw", {}) or {}
    patient_id, visit_id = _display_identifiers(result, raw)
    return {
        "\u6587\u4ef6\u540d": result.get("file_name", Path(result.get("pdf_path", "")).name),
        "患者内部编号": patient_id,
        "本次住院编号": visit_id,
        "脱敏住院号": raw.get("masked_identifier") if raw.get("masked_identifier") not in (None, "", "未提及") else "未提及",
        "\u5904\u7406\u72b6\u6001": result.get("status", ""),
        "脱敏姓名": raw.get("masked_name") or raw.get("name", ""),
        "\u6027\u522b": raw.get("gender", ""),
        "\u5e74\u9f84": raw.get("age", ""),
        "\u4e3b\u8bc9": raw.get("chief_complaint", ""),
        "\u8bc6\u522b\u5230\u7684\u8840\u538b\u6761\u6570": len(result_to_bp_rows(result)),
        "\u8bc6\u522b\u5230\u7684\u8bca\u65ad\u6761\u6570": len(result_to_diagnosis_rows(result)),
        "\u8bc6\u522b\u5230\u7684\u68c0\u9a8c\u6761\u6570": len(result_to_lab_rows(result)),
        "\u6570\u636e\u5e93\u4fdd\u5b58\u72b6\u6001": result.get("db_status", ""),
        "\u9519\u8bef\u4fe1\u606f": result.get("error") or result.get("db_error", ""),
    }


def build_readable_report_rows(results):
    if isinstance(results, dict):
        results = [results]

    summary_rows = []
    bp_rows = []
    diagnosis_rows = []
    lab_rows = []
    for item in results:
        prepared = item.get("report_rows") if isinstance(item, dict) else None
        if prepared:
            prepared_bp_rows = [
                row for row in prepared.get("blood_pressure", [])
                if _prepared_bp_row_has_complete_pair(row)
            ]
            prepared_lab_rows = prepared.get("lab_result", [])
            prepared_summary_rows = [dict(row) for row in prepared.get("summary", [])]
            for row in prepared_summary_rows:
                if "识别到的血压条数" in row:
                    row["识别到的血压条数"] = len(prepared_bp_rows)
                if "识别到的检验条数" in row:
                    row["识别到的检验条数"] = len(prepared_lab_rows)
            summary_rows.extend(prepared_summary_rows)
            bp_rows.extend(prepared_bp_rows)
            diagnosis_rows.extend(prepared.get("diagnosis", []))
            lab_rows.extend(prepared_lab_rows)
            continue
        summary_rows.append(result_to_summary_row(item))
        bp_rows.extend(result_to_bp_rows(item))
        diagnosis_rows.extend(result_to_diagnosis_rows(item))
        lab_rows.extend(result_to_lab_rows(item))

    return {
        "summary": summary_rows,
        "blood_pressure": bp_rows,
        "diagnosis": diagnosis_rows,
        "lab_result": lab_rows,
    }


def save_readable_reports(output_dir, results, prefix="\u8fd0\u884c\u7ed3\u679c"):
    output_dir = Path(output_dir) / "tables"
    rows = build_readable_report_rows(results)
    summary_rows = rows["summary"]
    bp_rows = rows["blood_pressure"]
    diagnosis_rows = rows["diagnosis"]
    lab_rows = rows["lab_result"]

    paths = {
        "summary": output_dir / f"{prefix}_\u603b\u89c8\u8868.csv",
        "blood_pressure": output_dir / f"{prefix}_\u8840\u538b\u8bb0\u5f55\u8868.csv",
        "diagnosis": output_dir / f"{prefix}_\u8bca\u65ad\u8868.csv",
        "lab_result": output_dir / f"{prefix}_检验记录表.csv",
    }
    write_csv(paths["summary"], summary_rows, [
        "\u6587\u4ef6\u540d", "患者内部编号", "本次住院编号", "脱敏住院号", "脱敏姓名", "\u5904\u7406\u72b6\u6001", "\u6027\u522b", "\u5e74\u9f84", "\u4e3b\u8bc9",
        "\u8bc6\u522b\u5230\u7684\u8840\u538b\u6761\u6570", "\u8bc6\u522b\u5230\u7684\u8bca\u65ad\u6761\u6570", "识别到的检验条数", "\u6570\u636e\u5e93\u4fdd\u5b58\u72b6\u6001", "\u9519\u8bef\u4fe1\u606f"
    ])
    write_csv(paths["blood_pressure"], bp_rows, [
        "文件名", "患者内部编号", "本次住院编号", "脱敏住院号", "脱敏姓名",
        "具体日期时间", "记录时间", "时间来源", "时间精度", "原始时间表达",
        "时间开始", "时间结束", "事件类型", "事件时间", "相对时间",
        "所属章节", "测量类型", "治疗阶段", "置信度",
        "复核状态", "第几次入院", "血压值", "收缩压",
        "舒张压", "来源原文", "原文片段"
    ])
    write_csv(paths["diagnosis"], diagnosis_rows, [
        "\u6587\u4ef6\u540d", "患者内部编号", "本次住院编号", "脱敏住院号", "脱敏姓名",
        "\u8bca\u65ad\u79d1\u5ba4", "\u8bca\u65ad\u5185\u5bb9", "ICD-11编码", "ICD-11名称", "诊断类型", "确定性", "确定性触发词",
        "\u5177\u4f53\u65e5\u671f\u65f6\u95f4", "时间来源", "来源段落", "事件类型", "诊断依据"
    ])
    write_csv(paths["lab_result"], lab_rows, [
        "文件名", "患者内部编号", "本次住院编号", "脱敏住院号", "脱敏姓名",
        "指标名称", "标准概念ID", "标准名称", "LOINC编码", "LOINC名称",
        "原始值", "数值", "单位",
        "样本类型", "检测时间", "时间精度", "时间来源", "异常标记",
        "参考范围", "来源片段", "事件类型", "所属章节", "置信度"
    ])
    return {key: str(value) for key, value in paths.items()}
