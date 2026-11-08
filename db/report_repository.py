from core.reporting.bp_rows import result_to_bp_rows
from core.reporting.diagnosis_rows import result_to_diagnosis_rows
from core.reporting.lab_rows import result_to_lab_rows
from db.helpers import (
    bp_abnormal_level,
    ensure_icd11_normalized_terms,
    format_bp_value,
    normalize_decimal,
    normalize_mysql_datetime,
    pick_related_diagnosis,
)


class ReportRepositoryMixin:
    def insert_structured_tables(self, patient_id, raw_text, structured_json):
        raw = structured_json.get("raw", structured_json)
        patient = {
            "patient_id": patient_id,
            "gender": raw.get("gender", ""),
            "age": raw.get("age", ""),
            "masked_name": raw.get("masked_name") or raw.get("name", ""),
            "masked_identifier": raw.get("masked_identifier", "")
        }

        self.upsert_patient(patient)

        # Keep MySQL business tables identical to the human-readable current
        # blood-pressure and diagnosis tables.
        self._replace_structured_from_reports(patient_id, raw, structured_json)
        self._replace_v5_fact_tables(patient_id, raw, structured_json)

    def _replace_structured_from_reports(self, patient_id, raw, structured_json):
        self.cursor.execute("DELETE FROM diagnosis_info WHERE patient_id=%s", (patient_id,))
        self.cursor.execute("DELETE FROM clinical_indicator WHERE patient_id=%s", (patient_id,))
        self.cursor.execute("DELETE FROM lab_info WHERE patient_id=%s", (patient_id,))
        self.cursor.execute("DELETE FROM diagnosis_code_mapping WHERE patient_id=%s", (patient_id,))
        self.cleanup_pending_terminology_reviews(patient_id)

        result = {
            "raw": raw,
            "file_name": structured_json.get("file_name", f"{patient_id}.pdf"),
            "status": "success",
        }
        prepared_rows = structured_json.get("report_rows", {}) or {}

        diagnoses = []
        for row in prepared_rows.get("diagnosis") or result_to_diagnosis_rows(result):
            disease_name = row.get("\u8bca\u65ad\u5185\u5bb9", "")
            if not disease_name:
                continue
            diagnoses.append({"disease_name": disease_name})
            self.insert_diagnosis(
                patient_id=patient_id,
                disease_name=disease_name,
                department=row.get("\u8bca\u65ad\u79d1\u5ba4", ""),
                diagnosis_time=row.get("\u5177\u4f53\u65e5\u671f\u65f6\u95f4", ""),
                diagnosis_basis=row.get("诊断依据", disease_name),
                diagnosis_type=row.get("诊断类型", ""),
                certainty=row.get("确定性", ""),
                time_source=row.get("时间来源", ""),
                source_section=row.get("来源段落", ""),
                event_type=row.get("事件类型", ""),
                icd11_code=row.get("ICD-11编码", ""),
                icd11_title=row.get("ICD-11名称", ""),
            )

        related_diagnosis = pick_related_diagnosis(diagnoses)
        for row in prepared_rows.get("blood_pressure") or result_to_bp_rows(result):
            systolic = row.get("\u6536\u7f29\u538b", "")
            diastolic = row.get("\u8212\u5f20\u538b", "")
            bp = {"systolic": systolic, "diastolic": diastolic}
            detection_time = normalize_mysql_datetime(
                row.get("\u5177\u4f53\u65e5\u671f\u65f6\u95f4", "")
            )
            self.insert_indicator(
                patient_id=patient_id,
                blood_pressure_value=row.get("\u8840\u538b\u503c", "") or format_bp_value(bp),
                detection_time=detection_time,
                abnormal_level=bp_abnormal_level(bp),
                related_diagnosis=related_diagnosis,
                trend_timestamp=detection_time,
                measurement_type=row.get("\u6d4b\u91cf\u7c7b\u578b", ""),
                treatment_stage=row.get("\u6cbb\u7597\u9636\u6bb5", ""),
                time_source=row.get("\u65f6\u95f4\u6765\u6e90", ""),
                time_precision=row.get("时间精度", ""),
                time_text=row.get("原始时间表达", ""),
                time_start=row.get("时间开始", ""),
                time_end=row.get("时间结束", ""),
                event_type=row.get("事件类型", ""),
                event_time=row.get("事件时间", ""),
                relative_time=row.get("相对时间", ""),
                section_name=row.get("\u6240\u5c5e\u7ae0\u8282", ""),
                source_text=row.get("\u6765\u6e90\u539f\u6587", "") or row.get("\u539f\u6587\u7247\u6bb5", ""),
                confidence=row.get("\u7f6e\u4fe1\u5ea6") or None,
                review_status=row.get("\u590d\u6838\u72b6\u6001", "\u5f85\u590d\u6838"),
            )

        for row in prepared_rows.get("lab_result") or result_to_lab_rows(result):
            self.insert_lab_info(patient_id, row)

        self.insert_terminology_mappings(patient_id, ensure_icd11_normalized_terms(raw))
        self.conn.commit()

    def insert_diagnosis(
        self,
        patient_id,
        disease_name,
        diagnosis_time,
        diagnosis_basis,
        department="",
        diagnosis_type="",
        certainty="",
        time_source="",
        source_section="",
        event_type="",
        icd11_code="",
        icd11_title=""
    ):
        sql = """
        INSERT INTO diagnosis_info
        (patient_id, disease_name, icd11_code, icd11_title, department, diagnosis_time,
         diagnosis_type, certainty, time_source, source_section, event_type, diagnosis_basis)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """
        self.cursor.execute(sql, (
            patient_id,
            disease_name,
            icd11_code,
            icd11_title,
            department,
            normalize_mysql_datetime(diagnosis_time),
            diagnosis_type,
            certainty,
            time_source,
            source_section,
            event_type,
            diagnosis_basis
        ))

    def insert_lab_info(self, patient_id, row):
        sql = """
        INSERT INTO lab_info
        (patient_id, item_name, standard_concept_id, standard_name,
         raw_value, value, unit, specimen, measurement_time, time_precision,
         time_source, abnormal_flag, reference_range, source_text,
         event_type, section_name, confidence, loinc_code, loinc_title)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """
        self.cursor.execute(sql, (
            patient_id,
            row.get("指标名称", ""),
            row.get("标准概念ID", ""),
            row.get("标准名称", ""),
            row.get("原始值", ""),
            row.get("数值", ""),
            row.get("单位", ""),
            row.get("样本类型", ""),
            normalize_mysql_datetime(row.get("检测时间", "")),
            row.get("时间精度", ""),
            row.get("时间来源", ""),
            row.get("异常标记", ""),
            row.get("参考范围", ""),
            row.get("来源片段", ""),
            row.get("事件类型", ""),
            row.get("所属章节", ""),
            row.get("置信度") or None,
            row.get("LOINC编码", ""),
            row.get("LOINC名称", ""),
        ))

    def insert_indicator(
        self,
        patient_id,
        blood_pressure_value,
        detection_time,
        abnormal_level,
        related_diagnosis,
        trend_timestamp,
        measurement_type,
        time_source,
        section_name,
        source_text,
        confidence,
        review_status,
        time_precision="",
        time_text="",
        time_start="",
        time_end="",
        event_type="",
        event_time="",
        relative_time="",
        treatment_stage=""
    ):
        sql = """
        INSERT INTO clinical_indicator
        (patient_id, blood_pressure_value, detection_time, abnormal_level, related_diagnosis,
         measurement_type, treatment_stage, time_source, time_precision, time_text, time_start, time_end,
         event_type, event_time, relative_time, section_name, source_text, confidence, review_status, trend_timestamp)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """
        self.cursor.execute(sql, (
            patient_id,
            blood_pressure_value,
            normalize_mysql_datetime(detection_time),
            abnormal_level,
            related_diagnosis,
            measurement_type,
            treatment_stage,
            time_source,
            time_precision,
            time_text,
            normalize_mysql_datetime(time_start),
            normalize_mysql_datetime(time_end),
            event_type,
            normalize_mysql_datetime(event_time),
            relative_time,
            section_name,
            source_text,
            confidence,
            review_status,
            normalize_mysql_datetime(trend_timestamp)
        ))
