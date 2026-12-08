-- Extraction job history (BE-10). Java owns this management table.
CREATE TABLE IF NOT EXISTS extraction_job (
    id CHAR(36) PRIMARY KEY,
    status VARCHAR(20) NOT NULL,
    file_name VARCHAR(255) NOT NULL,
    file_size BIGINT NULL,
    content_type VARCHAR(100) NULL,
    mode VARCHAR(32) NULL,
    bp_llm TINYINT(1) NULL,
    patient_id VARCHAR(100) NULL,
    visit_id VARCHAR(100) NULL,
    summary_json JSON NULL,
    error_message TEXT NULL,
    requested_by BIGINT NULL,
    requested_by_name VARCHAR(100) NULL,
    started_at DATETIME NULL,
    finished_at DATETIME NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    KEY idx_extraction_status (status, created_at),
    KEY idx_extraction_patient_visit (patient_id, visit_id),
    KEY idx_extraction_file_name (file_name)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
