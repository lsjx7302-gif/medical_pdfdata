DROP TABLE IF EXISTS extraction_job;
CREATE TABLE extraction_job (
    id VARCHAR(36) PRIMARY KEY,
    status VARCHAR(20) NOT NULL,
    file_name VARCHAR(255) NOT NULL,
    file_size BIGINT,
    content_type VARCHAR(100),
    mode VARCHAR(32),
    bp_llm INT,
    patient_id VARCHAR(100),
    visit_id VARCHAR(100),
    summary_json VARCHAR(4000),
    error_message VARCHAR(4000),
    requested_by BIGINT,
    requested_by_name VARCHAR(100),
    started_at TIMESTAMP,
    finished_at TIMESTAMP,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

DROP TABLE IF EXISTS patient_info;
CREATE TABLE patient_info (
    patient_id VARCHAR(100) PRIMARY KEY,
    masked_name VARCHAR(100),
    masked_identifier VARCHAR(100)
);
