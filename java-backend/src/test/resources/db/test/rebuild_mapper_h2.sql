DROP TABLE IF EXISTS rebuild_job;
CREATE TABLE rebuild_job (
    id VARCHAR(36) PRIMARY KEY,
    visit_id VARCHAR(100) NOT NULL,
    requested_by BIGINT NOT NULL,
    status VARCHAR(20) NOT NULL,
    source VARCHAR(20) NOT NULL,
    overlay_revision BIGINT,
    applied_count INT,
    orphan_count INT,
    error_code VARCHAR(64),
    error_message VARCHAR(4000),
    result_json VARCHAR(4000),
    started_at TIMESTAMP,
    finished_at TIMESTAMP,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

DROP TABLE IF EXISTS medical_record;
CREATE TABLE medical_record (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    visit_id VARCHAR(100),
    raw_text VARCHAR(4000),
    structured_json VARCHAR(4000),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

DROP TABLE IF EXISTS source_document;
CREATE TABLE source_document (
    source_document_id VARCHAR(100) PRIMARY KEY,
    visit_id VARCHAR(100),
    patient_id VARCHAR(100)
);
