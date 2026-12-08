DROP TABLE IF EXISTS patient_info;
CREATE TABLE patient_info (
    patient_id VARCHAR(100) PRIMARY KEY,
    gender VARCHAR(20),
    age VARCHAR(20),
    masked_name VARCHAR(100),
    masked_identifier VARCHAR(100),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

DROP TABLE IF EXISTS visit;
CREATE TABLE visit (
    visit_id VARCHAR(100) PRIMARY KEY,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

DROP TABLE IF EXISTS source_document;
CREATE TABLE source_document (
    source_document_id VARCHAR(100) PRIMARY KEY,
    patient_id VARCHAR(100),
    visit_id VARCHAR(100),
    file_name VARCHAR(255),
    pdf_path VARCHAR(500),
    document_type VARCHAR(50),
    raw_text_hash VARCHAR(100),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

DROP TABLE IF EXISTS medical_event;
CREATE TABLE medical_event (
    event_id VARCHAR(100) PRIMARY KEY,
    patient_id VARCHAR(100),
    visit_id VARCHAR(100),
    event_type VARCHAR(50),
    event_title VARCHAR(255),
    event_start_time TIMESTAMP,
    event_end_time TIMESTAMP,
    time_precision VARCHAR(50),
    department VARCHAR(100),
    doctor VARCHAR(100),
    page_start INT,
    page_end INT,
    source_document_id VARCHAR(100),
    source_start INT,
    source_end INT,
    raw_text VARCHAR(4000),
    confidence DECIMAL(10, 4),
    is_suppressed INT NOT NULL DEFAULT 0
);

DROP TABLE IF EXISTS blood_pressure;
CREATE TABLE blood_pressure (
    bp_id VARCHAR(100) PRIMARY KEY,
    patient_id VARCHAR(100),
    visit_id VARCHAR(100),
    event_id VARCHAR(100),
    systolic VARCHAR(20),
    diastolic VARCHAR(20),
    unit VARCHAR(20),
    measurement_time TIMESTAMP,
    measurement_time_text VARCHAR(100),
    time_precision VARCHAR(50),
    record_time TIMESTAMP,
    record_time_text VARCHAR(100),
    time_source VARCHAR(50),
    time_confidence DECIMAL(10, 4),
    event_type VARCHAR(50),
    department VARCHAR(100),
    source_document VARCHAR(100),
    page_number INT,
    source_text VARCHAR(4000),
    confidence DECIMAL(10, 4),
    duplicate_group_id VARCHAR(100),
    is_duplicate INT,
    measurement_type VARCHAR(50),
    review_status VARCHAR(50),
    original_measurement_time TIMESTAMP,
    original_value VARCHAR(100),
    original_time_source VARCHAR(50),
    original_time_precision VARCHAR(50),
    original_measurement_type VARCHAR(50),
    original_event_type VARCHAR(50),
    original_review_status VARCHAR(50),
    correction_source VARCHAR(50),
    is_manually_corrected INT,
    manual_change_id BIGINT,
    is_suppressed INT NOT NULL DEFAULT 0
);

DROP TABLE IF EXISTS `diagnosis`;
CREATE TABLE `diagnosis` (
    diagnosis_id VARCHAR(100) PRIMARY KEY,
    patient_id VARCHAR(100),
    visit_id VARCHAR(100),
    event_id VARCHAR(100),
    raw_diagnosis VARCHAR(500),
    normalized_diagnosis VARCHAR(500),
    diagnosis_code VARCHAR(100),
    diagnosis_status VARCHAR(50),
    diagnosis_type VARCHAR(50),
    diagnosis_time TIMESTAMP,
    diagnosis_time_text VARCHAR(100),
    time_precision VARCHAR(50),
    department VARCHAR(100),
    event_type VARCHAR(50),
    evidence_text VARCHAR(4000),
    page_number INT,
    time_source VARCHAR(50),
    confidence DECIMAL(10, 4),
    duplicate_group_id VARCHAR(100),
    is_duplicate INT,
    is_noise INT,
    manual_change_id BIGINT,
    is_suppressed INT NOT NULL DEFAULT 0,
    review_status VARCHAR(50)
);

DROP TABLE IF EXISTS clinical_indicator;
CREATE TABLE clinical_indicator (
    patient_id VARCHAR(100),
    blood_pressure_value VARCHAR(100),
    detection_time TIMESTAMP,
    abnormal_level VARCHAR(20),
    related_diagnosis VARCHAR(500),
    measurement_type VARCHAR(50),
    treatment_stage VARCHAR(50),
    time_source VARCHAR(50),
    time_precision VARCHAR(50),
    time_text VARCHAR(100),
    time_start TIMESTAMP,
    time_end TIMESTAMP,
    event_type VARCHAR(50),
    event_time TIMESTAMP,
    relative_time VARCHAR(100),
    section_name VARCHAR(100),
    source_text VARCHAR(4000),
    confidence DECIMAL(10, 4),
    review_status VARCHAR(50),
    trend_timestamp TIMESTAMP,
    visit_id VARCHAR(100),
    source_fact_id VARCHAR(100),
    source_fact_ids_json VARCHAR(4000),
    source_key VARCHAR(200),
    manual_change_id BIGINT,
    is_suppressed INT NOT NULL DEFAULT 0
);

DROP TABLE IF EXISTS diagnosis_info;
CREATE TABLE diagnosis_info (
    patient_id VARCHAR(100),
    disease_name VARCHAR(500),
    icd11_code VARCHAR(100),
    icd11_title VARCHAR(500),
    department VARCHAR(100),
    diagnosis_time TIMESTAMP,
    diagnosis_type VARCHAR(50),
    certainty VARCHAR(50),
    time_source VARCHAR(50),
    source_section VARCHAR(100),
    event_type VARCHAR(50),
    diagnosis_basis VARCHAR(4000),
    visit_id VARCHAR(100),
    source_fact_id VARCHAR(100),
    source_fact_ids_json VARCHAR(4000),
    source_key VARCHAR(200),
    is_noise INT,
    review_status VARCHAR(50),
    confidence DECIMAL(10, 4),
    manual_change_id BIGINT,
    is_suppressed INT NOT NULL DEFAULT 0
);

DROP TABLE IF EXISTS lab_info;
CREATE TABLE lab_info (
    lab_id BIGINT AUTO_INCREMENT PRIMARY KEY,
    patient_id VARCHAR(100),
    item_name VARCHAR(200),
    standard_concept_id VARCHAR(100),
    standard_name VARCHAR(200),
    raw_value VARCHAR(100),
    `value` VARCHAR(100),
    `unit` VARCHAR(50),
    specimen VARCHAR(50),
    measurement_time TIMESTAMP,
    time_precision VARCHAR(50),
    time_source VARCHAR(50),
    abnormal_flag VARCHAR(50),
    reference_range VARCHAR(100),
    source_text VARCHAR(4000),
    event_type VARCHAR(50),
    section_name VARCHAR(100),
    confidence DECIMAL(10, 4),
    loinc_code VARCHAR(50),
    loinc_title VARCHAR(200),
    visit_id VARCHAR(100),
    source_fact_id VARCHAR(100),
    source_key VARCHAR(200),
    review_status VARCHAR(50),
    manual_change_id BIGINT,
    is_suppressed INT NOT NULL DEFAULT 0
);

DROP TABLE IF EXISTS medical_record;
CREATE TABLE medical_record (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    visit_id VARCHAR(100),
    raw_text VARCHAR(4000),
    structured_json VARCHAR(4000),
    structured_json_version INT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
