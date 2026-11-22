DROP TABLE IF EXISTS manual_change;
CREATE TABLE manual_change (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    contract_version INT NOT NULL DEFAULT 1,
    entity_type VARCHAR(32) NOT NULL,
    entity_key VARCHAR(128) NOT NULL,
    fallback_key VARCHAR(128),
    patient_id VARCHAR(100),
    visit_id VARCHAR(100),
    file_name VARCHAR(255),
    operation VARCHAR(16) NOT NULL,
    target_layer VARCHAR(16) NOT NULL DEFAULT 'BOTH',
    payload_json VARCHAR(4000) NOT NULL,
    identity_json VARCHAR(4000),
    status VARCHAR(16) NOT NULL DEFAULT 'ACTIVE',
    revision BIGINT NOT NULL DEFAULT 1,
    source_review_task_id BIGINT,
    created_by BIGINT NOT NULL,
    updated_by BIGINT NOT NULL,
    comment_text VARCHAR(4000),
    orphan_since TIMESTAMP,
    last_applied_at TIMESTAMP,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

DROP TABLE IF EXISTS source_document;
CREATE TABLE source_document (
    source_document_id VARCHAR(100) PRIMARY KEY,
    visit_id VARCHAR(100),
    file_name VARCHAR(255)
);

DROP TABLE IF EXISTS medical_record;
CREATE TABLE medical_record (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    visit_id VARCHAR(100),
    structured_json VARCHAR(4000),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

DROP TABLE IF EXISTS terminology_learned;
CREATE TABLE terminology_learned (
    learned_id BIGINT AUTO_INCREMENT PRIMARY KEY,
    raw_term VARCHAR(255),
    normalized_term VARCHAR(255),
    match_key VARCHAR(255),
    term_type VARCHAR(50),
    concept_id VARCHAR(100),
    decision VARCHAR(50),
    terminology_version VARCHAR(50),
    reviewer VARCHAR(100),
    source_review_id BIGINT,
    source_mapping_id BIGINT,
    comment_text VARCHAR(4000)
);
