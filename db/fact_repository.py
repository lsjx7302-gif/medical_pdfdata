from db.helpers import normalize_decimal, normalize_mysql_datetime


class FactRepositoryMixin:
    def _replace_v5_fact_tables(self, patient_id, raw, structured_json):
        visit_id = raw.get("visit_internal_id") or structured_json.get("visit_id") or patient_id
        self.ensure_visit_exists(visit_id)

        self.cursor.execute("DELETE FROM `diagnosis` WHERE visit_id=%s", (visit_id,))
        self.cursor.execute("DELETE FROM blood_pressure WHERE visit_id=%s", (visit_id,))
        self.cursor.execute("DELETE FROM medical_event WHERE visit_id=%s", (visit_id,))
        self.cursor.execute("DELETE FROM source_document WHERE visit_id=%s", (visit_id,))

        source_documents = raw.get("source_documents") or []
        if not source_documents:
            source_documents = [{
                "source_document_id": f"SRC-{visit_id}",
                "file_name": structured_json.get("file_name", ""),
                "pdf_path": structured_json.get("pdf_path", ""),
                "document_type": "pdf",
                "raw_text_hash": "",
            }]

        for document in source_documents:
            source_document_id = document.get("source_document_id") or f"SRC-{visit_id}"
            self.cursor.execute(
                """INSERT INTO source_document
                   (source_document_id, patient_id, visit_id, file_name, pdf_path,
                    document_type, raw_text_hash)
                   VALUES (%s, %s, %s, %s, %s, %s, %s)
                   ON DUPLICATE KEY UPDATE
                     patient_id=VALUES(patient_id), visit_id=VALUES(visit_id),
                     file_name=VALUES(file_name), pdf_path=VALUES(pdf_path),
                     document_type=VALUES(document_type), raw_text_hash=VALUES(raw_text_hash)""",
                (
                    source_document_id,
                    patient_id,
                    visit_id,
                    document.get("file_name", structured_json.get("file_name", "")),
                    document.get("pdf_path", structured_json.get("pdf_path", "")),
                    document.get("document_type", "pdf"),
                    document.get("raw_text_hash", ""),
                )
            )

        for event in raw.get("medical_events") or []:
            if not isinstance(event, dict):
                continue
            self.cursor.execute(
                """INSERT INTO medical_event
                   (event_id, patient_id, visit_id, event_type, event_title,
                    event_start_time, event_end_time, time_precision, department,
                    doctor, page_start, page_end, source_document_id, source_start,
                    source_end, raw_text, confidence)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                   ON DUPLICATE KEY UPDATE
                     patient_id=VALUES(patient_id),
                     visit_id=VALUES(visit_id),
                     event_type=VALUES(event_type),
                     event_title=VALUES(event_title),
                     event_start_time=VALUES(event_start_time),
                     event_end_time=VALUES(event_end_time),
                     time_precision=VALUES(time_precision),
                     department=VALUES(department),
                     doctor=VALUES(doctor),
                     page_start=VALUES(page_start),
                     page_end=VALUES(page_end),
                     source_document_id=VALUES(source_document_id),
                     source_start=VALUES(source_start),
                     source_end=VALUES(source_end),
                     raw_text=VALUES(raw_text),
                     confidence=VALUES(confidence)""",
                (
                    event.get("event_id"),
                    patient_id,
                    visit_id,
                    event.get("event_type", ""),
                    event.get("event_title", ""),
                    normalize_mysql_datetime(event.get("event_start_time")),
                    normalize_mysql_datetime(event.get("event_end_time")),
                    event.get("time_precision", ""),
                    event.get("department", ""),
                    event.get("doctor", ""),
                    event.get("page_start"),
                    event.get("page_end"),
                    event.get("source_document_id"),
                    event.get("source_start"),
                    event.get("source_end"),
                    event.get("raw_text", ""),
                    normalize_decimal(event.get("confidence")),
                )
            )

        for bp in raw.get("blood_pressures") or []:
            if not isinstance(bp, dict):
                continue
            self.cursor.execute(
                """INSERT INTO blood_pressure
                   (bp_id, patient_id, visit_id, event_id, systolic, diastolic,
                    unit, measurement_time, measurement_time_text, time_precision,
                    record_time, record_time_text, time_source, time_confidence, event_type, department,
                    source_document, page_number, source_text, confidence,
                    duplicate_group_id, is_duplicate, measurement_type, review_status,
                    original_measurement_time, original_value, original_time_source,
                    original_time_precision, original_measurement_type,
                    original_event_type, original_review_status, correction_source,
                    is_manually_corrected)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                   ON DUPLICATE KEY UPDATE
                     patient_id=VALUES(patient_id),
                     visit_id=VALUES(visit_id),
                     event_id=VALUES(event_id),
                     systolic=VALUES(systolic),
                     diastolic=VALUES(diastolic),
                     unit=VALUES(unit),
                     measurement_time=VALUES(measurement_time),
                     measurement_time_text=VALUES(measurement_time_text),
                     record_time=VALUES(record_time),
                     record_time_text=VALUES(record_time_text),
                     time_precision=VALUES(time_precision),
                     time_source=VALUES(time_source),
                     time_confidence=VALUES(time_confidence),
                     event_type=VALUES(event_type),
                     department=VALUES(department),
                     source_document=VALUES(source_document),
                     page_number=VALUES(page_number),
                     source_text=VALUES(source_text),
                     confidence=VALUES(confidence),
                     duplicate_group_id=VALUES(duplicate_group_id),
                     is_duplicate=VALUES(is_duplicate),
                     measurement_type=VALUES(measurement_type),
                     review_status=VALUES(review_status),
                     original_measurement_time=VALUES(original_measurement_time),
                     original_value=VALUES(original_value),
                     original_time_source=VALUES(original_time_source),
                     original_time_precision=VALUES(original_time_precision),
                     original_measurement_type=VALUES(original_measurement_type),
                     original_event_type=VALUES(original_event_type),
                     original_review_status=VALUES(original_review_status),
                     correction_source=VALUES(correction_source),
                     is_manually_corrected=VALUES(is_manually_corrected)""",
                (
                    bp.get("bp_id"),
                    patient_id,
                    visit_id,
                    bp.get("event_id") or None,
                    bp.get("systolic", ""),
                    bp.get("diastolic", ""),
                    bp.get("unit", "mmHg"),
                    normalize_mysql_datetime(bp.get("measurement_time")),
                    bp.get("measurement_time", ""),
                    bp.get("time_precision", ""),
                    normalize_mysql_datetime(bp.get("record_time")),
                    bp.get("record_time", ""),
                    bp.get("time_source", ""),
                    normalize_decimal(bp.get("time_confidence")),
                    bp.get("event_type", ""),
                    bp.get("department", ""),
                    bp.get("source_document_id", ""),
                    bp.get("page_number"),
                    bp.get("source_text", ""),
                    normalize_decimal(bp.get("confidence")),
                    bp.get("duplicate_group_id", ""),
                    int(bool(bp.get("is_duplicate"))),
                    bp.get("measurement_type", ""),
                    bp.get("review_status", ""),
                    normalize_mysql_datetime(bp.get("original_measurement_time")),
                    bp.get("original_value", ""),
                    bp.get("original_time_source", ""),
                    bp.get("original_time_precision", ""),
                    bp.get("original_measurement_type", ""),
                    bp.get("original_event_type", ""),
                    bp.get("original_review_status", ""),
                    bp.get("correction_source", ""),
                    int(bool(bp.get("is_manually_corrected"))),
                )
            )

        for diagnosis in raw.get("diagnosis_facts") or []:
            if not isinstance(diagnosis, dict):
                continue
            self.cursor.execute(
                """INSERT INTO `diagnosis`
                   (diagnosis_id, patient_id, visit_id, event_id, raw_diagnosis,
                    normalized_diagnosis, diagnosis_code, diagnosis_status,
                    diagnosis_type, diagnosis_time, diagnosis_time_text,
                    time_precision, department, event_type, evidence_text,
                    page_number, time_source, confidence, duplicate_group_id,
                    is_duplicate, is_noise)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                   ON DUPLICATE KEY UPDATE
                     patient_id=VALUES(patient_id),
                     visit_id=VALUES(visit_id),
                     event_id=VALUES(event_id),
                     raw_diagnosis=VALUES(raw_diagnosis),
                     normalized_diagnosis=VALUES(normalized_diagnosis),
                     diagnosis_code=VALUES(diagnosis_code),
                     diagnosis_status=VALUES(diagnosis_status),
                     diagnosis_type=VALUES(diagnosis_type),
                     diagnosis_time=VALUES(diagnosis_time),
                     diagnosis_time_text=VALUES(diagnosis_time_text),
                     time_precision=VALUES(time_precision),
                     department=VALUES(department),
                     event_type=VALUES(event_type),
                     evidence_text=VALUES(evidence_text),
                     page_number=VALUES(page_number),
                     time_source=VALUES(time_source),
                     confidence=VALUES(confidence),
                     duplicate_group_id=VALUES(duplicate_group_id),
                     is_duplicate=VALUES(is_duplicate),
                     is_noise=VALUES(is_noise)""",
                (
                    diagnosis.get("diagnosis_id"),
                    patient_id,
                    visit_id,
                    diagnosis.get("event_id") or None,
                    diagnosis.get("raw_diagnosis", ""),
                    diagnosis.get("normalized_diagnosis", ""),
                    diagnosis.get("diagnosis_code", ""),
                    diagnosis.get("diagnosis_status", ""),
                    diagnosis.get("diagnosis_type", ""),
                    normalize_mysql_datetime(diagnosis.get("diagnosis_time")),
                    diagnosis.get("diagnosis_time", ""),
                    diagnosis.get("time_precision", ""),
                    diagnosis.get("department", ""),
                    diagnosis.get("event_type", ""),
                    diagnosis.get("evidence_text", ""),
                    diagnosis.get("page_number"),
                    diagnosis.get("time_source", ""),
                    normalize_decimal(diagnosis.get("confidence")),
                    diagnosis.get("duplicate_group_id", ""),
                    int(bool(diagnosis.get("is_duplicate"))),
                    int(bool(diagnosis.get("is_noise"))),
                )
            )

        self.conn.commit()
