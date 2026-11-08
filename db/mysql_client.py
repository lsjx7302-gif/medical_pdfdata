import json
import re
from datetime import datetime

import pymysql
from config.settings import get_env
from core.extraction.blood_pressure import is_reference_blood_pressure
from core.reporting.bp_rows import result_to_bp_rows
from core.reporting.diagnosis_rows import result_to_diagnosis_rows
from core.reporting.lab_rows import result_to_lab_rows
from core.knowledge.terminology import (
    TerminologyService,
    clean_term_candidate,
    is_clean_term_candidate,
    is_plausible_unmapped_term,
    normalize_term,
)


class MySQLClient:

    def __init__(self, initialize=True):
        self.conn = pymysql.connect(
            host=get_env("MEDICAL_DB_HOST", "localhost"),
            port=int(get_env("MEDICAL_DB_PORT", "3306")),
            user=get_env("MEDICAL_DB_USER", "root"),
            password=get_env("MEDICAL_DB_PASSWORD", "root"),
            charset="utf8mb4"
        )
        self.cursor = self.conn.cursor()

        # 新环境首次运行：数据库不存在时先建库，再切换过去。
        # API 只读查询传 initialize=False，跳过建表和术语同步。
        if initialize:
            self.cursor.execute(
                "CREATE DATABASE IF NOT EXISTS medical CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
            )
            self.conn.commit()
        self.conn.select_db("medical")

        if initialize:
            self.ensure_tables()

    # =========================
    # 0️⃣ 确保基础表存在
    # =========================
    def ensure_tables(self):
        self.cursor.execute("""
        CREATE TABLE IF NOT EXISTS visit (
            visit_id VARCHAR(100) PRIMARY KEY,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
        """)

        self.cursor.execute("""
        CREATE TABLE IF NOT EXISTS medical_record (
            id BIGINT AUTO_INCREMENT PRIMARY KEY,
            visit_id VARCHAR(100) NOT NULL,
            raw_text LONGTEXT,
            structured_json LONGTEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            INDEX idx_visit_id (visit_id),
            INDEX idx_medical_record_created (created_at),
            CONSTRAINT fk_medical_record_visit
                FOREIGN KEY (visit_id) REFERENCES visit(visit_id)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
        """)

        self.cursor.execute("""
        CREATE TABLE IF NOT EXISTS patient_info (
            patient_id VARCHAR(100) PRIMARY KEY,
            gender VARCHAR(20),
            age VARCHAR(50),
            masked_name VARCHAR(100),
            masked_identifier VARCHAR(100),
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
        """)

        self.cursor.execute("""
        CREATE TABLE IF NOT EXISTS diagnosis_info (
            diagnosis_id BIGINT AUTO_INCREMENT PRIMARY KEY,
            patient_id VARCHAR(100) NOT NULL,
            disease_name VARCHAR(255),
            icd11_code VARCHAR(500),
            icd11_title VARCHAR(500),
            department VARCHAR(100),
            diagnosis_time DATETIME NULL,
            diagnosis_type VARCHAR(50),
            certainty VARCHAR(50),
            time_source VARCHAR(100),
            source_section VARCHAR(100),
            event_type VARCHAR(100),
            diagnosis_basis TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            INDEX idx_patient_id (patient_id),
            INDEX idx_diagnosis_time (diagnosis_time),
            CONSTRAINT fk_diagnosis_patient
                FOREIGN KEY (patient_id) REFERENCES patient_info(patient_id)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
        """)

        self.cursor.execute("""
        CREATE TABLE IF NOT EXISTS lab_info (
            lab_id BIGINT AUTO_INCREMENT PRIMARY KEY,
            patient_id VARCHAR(100) NOT NULL,
            item_name VARCHAR(255),
            standard_concept_id VARCHAR(100),
            standard_name VARCHAR(255),
            loinc_code VARCHAR(20),
            loinc_title VARCHAR(255),
            raw_value VARCHAR(255),
            value VARCHAR(100),
            unit VARCHAR(50),
            specimen VARCHAR(50),
            measurement_time DATETIME NULL,
            time_precision VARCHAR(50),
            time_source VARCHAR(100),
            abnormal_flag VARCHAR(20),
            reference_range VARCHAR(100),
            source_text TEXT,
            event_type VARCHAR(100),
            section_name VARCHAR(100),
            confidence DECIMAL(4,3),
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            INDEX idx_lab_patient (patient_id),
            INDEX idx_lab_time (measurement_time),
            CONSTRAINT fk_lab_patient
                FOREIGN KEY (patient_id) REFERENCES patient_info(patient_id)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
        """)

        self.cursor.execute("""
        CREATE TABLE IF NOT EXISTS loinc_concept (
            loinc_num VARCHAR(20) NOT NULL,
            release_version VARCHAR(10) NOT NULL,
            component TEXT,
            property TEXT,
            time_aspct TEXT,
            system_name TEXT,
            scale_typ TEXT,
            method_typ TEXT,
            loinc_class TEXT,
            version_last_changed VARCHAR(20),
            chng_type VARCHAR(20),
            definition_description TEXT,
            status VARCHAR(20),
            consumer_name TEXT,
            class_type VARCHAR(20),
            formula TEXT,
            example_answers TEXT,
            survey_question_text TEXT,
            survey_question_source TEXT,
            units_required VARCHAR(10),
            related_names TEXT,
            short_name TEXT,
            order_obs VARCHAR(20),
            hl7_field_subfield_id TEXT,
            external_copyright_notice TEXT,
            example_units VARCHAR(100),
            long_common_name TEXT,
            example_ucum_units VARCHAR(100),
            status_reason TEXT,
            status_text TEXT,
            change_reason_public TEXT,
            common_test_rank INT NULL,
            common_order_rank INT NULL,
            hl7_attachment_structure TEXT,
            external_copyright_link TEXT,
            panel_type VARCHAR(20),
            ask_at_order_entry TEXT,
            associated_observations TEXT,
            version_first_released VARCHAR(20),
            valid_hl7_attachment_request VARCHAR(20),
            display_name TEXT,
            imported_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (loinc_num, release_version),
            INDEX idx_loinc_release (release_version),
            INDEX idx_loinc_status (status),
            INDEX idx_loinc_system (system_name(100)),
            INDEX idx_loinc_component (component(100)),
            INDEX idx_loinc_long_name (long_common_name(100))
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
        """)

        self.cursor.execute("""
        CREATE TABLE IF NOT EXISTS loinc_map_to (
            release_version VARCHAR(10) NOT NULL,
            old_code VARCHAR(20) NOT NULL,
            new_code VARCHAR(20) NOT NULL,
            comment_text TEXT,
            PRIMARY KEY (release_version, old_code, new_code),
            INDEX idx_loinc_map_old (old_code)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
        """)

        self.cursor.execute("""
        CREATE TABLE IF NOT EXISTS loinc_zh_cn (
            loinc_num VARCHAR(20) NOT NULL,
            release_version VARCHAR(10) NOT NULL,
            component TEXT,
            property TEXT,
            time_aspct TEXT,
            system_name TEXT,
            scale_typ TEXT,
            method_typ TEXT,
            loinc_class TEXT,
            short_name TEXT,
            long_common_name TEXT,
            related_names TEXT,
            display_name TEXT,
            PRIMARY KEY (loinc_num, release_version)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
        """)

        self.cursor.execute("""
        CREATE TABLE IF NOT EXISTS loinc_universal_lab_orders (
            loinc_num VARCHAR(20) NOT NULL,
            release_version VARCHAR(10) NOT NULL,
            long_common_name TEXT,
            order_obs VARCHAR(20),
            PRIMARY KEY (loinc_num, release_version)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
        """)

        self.cursor.execute("""
        CREATE TABLE IF NOT EXISTS loinc_release (
            release_version VARCHAR(10) PRIMARY KEY,
            released_on DATE NULL,
            source_dir TEXT,
            concept_count INT,
            map_to_count INT,
            zh_cn_count INT,
            universal_count INT,
            imported_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
        """)

        self.cursor.execute("""
        CREATE TABLE IF NOT EXISTS clinical_indicator (
            indicator_id BIGINT AUTO_INCREMENT PRIMARY KEY,
            patient_id VARCHAR(100) NOT NULL,
            blood_pressure_value VARCHAR(100),
            detection_time DATETIME NULL,
            abnormal_level VARCHAR(50),
            related_diagnosis VARCHAR(255),
            measurement_type VARCHAR(50),
            treatment_stage VARCHAR(50),
            time_source VARCHAR(100),
            time_precision VARCHAR(50),
            time_text VARCHAR(100),
            time_start DATETIME NULL,
            time_end DATETIME NULL,
            event_type VARCHAR(50),
            event_time DATETIME NULL,
            relative_time VARCHAR(100),
            section_name VARCHAR(100),
            source_text TEXT,
            confidence DECIMAL(4,3),
            review_status VARCHAR(50),
            trend_timestamp DATETIME NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            INDEX idx_patient_id (patient_id),
            INDEX idx_trend_timestamp (trend_timestamp),
            CONSTRAINT fk_indicator_patient
                FOREIGN KEY (patient_id) REFERENCES patient_info(patient_id)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
        """)

        self.cursor.execute("""
        CREATE TABLE IF NOT EXISTS source_document (
            source_document_id VARCHAR(100) PRIMARY KEY,
            patient_id VARCHAR(100) NOT NULL,
            visit_id VARCHAR(100) NOT NULL,
            file_name VARCHAR(255),
            pdf_path VARCHAR(1000),
            document_type VARCHAR(50),
            raw_text_hash VARCHAR(100),
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            INDEX idx_source_patient (patient_id),
            INDEX idx_source_visit (visit_id),
            CONSTRAINT fk_source_document_patient
                FOREIGN KEY (patient_id) REFERENCES patient_info(patient_id),
            CONSTRAINT fk_source_document_visit
                FOREIGN KEY (visit_id) REFERENCES visit(visit_id)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
        """)

        self.cursor.execute("""
        CREATE TABLE IF NOT EXISTS medical_event (
            event_id VARCHAR(100) PRIMARY KEY,
            patient_id VARCHAR(100) NOT NULL,
            visit_id VARCHAR(100) NOT NULL,
            event_type VARCHAR(100),
            event_title VARCHAR(255),
            event_start_time DATETIME NULL,
            event_end_time DATETIME NULL,
            time_precision VARCHAR(50),
            department VARCHAR(100),
            doctor VARCHAR(100),
            page_start INT NULL,
            page_end INT NULL,
            source_document_id VARCHAR(100),
            source_start INT NULL,
            source_end INT NULL,
            raw_text LONGTEXT,
            confidence DECIMAL(5,3),
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            INDEX idx_event_patient (patient_id),
            INDEX idx_event_visit_time (visit_id, event_start_time),
            INDEX idx_event_type (event_type),
            CONSTRAINT fk_medical_event_patient
                FOREIGN KEY (patient_id) REFERENCES patient_info(patient_id),
            CONSTRAINT fk_medical_event_visit
                FOREIGN KEY (visit_id) REFERENCES visit(visit_id),
            CONSTRAINT fk_medical_event_source
                FOREIGN KEY (source_document_id) REFERENCES source_document(source_document_id)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
        """)

        self.cursor.execute("""
        CREATE TABLE IF NOT EXISTS blood_pressure (
            bp_id VARCHAR(100) PRIMARY KEY,
            patient_id VARCHAR(100) NOT NULL,
            visit_id VARCHAR(100) NOT NULL,
            event_id VARCHAR(100),
            systolic VARCHAR(50),
            diastolic VARCHAR(50),
            unit VARCHAR(20),
            measurement_time DATETIME NULL,
            measurement_time_text VARCHAR(100),
            record_time DATETIME NULL,
            record_time_text VARCHAR(100),
            time_precision VARCHAR(50),
            time_source VARCHAR(100),
            time_confidence DECIMAL(5,3),
            event_type VARCHAR(100),
            department VARCHAR(100),
            source_document VARCHAR(100),
            page_number INT NULL,
            source_text TEXT,
            confidence DECIMAL(5,3),
            duplicate_group_id VARCHAR(100),
            is_duplicate TINYINT(1) NOT NULL DEFAULT 0,
            measurement_type VARCHAR(100),
            review_status VARCHAR(100),
            original_measurement_time DATETIME NULL,
            original_value VARCHAR(100),
            original_time_source VARCHAR(100),
            original_time_precision VARCHAR(50),
            original_measurement_type VARCHAR(100),
            original_event_type VARCHAR(100),
            original_review_status VARCHAR(100),
            correction_source VARCHAR(255),
            is_manually_corrected TINYINT(1) NOT NULL DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            INDEX idx_bp_patient_time (patient_id, measurement_time),
            INDEX idx_bp_visit_time (visit_id, measurement_time),
            INDEX idx_bp_duplicate (duplicate_group_id, is_duplicate),
            CONSTRAINT fk_bp_patient
                FOREIGN KEY (patient_id) REFERENCES patient_info(patient_id),
            CONSTRAINT fk_bp_visit
                FOREIGN KEY (visit_id) REFERENCES visit(visit_id),
            CONSTRAINT fk_bp_event
                FOREIGN KEY (event_id) REFERENCES medical_event(event_id)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
        """)

        self.cursor.execute("""
        CREATE TABLE IF NOT EXISTS `diagnosis` (
            diagnosis_id VARCHAR(100) PRIMARY KEY,
            patient_id VARCHAR(100) NOT NULL,
            visit_id VARCHAR(100) NOT NULL,
            event_id VARCHAR(100),
            raw_diagnosis VARCHAR(500),
            normalized_diagnosis VARCHAR(500),
            diagnosis_code VARCHAR(100),
            diagnosis_status VARCHAR(50),
            diagnosis_type VARCHAR(100),
            diagnosis_time DATETIME NULL,
            diagnosis_time_text VARCHAR(100),
            time_precision VARCHAR(50),
            department VARCHAR(100),
            event_type VARCHAR(100),
            evidence_text TEXT,
            page_number INT NULL,
            time_source VARCHAR(100),
            confidence DECIMAL(5,3),
            duplicate_group_id VARCHAR(100),
            is_duplicate TINYINT(1) NOT NULL DEFAULT 0,
            is_noise TINYINT(1) NOT NULL DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            INDEX idx_diag_patient_time (patient_id, diagnosis_time),
            INDEX idx_diag_visit_time (visit_id, diagnosis_time),
            INDEX idx_diag_status_type (diagnosis_status, diagnosis_type),
            INDEX idx_diag_duplicate (duplicate_group_id, is_duplicate),
            INDEX idx_diag_noise (is_noise),
            CONSTRAINT fk_diagnosis_v5_patient
                FOREIGN KEY (patient_id) REFERENCES patient_info(patient_id),
            CONSTRAINT fk_diagnosis_v5_visit
                FOREIGN KEY (visit_id) REFERENCES visit(visit_id),
            CONSTRAINT fk_diagnosis_v5_event
                FOREIGN KEY (event_id) REFERENCES medical_event(event_id)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
        """)

        self.cursor.execute("""
        CREATE TABLE IF NOT EXISTS terminology_version (
            version_id VARCHAR(50) PRIMARY KEY,
            system_versions LONGTEXT,
            status VARCHAR(20) NOT NULL DEFAULT 'active',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
        """)
        self.cursor.execute("""
        CREATE TABLE IF NOT EXISTS terminology_concept (
            concept_id VARCHAR(100) NOT NULL,
            term_type VARCHAR(50) NOT NULL,
            preferred_name VARCHAR(255) NOT NULL,
            definition_text TEXT,
            terminology_version VARCHAR(50) NOT NULL,
            active TINYINT(1) NOT NULL DEFAULT 1,
            PRIMARY KEY (concept_id, terminology_version),
            INDEX idx_concept_type_name (term_type, preferred_name)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
        """)
        self.cursor.execute("""
        CREATE TABLE IF NOT EXISTS terminology_concept_code (
            concept_code_id BIGINT AUTO_INCREMENT PRIMARY KEY,
            concept_id VARCHAR(100) NOT NULL,
            terminology_version VARCHAR(50) NOT NULL,
            code_system VARCHAR(50) NOT NULL,
            code_value VARCHAR(100) NOT NULL,
            code_version VARCHAR(50) NOT NULL,
            equivalence VARCHAR(30) NOT NULL DEFAULT 'related',
            preferred TINYINT(1) NOT NULL DEFAULT 0,
            UNIQUE KEY uq_external_code
                (concept_id, terminology_version, code_system, code_value, code_version),
            INDEX idx_external_code (code_system, code_value, code_version),
            CONSTRAINT fk_code_concept
                FOREIGN KEY (concept_id, terminology_version)
                REFERENCES terminology_concept(concept_id, terminology_version)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
        """)
        self.cursor.execute("""
        CREATE TABLE IF NOT EXISTS terminology_description (
            description_id VARCHAR(100) NOT NULL,
            concept_id VARCHAR(100) NOT NULL,
            terminology_version VARCHAR(50) NOT NULL,
            term_text VARCHAR(255) NOT NULL,
            normalized_term VARCHAR(255) NOT NULL,
            description_type VARCHAR(30) NOT NULL,
            language_code VARCHAR(20) NOT NULL,
            source_name VARCHAR(100),
            status VARCHAR(20) NOT NULL DEFAULT 'active',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (description_id, terminology_version),
            INDEX idx_description_lookup
                (normalized_term, language_code, status),
            INDEX idx_description_concept
                (concept_id, terminology_version),
            CONSTRAINT fk_description_concept
                FOREIGN KEY (concept_id, terminology_version)
                REFERENCES terminology_concept(concept_id, terminology_version)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
        """)
        self.cursor.execute("""
        CREATE TABLE IF NOT EXISTS terminology_rule (
            rule_id VARCHAR(100) NOT NULL,
            term_type VARCHAR(50),
            pattern_text VARCHAR(500) NOT NULL,
            replacement_text VARCHAR(500),
            terminology_version VARCHAR(50) NOT NULL,
            active TINYINT(1) NOT NULL DEFAULT 1,
            PRIMARY KEY (rule_id, terminology_version)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
        """)
        self.cursor.execute("""
        CREATE TABLE IF NOT EXISTS terminology_mapping (
            mapping_id BIGINT AUTO_INCREMENT PRIMARY KEY,
            patient_id VARCHAR(100) NOT NULL,
            source_field VARCHAR(50),
            raw_term VARCHAR(500) NOT NULL,
            normalized_term VARCHAR(500),
            term_type VARCHAR(50),
            concept_id VARCHAR(100),
            confidence DECIMAL(6,5) NOT NULL,
            decision VARCHAR(30) NOT NULL,
            match_evidence LONGTEXT,
            terminology_version VARCHAR(50) NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            INDEX idx_mapping_patient (patient_id),
            INDEX idx_mapping_decision (decision, confidence),
            CONSTRAINT fk_mapping_patient
                FOREIGN KEY (patient_id) REFERENCES patient_info(patient_id),
            CONSTRAINT fk_mapping_concept
                FOREIGN KEY (concept_id, terminology_version)
                REFERENCES terminology_concept(concept_id, terminology_version)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
        """)
        self.cursor.execute("""
        CREATE TABLE IF NOT EXISTS diagnosis_code_mapping (
            code_mapping_id BIGINT AUTO_INCREMENT PRIMARY KEY,
            patient_id VARCHAR(100) NOT NULL,
            source_field VARCHAR(50),
            raw_diagnosis VARCHAR(500) NOT NULL,
            normalized_diagnosis VARCHAR(500),
            local_concept_id VARCHAR(100),
            icd11_code VARCHAR(100),
            icd11_title VARCHAR(255),
            icd11_uri VARCHAR(500),
            icd11_foundation_uri VARCHAR(500),
            icd11_release_id VARCHAR(50),
            icd11_linearization VARCHAR(50),
            icd11_match_score DECIMAL(8,6),
            confidence DECIMAL(6,5),
            decision VARCHAR(30) NOT NULL,
            evidence_json LONGTEXT,
            terminology_version VARCHAR(50),
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            INDEX idx_diag_code_patient (patient_id),
            INDEX idx_diag_icd11_code (icd11_code),
            INDEX idx_diag_code_decision (decision, confidence),
            CONSTRAINT fk_diag_code_patient
                FOREIGN KEY (patient_id) REFERENCES patient_info(patient_id)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
        """)
        self.cursor.execute("""
        CREATE TABLE IF NOT EXISTS terminology_review (
            review_id BIGINT AUTO_INCREMENT PRIMARY KEY,
            mapping_id BIGINT NOT NULL,
            status VARCHAR(30) NOT NULL DEFAULT 'pending',
            reviewer VARCHAR(100),
            selected_concept_id VARCHAR(100),
            selected_terminology_version VARCHAR(50),
            comment_text TEXT,
            reviewed_at DATETIME NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            INDEX idx_review_status (status, created_at),
            CONSTRAINT fk_review_mapping
                FOREIGN KEY (mapping_id) REFERENCES terminology_mapping(mapping_id)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
        """)
        # 人工审核结论的全局沉淀：按术语（而不是患者）复用。
        # 同一术语在新患者上再次出现时，先查这张表，不再重复进入审核队列。
        self.cursor.execute("""
        CREATE TABLE IF NOT EXISTS terminology_learned (
            learned_id BIGINT AUTO_INCREMENT PRIMARY KEY,
            raw_term VARCHAR(500) NOT NULL,
            normalized_term VARCHAR(500) NOT NULL,
            match_key VARCHAR(500) NOT NULL,
            term_type VARCHAR(50) NOT NULL,
            concept_id VARCHAR(100),
            decision VARCHAR(30) NOT NULL,
            terminology_version VARCHAR(50) NOT NULL,
            reviewer VARCHAR(100),
            source_review_id BIGINT,
            source_mapping_id BIGINT,
            comment_text TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
            UNIQUE KEY uq_learned_term (term_type, match_key, terminology_version),
            INDEX idx_learned_decision (decision),
            CONSTRAINT fk_learned_concept
                FOREIGN KEY (concept_id, terminology_version)
                REFERENCES terminology_concept(concept_id, terminology_version)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
        """)

        self.conn.commit()
        for sql in [
            "ALTER TABLE clinical_indicator ADD COLUMN measurement_type VARCHAR(50)",
            "ALTER TABLE clinical_indicator ADD COLUMN treatment_stage VARCHAR(50)",
            "ALTER TABLE clinical_indicator ADD COLUMN time_source VARCHAR(100)",
            "ALTER TABLE clinical_indicator ADD COLUMN time_precision VARCHAR(50)",
            "ALTER TABLE clinical_indicator ADD COLUMN time_text VARCHAR(100)",
            "ALTER TABLE clinical_indicator ADD COLUMN time_start DATETIME NULL",
            "ALTER TABLE clinical_indicator ADD COLUMN time_end DATETIME NULL",
            "ALTER TABLE clinical_indicator ADD COLUMN event_type VARCHAR(50)",
            "ALTER TABLE clinical_indicator ADD COLUMN event_time DATETIME NULL",
            "ALTER TABLE clinical_indicator ADD COLUMN relative_time VARCHAR(100)",
            "ALTER TABLE clinical_indicator ADD COLUMN section_name VARCHAR(100)",
            "ALTER TABLE clinical_indicator ADD COLUMN source_text TEXT",
            "ALTER TABLE clinical_indicator ADD COLUMN confidence DECIMAL(4,3)",
            "ALTER TABLE clinical_indicator ADD COLUMN review_status VARCHAR(50)",
            "ALTER TABLE clinical_indicator MODIFY trend_timestamp DATETIME NULL",
            "ALTER TABLE blood_pressure ADD COLUMN record_time DATETIME NULL",
            "ALTER TABLE blood_pressure ADD COLUMN record_time_text VARCHAR(100)",
            "ALTER TABLE blood_pressure ADD COLUMN original_measurement_time DATETIME NULL",
            "ALTER TABLE blood_pressure ADD COLUMN original_value VARCHAR(100)",
            "ALTER TABLE blood_pressure ADD COLUMN original_time_source VARCHAR(100)",
            "ALTER TABLE blood_pressure ADD COLUMN original_time_precision VARCHAR(50)",
            "ALTER TABLE blood_pressure ADD COLUMN original_measurement_type VARCHAR(100)",
            "ALTER TABLE blood_pressure ADD COLUMN original_event_type VARCHAR(100)",
            "ALTER TABLE blood_pressure ADD COLUMN original_review_status VARCHAR(100)",
            "ALTER TABLE blood_pressure ADD COLUMN correction_source VARCHAR(255)",
            "ALTER TABLE blood_pressure ADD COLUMN is_manually_corrected TINYINT(1) NOT NULL DEFAULT 0",
            "ALTER TABLE diagnosis_info ADD COLUMN icd11_code VARCHAR(500)",
            "ALTER TABLE diagnosis_info ADD COLUMN icd11_title VARCHAR(500)",
            "ALTER TABLE diagnosis_info ADD COLUMN department VARCHAR(100)",
            "ALTER TABLE diagnosis_info ADD COLUMN diagnosis_type VARCHAR(50)",
            "ALTER TABLE diagnosis_info ADD COLUMN certainty VARCHAR(50)",
            "ALTER TABLE diagnosis_info ADD COLUMN time_source VARCHAR(100)",
            "ALTER TABLE diagnosis_info ADD COLUMN source_section VARCHAR(100)",
            "ALTER TABLE diagnosis_info ADD COLUMN event_type VARCHAR(100)",
            "ALTER TABLE patient_info ADD COLUMN masked_name VARCHAR(100)",
            "ALTER TABLE terminology_mapping ADD COLUMN icd11_code VARCHAR(100)",
            "ALTER TABLE terminology_mapping ADD COLUMN icd11_title VARCHAR(255)",
            "ALTER TABLE terminology_mapping ADD COLUMN icd11_uri VARCHAR(500)",
            "ALTER TABLE terminology_mapping ADD COLUMN icd11_release_id VARCHAR(50)",
            "ALTER TABLE terminology_mapping ADD INDEX idx_mapping_icd11_code (icd11_code)",
            "ALTER TABLE diagnosis ADD COLUMN is_noise TINYINT(1) NOT NULL DEFAULT 0",
            "ALTER TABLE lab_info ADD COLUMN loinc_code VARCHAR(20)",
            "ALTER TABLE lab_info ADD COLUMN loinc_title VARCHAR(255)",
            "ALTER TABLE medical_record ADD INDEX idx_medical_record_created (created_at)",
        ]:
            try:
                self.cursor.execute(sql)
            except pymysql.err.OperationalError:
                pass
        self.conn.commit()
        self.sync_terminology(TerminologyService())

    def sync_terminology(self, service):
        self.cursor.execute(
            """INSERT INTO terminology_version (version_id, system_versions, status)
               VALUES (%s, %s, 'active')
               ON DUPLICATE KEY UPDATE system_versions=VALUES(system_versions), status='active'""",
            (service.version, json.dumps(service.system_versions, ensure_ascii=False))
        )
        for concept in service.concepts:
            self.cursor.execute(
                """INSERT INTO terminology_concept
                   (concept_id, term_type, preferred_name, definition_text, terminology_version)
                   VALUES (%s, %s, %s, %s, %s)
                   ON DUPLICATE KEY UPDATE
                     term_type=VALUES(term_type), preferred_name=VALUES(preferred_name),
                     definition_text=VALUES(definition_text),
                     terminology_version=VALUES(terminology_version), active=1""",
                (
                    concept["local_concept_id"], concept["term_type"], concept["preferred_name"],
                    concept.get("definition", ""),
                    service.version
                )
            )
            for code in concept.get("external_mappings", []):
                self.cursor.execute(
                    """INSERT INTO terminology_concept_code
                       (concept_id, terminology_version, code_system, code_value,
                        code_version, equivalence, preferred)
                       VALUES (%s, %s, %s, %s, %s, %s, %s)
                       ON DUPLICATE KEY UPDATE
                         equivalence=VALUES(equivalence), preferred=VALUES(preferred)""",
                    (
                        concept["local_concept_id"], service.version,
                        code["system"], code["code"],
                        code.get("version", service.system_versions.get(code["system"], "")),
                        code.get("equivalence", "related"), int(bool(code.get("preferred")))
                    )
                )
            for description in service.concept_descriptions(concept):
                self.cursor.execute(
                    """INSERT INTO terminology_description
                       (description_id, concept_id, terminology_version, term_text,
                        normalized_term, description_type, language_code, source_name, status)
                       VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                       ON DUPLICATE KEY UPDATE
                         concept_id=VALUES(concept_id), term_text=VALUES(term_text),
                         normalized_term=VALUES(normalized_term),
                         description_type=VALUES(description_type),
                         language_code=VALUES(language_code), source_name=VALUES(source_name),
                         status=VALUES(status)""",
                    (
                        description["description_id"], concept["local_concept_id"], service.version,
                        description["term"], normalize_term(description["term"]),
                        description.get("description_type", "synonym"),
                        description.get("language", "zh-CN"),
                        description.get("source", "local"),
                        description.get("status", "active")
                    )
                )
        for rule in service.rules:
            self.cursor.execute(
                """INSERT INTO terminology_rule
                   (rule_id, term_type, pattern_text, replacement_text, terminology_version)
                   VALUES (%s, %s, %s, %s, %s)
                   ON DUPLICATE KEY UPDATE
                     term_type=VALUES(term_type), pattern_text=VALUES(pattern_text),
                     replacement_text=VALUES(replacement_text),
                     terminology_version=VALUES(terminology_version), active=1""",
                (
                    rule["id"], rule.get("term_type"), rule["pattern"],
                    rule.get("replacement", ""), service.version
                )
            )
        self.conn.commit()

    # =========================
    # 1️⃣ 确保 visit 存在（关键）
    # =========================
    def ensure_visit_exists(self, visit_id):

        sql = "SELECT visit_id FROM visit WHERE visit_id=%s"
        self.cursor.execute(sql, (visit_id,))
        res = self.cursor.fetchone()

        if not res:
            insert_sql = """
            INSERT INTO visit (visit_id)
            VALUES (%s)
            """
            self.cursor.execute(insert_sql, (visit_id,))
            self.conn.commit()

    # =========================
    # 2️⃣ 插入医疗记录（核心）
    # =========================
    def insert_record(self, visit_id, raw_text, structured_json, retention_days=None):
        """Archive the full text + JSON for one visit.

        ``retention_days`` semantics:
        - positive: keep one snapshot per visit and purge archives older than N days;
        - 0: do not archive at all (structured tables are still written);
        - negative/None: keep one snapshot per visit, never purge by age.
        """
        # 关键：防止外键错误；即使不存全文，后续事实表也要用到 visit。
        self.ensure_visit_exists(visit_id)

        if retention_days is not None:
            retention_days = int(retention_days)
        if retention_days == 0:
            return False

        # 同一个 visit 只保留最新一次运行的快照。
        self.cursor.execute(
            "DELETE FROM medical_record WHERE visit_id=%s", (visit_id,)
        )
        if retention_days is not None and retention_days > 0:
            self.cursor.execute(
                "DELETE FROM medical_record "
                "WHERE created_at < NOW() - INTERVAL %s DAY",
                (retention_days,),
            )

        sql = """
        INSERT INTO medical_record
        (visit_id, raw_text, structured_json)
        VALUES (%s, %s, %s)
        """

        self.cursor.execute(sql, (
            visit_id,
            raw_text,
            json.dumps(structured_json, ensure_ascii=False)
        ))

        self.conn.commit()
        return True

    def prune_medical_records(self, retention_days):
        """Delete full-text archives outside the retention window.

        Returns the number of deleted rows. Negative values keep everything;
        zero clears the table (use with an explicit confirmation in tools).
        """
        retention_days = int(retention_days)
        if retention_days < 0:
            return 0
        if retention_days == 0:
            self.cursor.execute("DELETE FROM medical_record")
        else:
            self.cursor.execute(
                "DELETE FROM medical_record "
                "WHERE created_at < NOW() - INTERVAL %s DAY",
                (retention_days,),
            )
        deleted = self.cursor.rowcount
        self.conn.commit()
        return deleted

    # =========================
    # 3️⃣ 插入拆分后的结构化表
    # =========================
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

    def insert_terminology_mappings(self, patient_id, mappings):
        seen = set()
        for mapping in mappings or []:
            raw_term = clean_term_candidate(mapping.get("raw_term", ""))
            term_type = mapping.get("term_type", "unknown")
            decision = mapping.get("decision", "unmapped")
            normalized_term = mapping.get("normalized_term") or raw_term
            normalized_key = normalize_term(normalized_term)
            marker = (term_type, normalized_key, mapping.get("terminology_version", ""))
            if marker in seen or not is_clean_term_candidate(raw_term, term_type):
                continue
            if decision == "unmapped" and not is_plausible_unmapped_term(raw_term, term_type):
                continue
            seen.add(marker)
            selected = mapping.get("selected_concept") or {}
            icd11 = mapping.get("icd11_selected") or {}
            evidence = {
                "candidates": mapping.get("candidates", []),
                "applied_rules": mapping.get("applied_rules", []),
                "icd11_selected": mapping.get("icd11_selected"),
                "icd11_candidates": mapping.get("icd11_candidates", []),
                "icd11_lookup": mapping.get("icd11_lookup", {}),
                "icd11_match_verified": selected.get("icd11_match_verified"),
                "icd11_match_score": selected.get("icd11_match_score"),
                "learned_from": mapping.get("learned_from"),
            }

            self.cursor.execute(
                """SELECT mapping_id, decision FROM terminology_mapping
                   WHERE patient_id=%s AND term_type=%s AND normalized_term=%s
                     AND terminology_version=%s
                   ORDER BY mapping_id DESC LIMIT 1""",
                (
                    patient_id, term_type, normalized_term,
                    mapping.get("terminology_version", "")
                )
            )
            existing_mapping = self.cursor.fetchone()
            if existing_mapping:
                mapping_id, existing_decision = existing_mapping
                # A rerun after the concept library grows can upgrade an old
                # needs_review/unmapped row to auto_approved. Refresh that row
                # and close its stale pending review; never overwrite a human
                # decision.
                if (
                    not str(existing_decision or "").startswith("human_")
                    and decision == "auto_approved"
                    and existing_decision != "auto_approved"
                ):
                    self.update_terminology_mapping_result(
                        mapping_id, mapping, raw_term, evidence
                    )
                    self.supersede_pending_reviews_for_mapping(
                        mapping_id, "重跑后该术语已满足自动通过条件"
                    )
                elif term_type == "disease" and icd11.get("code"):
                    self.update_terminology_mapping_icd11(mapping_id, mapping)
                if term_type == "disease" and icd11.get("code"):
                    self.insert_diagnosis_code_mapping(
                        patient_id, mapping, mapping_id
                    )
                continue

            self.cursor.execute(
                """INSERT INTO terminology_mapping
                   (patient_id, source_field, raw_term, normalized_term, term_type,
                    concept_id, confidence, decision, match_evidence, terminology_version,
                    icd11_code, icd11_title, icd11_uri, icd11_release_id)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
                (
                    patient_id, mapping.get("source_field"), raw_term,
                    normalized_term, term_type,
                    selected.get("local_concept_id") or selected.get("concept_id"),
                    mapping.get("confidence", 0),
                    decision,
                    json.dumps(evidence, ensure_ascii=False),
                    mapping.get("terminology_version", ""),
                    icd11.get("code"),
                    icd11.get("title"),
                    icd11.get("linearization_uri"),
                    (mapping.get("icd11_lookup") or {}).get("release_id", ""),
                )
            )
            mapping_id = self.cursor.lastrowid
            if term_type == "disease" and icd11.get("code"):
                self.insert_diagnosis_code_mapping(patient_id, mapping, mapping_id)
            if decision in ("needs_review", "unmapped"):
                self.cursor.execute(
                    "INSERT INTO terminology_review (mapping_id, status) VALUES (%s, 'pending')",
                    (mapping_id,)
                )
        self.supersede_stale_terminology_reviews(patient_id, seen)

    def supersede_stale_terminology_reviews(self, patient_id, current_keys):
        """Close pending reviews the latest run no longer produces.

        terminology_mapping is append-only for traceability, so a rerun after a
        normalization fix would otherwise leave the old term's review in the
        queue forever. ``current_keys`` are the (term type, normalized term,
        version) triples from this run; anything else is marked superseded
        instead of deleted.
        """
        self.cursor.execute(
            """SELECT r.review_id, m.term_type, m.normalized_term,
                      m.terminology_version
               FROM terminology_review r
               JOIN terminology_mapping m ON m.mapping_id=r.mapping_id
               WHERE m.patient_id=%s AND r.status='pending'""",
            (patient_id,)
        )
        stale = [
            review_id
            for review_id, term_type, normalized_term, version in self.cursor.fetchall()
            if (term_type, normalize_term(normalized_term), version) not in current_keys
        ]
        if not stale:
            return
        placeholders = ",".join(["%s"] * len(stale))
        self.cursor.execute(
            f"""UPDATE terminology_review
                SET status='superseded', reviewer='system',
                    comment_text='重跑后该术语不再由当前抽取结果产生或归一化结果已变化',
                    reviewed_at=NOW()
                WHERE review_id IN ({placeholders})""",
            tuple(stale)
        )

    def update_terminology_mapping_result(
        self, mapping_id, mapping, raw_term, evidence
    ):
        """Refresh an existing mapping after a rerun upgrades its decision.

        ``terminology_mapping`` keeps one row per patient/term/version. When a
        concept-library update makes the same term auto-approvable, updating
        that row is preferable to appending a second row for the same key.
        Human decisions are never overwritten by the caller.
        """
        selected = mapping.get("selected_concept") or {}
        icd11 = mapping.get("icd11_selected") or {}
        self.cursor.execute(
            """UPDATE terminology_mapping
               SET source_field=%s, raw_term=%s, concept_id=%s,
                   confidence=%s, decision=%s, match_evidence=%s,
                   icd11_code=%s, icd11_title=%s, icd11_uri=%s,
                   icd11_release_id=%s
               WHERE mapping_id=%s""",
            (
                mapping.get("source_field"),
                raw_term,
                selected.get("local_concept_id") or selected.get("concept_id"),
                mapping.get("confidence", 0),
                mapping.get("decision", "unmapped"),
                json.dumps(evidence, ensure_ascii=False),
                icd11.get("code"),
                icd11.get("title"),
                icd11.get("linearization_uri"),
                (mapping.get("icd11_lookup") or {}).get("release_id", ""),
                mapping_id,
            )
        )

    def supersede_pending_reviews_for_mapping(self, mapping_id, comment):
        if not mapping_id:
            return
        self.cursor.execute(
            """UPDATE terminology_review
               SET status='superseded', reviewer='system',
                   comment_text=%s, reviewed_at=NOW()
               WHERE mapping_id=%s AND status='pending'""",
            (comment, mapping_id)
        )

    def update_terminology_mapping_icd11(self, mapping_id, mapping):
        icd11 = mapping.get("icd11_selected") or {}
        if not mapping_id or not icd11.get("code"):
            return
        selected = mapping.get("selected_concept") or {}
        evidence = {
            "candidates": mapping.get("candidates", []),
            "applied_rules": mapping.get("applied_rules", []),
            "icd11_selected": mapping.get("icd11_selected"),
            "icd11_candidates": mapping.get("icd11_candidates", []),
            "icd11_lookup": mapping.get("icd11_lookup", {}),
            "icd11_match_verified": selected.get("icd11_match_verified"),
            "icd11_match_score": selected.get("icd11_match_score"),
            "learned_from": mapping.get("learned_from"),
        }
        self.cursor.execute(
            """UPDATE terminology_mapping
               SET icd11_code=%s, icd11_title=%s, icd11_uri=%s,
                   icd11_release_id=%s, match_evidence=%s
               WHERE mapping_id=%s""",
            (
                icd11.get("code"),
                icd11.get("title"),
                icd11.get("linearization_uri"),
                (mapping.get("icd11_lookup") or {}).get("release_id", ""),
                json.dumps(evidence, ensure_ascii=False),
                mapping_id,
            )
        )

    def insert_diagnosis_code_mapping(self, patient_id, mapping, mapping_id=None):
        raw_term = clean_term_candidate(mapping.get("raw_term", ""))
        if not raw_term:
            return
        selected = mapping.get("selected_concept") or {}
        icd11 = mapping.get("icd11_selected") or {}
        lookup = mapping.get("icd11_lookup") or {}
        evidence = {
            "terminology_mapping_id": mapping_id,
            "selected_concept": selected,
            "icd11_selected": icd11,
            "icd11_candidates": mapping.get("icd11_candidates", []),
            "icd11_lookup": lookup,
        }
        self.cursor.execute(
            """SELECT code_mapping_id FROM diagnosis_code_mapping
               WHERE patient_id=%s AND normalized_diagnosis=%s
                 AND icd11_code=%s AND icd11_release_id=%s
               LIMIT 1""",
            (
                patient_id,
                mapping.get("normalized_term") or raw_term,
                icd11.get("code", ""),
                lookup.get("release_id", ""),
            )
        )
        if self.cursor.fetchone():
            return
        self.cursor.execute(
            """INSERT INTO diagnosis_code_mapping
               (patient_id, source_field, raw_diagnosis, normalized_diagnosis,
                local_concept_id, icd11_code, icd11_title, icd11_uri,
                icd11_foundation_uri, icd11_release_id, icd11_linearization,
                icd11_match_score, confidence, decision, evidence_json,
                terminology_version)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
            (
                patient_id,
                mapping.get("source_field"),
                raw_term,
                mapping.get("normalized_term") or raw_term,
                selected.get("local_concept_id") or selected.get("concept_id"),
                icd11.get("code"),
                icd11.get("title"),
                icd11.get("linearization_uri"),
                icd11.get("foundation_uri"),
                lookup.get("release_id", ""),
                lookup.get("linearization", ""),
                icd11.get("score"),
                mapping.get("confidence", 0),
                mapping.get("decision", "unmapped"),
                json.dumps(evidence, ensure_ascii=False),
                mapping.get("terminology_version", ""),
            )
        )

    def cleanup_pending_terminology_reviews(self, patient_id):
        self.cursor.execute(
            """SELECT r.review_id, m.raw_term, m.normalized_term, m.term_type,
                      m.decision, m.terminology_version
               FROM terminology_review r
               JOIN terminology_mapping m ON m.mapping_id=r.mapping_id
               WHERE m.patient_id=%s AND r.status='pending'
               ORDER BY r.review_id""",
            (patient_id,)
        )
        seen = set()
        delete_ids = []
        for review_id, raw_term, normalized_term, term_type, decision, version in self.cursor.fetchall():
            cleaned = clean_term_candidate(raw_term)
            marker = (term_type, normalize_term(cleaned), version)
            invalid = not is_clean_term_candidate(cleaned, term_type)
            if decision == "unmapped":
                invalid = invalid or not is_plausible_unmapped_term(cleaned, term_type)
            if invalid or marker in seen:
                delete_ids.append(review_id)
            else:
                seen.add(marker)
        if delete_ids:
            placeholders = ",".join(["%s"] * len(delete_ids))
            self.cursor.execute(
                f"DELETE FROM terminology_review WHERE review_id IN ({placeholders})",
                tuple(delete_ids)
            )

    def list_pending_terminology_reviews(self, limit=100):
        self.cursor.execute(
            """SELECT r.review_id, r.mapping_id, m.patient_id, m.raw_term,
                      m.term_type, m.confidence, m.match_evidence, m.terminology_version
               FROM terminology_review r
               JOIN terminology_mapping m ON m.mapping_id=r.mapping_id
               WHERE r.status='pending'
               ORDER BY m.confidence DESC, r.created_at
               LIMIT %s""",
            (int(limit),)
        )
        return self.cursor.fetchall()

    def review_terminology_mapping(
        self, review_id, reviewer, status, selected_concept_id=None, comment=""
    ):
        if status not in ("approved", "rejected", "corrected"):
            raise ValueError("status must be approved, rejected, or corrected")
        if status == "rejected" and selected_concept_id:
            raise ValueError("rejected review must not select a concept")
        if status == "corrected" and not selected_concept_id:
            raise ValueError("corrected review requires selected_concept_id")
        self.cursor.execute(
            """SELECT r.mapping_id, m.terminology_version, m.term_type,
                      m.normalized_term, m.raw_term, m.concept_id
               FROM terminology_review r
               JOIN terminology_mapping m ON m.mapping_id=r.mapping_id
               WHERE r.review_id=%s AND r.status='pending'""",
            (review_id,)
        )
        row = self.cursor.fetchone()
        if not row:
            raise ValueError("pending review not found")
        (
            mapping_id, terminology_version, term_type,
            normalized_term, raw_term, current_concept_id
        ) = row
        if selected_concept_id:
            self.cursor.execute(
                """SELECT concept_id FROM terminology_concept
                   WHERE concept_id=%s AND terminology_version=%s AND active=1""",
                (selected_concept_id, terminology_version)
            )
            if not self.cursor.fetchone():
                raise ValueError("active terminology concept not found")
        self.cursor.execute(
            """UPDATE terminology_review
               SET status=%s, reviewer=%s, selected_concept_id=%s,
                   selected_terminology_version=%s, comment_text=%s, reviewed_at=NOW()
               WHERE review_id=%s""",
            (
                status, reviewer, selected_concept_id, terminology_version,
                comment, review_id
            )
        )
        decision = "human_approved" if status == "approved" else (
            "human_corrected" if status == "corrected" else "human_rejected"
        )
        self.cursor.execute(
            """UPDATE terminology_mapping
               SET concept_id=COALESCE(%s, concept_id), decision=%s
               WHERE mapping_id=%s""",
            (selected_concept_id, decision, mapping_id)
        )
        # 审核结论同时沉淀为全局知识：下一次同一术语出现时直接复用，
        # 不再为它创建 pending 审核。rejected 行保留拒绝事实，但不带概念。
        learned_concept_id = None if status == "rejected" else (
            selected_concept_id or current_concept_id
        )
        learned_term = normalized_term or raw_term
        term_type = term_type or "unknown"
        self.cursor.execute(
            """INSERT INTO terminology_learned
               (raw_term, normalized_term, match_key, term_type, concept_id,
                decision, terminology_version, reviewer, source_review_id,
                source_mapping_id, comment_text)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
               ON DUPLICATE KEY UPDATE
                   raw_term=VALUES(raw_term),
                   normalized_term=VALUES(normalized_term),
                   concept_id=VALUES(concept_id),
                   decision=VALUES(decision),
                   reviewer=VALUES(reviewer),
                   source_review_id=VALUES(source_review_id),
                   source_mapping_id=VALUES(source_mapping_id),
                   comment_text=VALUES(comment_text),
                   updated_at=CURRENT_TIMESTAMP""",
            (
                raw_term, learned_term, normalize_term(learned_term), term_type,
                learned_concept_id, decision, terminology_version, reviewer,
                review_id, mapping_id, comment,
            )
        )
        self.conn.commit()

    def list_learned_terminology(self):
        """Return all persisted review outcomes, newest last."""
        self.cursor.execute(
            """SELECT raw_term, normalized_term, match_key, term_type, concept_id,
                      decision, terminology_version, reviewer, source_review_id,
                      source_mapping_id, comment_text
               FROM terminology_learned
               ORDER BY learned_id"""
        )
        keys = (
            "raw_term", "normalized_term", "match_key", "term_type", "concept_id",
            "decision", "terminology_version", "reviewer", "source_review_id",
            "source_mapping_id", "comment_text",
        )
        return [dict(zip(keys, row)) for row in self.cursor.fetchall()]

    def list_pending_terminology_rows(self):
        """Return every pending review row with the evidence used to queue it."""
        self.cursor.execute(
            """SELECT r.review_id, m.patient_id, m.source_field, m.raw_term,
                      m.normalized_term, m.term_type, m.confidence, m.decision,
                      m.concept_id, m.match_evidence
               FROM terminology_review r
               JOIN terminology_mapping m ON m.mapping_id=r.mapping_id
               WHERE r.status='pending'
               ORDER BY m.term_type, m.normalized_term, m.patient_id"""
        )
        keys = (
            "review_id", "patient_id", "source_field", "raw_term",
            "normalized_term", "term_type", "confidence", "decision",
            "concept_id", "match_evidence",
        )
        return [dict(zip(keys, row)) for row in self.cursor.fetchall()]

    def count_terminology_mapping_decisions(self):
        """Count mappings that are either auto-approved or still have a review.

        Historical rows stay for traceability but must not inflate the current
        auto-approval / review shares. Rows whose pending review was deleted as
        an invalid/duplicate term are also excluded: no decision is waiting.
        """
        self.cursor.execute(
            """SELECT m.decision, COUNT(*) FROM terminology_mapping m
               WHERE m.decision='auto_approved'
                  OR EXISTS (
                      SELECT 1 FROM terminology_review r
                      WHERE r.mapping_id=m.mapping_id AND r.status<>'superseded'
                  )
               GROUP BY m.decision"""
        )
        return dict(self.cursor.fetchall())

    def count_terminology_mappings(self):
        self.cursor.execute("SELECT COUNT(*) FROM terminology_mapping")
        return self.cursor.fetchone()[0]

    def count_learned_terminology_reuse(self):
        """Mappings whose match came from a persisted human conclusion."""
        # JSON null is not SQL NULL: every row has the key, only reused matches
        # carry an object. Compare the JSON type, not IS NOT NULL.
        self.cursor.execute(
            """SELECT COUNT(*) FROM terminology_mapping
               WHERE JSON_TYPE(JSON_EXTRACT(match_evidence, '$.learned_from')) = 'OBJECT'"""
        )
        return self.cursor.fetchone()[0]

    def list_terminology_mapping_terms(self):
        """Current mapping surfaces, for cross-patient rejection checks."""
        self.cursor.execute(
            """SELECT m.patient_id, m.normalized_term, m.raw_term, m.term_type,
                      m.decision
               FROM terminology_mapping m
               WHERE NOT EXISTS (
                   SELECT 1 FROM terminology_review r
                   WHERE r.mapping_id=m.mapping_id AND r.status='superseded'
               )"""
        )
        keys = ("patient_id", "normalized_term", "raw_term", "term_type", "decision")
        return [dict(zip(keys, row)) for row in self.cursor.fetchall()]

    def list_terminology_concept_terms(self):
        """Active concept names and descriptions for surface-collision checks."""
        self.cursor.execute(
            """SELECT c.concept_id, c.term_type, c.preferred_name,
                      d.term_text, d.normalized_term, d.description_type
               FROM terminology_concept c
               LEFT JOIN terminology_description d
                 ON d.concept_id=c.concept_id
                AND d.terminology_version=c.terminology_version
                AND d.status='active'
               WHERE c.active=1"""
        )
        items = []
        seen = set()
        for (
            concept_id, term_type, preferred,
            term_text, normalized, description_type
        ) in self.cursor.fetchall():
            pairs = [(preferred, normalize_term(preferred), "preferred")]
            if term_text:
                pairs.append((
                    term_text,
                    normalize_term(normalized or term_text),
                    description_type or "",
                ))
            for term, surface, kind in pairs:
                if not term or not surface:
                    continue
                marker = (concept_id, surface)
                if marker in seen:
                    continue
                seen.add(marker)
                items.append({
                    "concept_id": concept_id,
                    "term_type": term_type,
                    "preferred_name": preferred,
                    "term": term,
                    "normalized_term": surface,
                    "description_type": kind,
                })
        return items

    def search_terminology_concepts(self, keyword, limit=20):
        like = f"%{keyword}%"
        self.cursor.execute(
            """SELECT concept_id, term_type, preferred_name
               FROM terminology_concept
               WHERE active=1 AND (preferred_name LIKE %s OR concept_id LIKE %s)
               ORDER BY term_type, concept_id
               LIMIT %s""",
            (like, like, int(limit))
        )
        return self.cursor.fetchall()

    def upsert_patient(self, patient):
        sql = """
        INSERT INTO patient_info (patient_id, gender, age, masked_name, masked_identifier)
        VALUES (%s, %s, %s, %s, %s)
        ON DUPLICATE KEY UPDATE
            gender=VALUES(gender),
            age=VALUES(age),
            masked_name=VALUES(masked_name),
            masked_identifier=VALUES(masked_identifier)
        """
        self.cursor.execute(sql, (
            patient["patient_id"],
            patient["gender"],
            patient["age"],
            patient["masked_name"],
            patient["masked_identifier"]
        ))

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

    # =========================
    # 4️⃣ 可选：关闭连接
    # =========================
    def close(self):
        self.cursor.close()
        self.conn.close()


