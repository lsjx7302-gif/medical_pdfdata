DROP TABLE IF EXISTS patient_info;
CREATE TABLE patient_info (
    patient_id VARCHAR(100) PRIMARY KEY,
    masked_name VARCHAR(100),
    masked_identifier VARCHAR(100)
);

DROP TABLE IF EXISTS visit;
CREATE TABLE visit (
    visit_id VARCHAR(100) PRIMARY KEY,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

DROP TABLE IF EXISTS review_task;
CREATE TABLE review_task (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    task_type VARCHAR(32) NOT NULL,
    entity_type VARCHAR(32) NOT NULL,
    entity_key VARCHAR(128) NOT NULL,
    fallback_key VARCHAR(128),
    patient_id VARCHAR(100),
    visit_id VARCHAR(100),
    source_table VARCHAR(64),
    source_fact_id VARCHAR(128),
    source_row_id VARCHAR(128),
    rule_codes VARCHAR(4000) NOT NULL,
    severity VARCHAR(16) NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'OPEN',
    priority INT NOT NULL DEFAULT 100,
    title VARCHAR(255),
    detail_json VARCHAR(4000),
    dedupe_key VARCHAR(191) NOT NULL,
    assigned_to BIGINT,
    resolution VARCHAR(32),
    comment_text VARCHAR(4000),
    last_seen_at TIMESTAMP,
    resolved_at TIMESTAMP,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (dedupe_key)
);

DROP TABLE IF EXISTS review_action;
CREATE TABLE review_action (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    task_id BIGINT NOT NULL,
    action VARCHAR(32) NOT NULL,
    actor_id BIGINT NOT NULL,
    comment_text VARCHAR(4000),
    payload_json VARCHAR(4000),
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

DROP TABLE IF EXISTS blood_pressure;
CREATE TABLE blood_pressure (
    bp_id VARCHAR(100) PRIMARY KEY,
    patient_id VARCHAR(100),
    visit_id VARCHAR(100),
    systolic VARCHAR(20),
    diastolic VARCHAR(20),
    measurement_time TIMESTAMP,
    measurement_type VARCHAR(50),
    review_status VARCHAR(50),
    time_precision VARCHAR(50),
    confidence DECIMAL(10, 4),
    source_text VARCHAR(4000),
    page_number INT,
    is_duplicate INT
);

DROP TABLE IF EXISTS `diagnosis`;
CREATE TABLE `diagnosis` (
    diagnosis_id VARCHAR(100) PRIMARY KEY,
    patient_id VARCHAR(100),
    visit_id VARCHAR(100),
    normalized_diagnosis VARCHAR(500),
    diagnosis_status VARCHAR(50),
    diagnosis_type VARCHAR(50),
    confidence DECIMAL(10, 4),
    is_noise INT,
    is_duplicate INT,
    evidence_text VARCHAR(4000),
    page_number INT
);

DROP TABLE IF EXISTS lab_info;
CREATE TABLE lab_info (
    lab_id BIGINT AUTO_INCREMENT PRIMARY KEY,
    patient_id VARCHAR(100),
    visit_id VARCHAR(100),
    item_name VARCHAR(200),
    `value` VARCHAR(100),
    `unit` VARCHAR(50),
    specimen VARCHAR(50),
    measurement_time TIMESTAMP,
    time_source VARCHAR(50),
    confidence DECIMAL(10, 4),
    source_text VARCHAR(4000),
    reference_range VARCHAR(100),
    standard_concept_id VARCHAR(100),
    loinc_code VARCHAR(50),
    source_fact_id VARCHAR(100)
);

DROP TABLE IF EXISTS medical_event;
CREATE TABLE medical_event (
    event_id VARCHAR(100) PRIMARY KEY,
    patient_id VARCHAR(100),
    visit_id VARCHAR(100),
    event_type VARCHAR(50),
    event_title VARCHAR(255),
    department VARCHAR(100),
    doctor VARCHAR(100),
    confidence DECIMAL(10, 4),
    page_start INT
);

DROP TABLE IF EXISTS diagnosis_info;
CREATE TABLE diagnosis_info (
    patient_id VARCHAR(100),
    disease_name VARCHAR(500),
    icd11_code VARCHAR(100)
);
