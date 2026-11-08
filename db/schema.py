import pymysql

from core.knowledge.terminology import TerminologyService


class SchemaMixin:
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