def normalize_mysql_datetime(value):
    """Return a MySQL-safe datetime string or None; never return an empty string."""
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d %H:%M:%S")
    text = str(value).strip()
    if not text:
        return None
    for date_format in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            parsed = datetime.strptime(text, date_format)
            return parsed.strftime("%Y-%m-%d %H:%M:%S")
        except ValueError:
            continue
    return None


def normalize_decimal(value):
    if value in (None, ""):
        return None
    try:
        return round(float(value), 3)
    except (TypeError, ValueError):
        return None


def ensure_icd11_normalized_terms(raw):
    mappings = raw.get("normalized_terms", []) or []
    disease_mappings = [
        mapping for mapping in mappings
        if isinstance(mapping, dict) and mapping.get("term_type") == "disease"
    ]
    if disease_mappings and all("icd11_selected" in mapping for mapping in disease_mappings):
        return mappings
    if not raw.get("diagnoses") and not raw.get("diagnosis"):
        return mappings
    refreshed = TerminologyService().normalize_extraction(raw)
    raw["normalized_terms"] = refreshed
    return refreshed


def extract_first_datetime(text):
    if not text:
        return None

    patterns = [
        r"(\d{4})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*日(?:\s*(\d{1,2})\s*时\s*(\d{1,2})\s*分?)?",
        r"(\d{4})[-/](\d{1,2})[-/](\d{1,2})(?:\s+(\d{1,2}):(\d{1,2})(?::\d{1,2})?)?"
    ]

    for pattern in patterns:
        match = re.search(pattern, text)
        if not match:
            continue

        year, month, day = [int(match.group(i)) for i in range(1, 4)]
        hour = int(match.group(4) or 0)
        minute = int(match.group(5) or 0)
        try:
            return datetime(year, month, day, hour, minute).strftime("%Y-%m-%d %H:%M:%S")
        except ValueError:
            return None

    return None


def pick_related_diagnosis(diagnoses):
    if not diagnoses:
        return ""

    for diagnosis in diagnoses:
        name = diagnosis.get("disease_name", "")
        if "高血压" in name:
            return name

    # Do not attach a blood-pressure reading to an unrelated first diagnosis.
    # Only an explicit hypertension diagnosis is meaningful here.
    return ""


def format_bp_value(bp):
    if not isinstance(bp, dict):
        return ""
    systolic = bp.get("systolic", "")
    diastolic = bp.get("diastolic", "")
    if not systolic or not diastolic:
        return ""
    return f"{systolic}/{diastolic}mmHg"


def max_number(value):
    nums = [int(x) for x in re.findall(r"\d{2,3}", str(value))]
    return max(nums) if nums else 0


def bp_abnormal_level(bp):
    systolic = max_number(bp.get("systolic", ""))
    diastolic = max_number(bp.get("diastolic", ""))

    if systolic >= 180 or diastolic >= 120:
        return "危急"
    if systolic >= 140 or diastolic >= 90:
        return "高"
    if systolic >= 130 or diastolic >= 80:
        return "偏高"
    if systolic < 90 or diastolic < 60:
        return "偏低"
    return "正常"
