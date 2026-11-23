DROP TABLE IF EXISTS terminology_concept;
CREATE TABLE terminology_concept (
    concept_id VARCHAR(100) NOT NULL,
    term_type VARCHAR(50) NOT NULL,
    preferred_name VARCHAR(255) NOT NULL,
    definition_text VARCHAR(4000),
    terminology_version VARCHAR(50) NOT NULL,
    active INT NOT NULL DEFAULT 1,
    PRIMARY KEY (concept_id, terminology_version)
);

DROP TABLE IF EXISTS terminology_concept_code;
CREATE TABLE terminology_concept_code (
    concept_code_id BIGINT AUTO_INCREMENT PRIMARY KEY,
    concept_id VARCHAR(100) NOT NULL,
    terminology_version VARCHAR(50) NOT NULL,
    code_system VARCHAR(50) NOT NULL,
    code_value VARCHAR(100) NOT NULL,
    code_version VARCHAR(50) NOT NULL,
    equivalence VARCHAR(30) NOT NULL DEFAULT 'related',
    preferred INT NOT NULL DEFAULT 0,
    UNIQUE (concept_id, terminology_version, code_system, code_value, code_version)
);

DROP TABLE IF EXISTS terminology_description;
CREATE TABLE terminology_description (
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
    PRIMARY KEY (description_id, terminology_version)
);

DROP TABLE IF EXISTS terminology_mapping;
CREATE TABLE terminology_mapping (
    mapping_id BIGINT AUTO_INCREMENT PRIMARY KEY,
    patient_id VARCHAR(100) NOT NULL,
    source_field VARCHAR(50),
    raw_term VARCHAR(500) NOT NULL,
    normalized_term VARCHAR(500),
    term_type VARCHAR(50),
    concept_id VARCHAR(100),
    confidence DECIMAL(6, 5) NOT NULL,
    decision VARCHAR(30) NOT NULL,
    match_evidence VARCHAR(4000),
    terminology_version VARCHAR(50) NOT NULL,
    icd11_code VARCHAR(100),
    icd11_title VARCHAR(255),
    icd11_uri VARCHAR(500),
    icd11_release_id VARCHAR(50),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

DROP TABLE IF EXISTS terminology_review;
CREATE TABLE terminology_review (
    review_id BIGINT AUTO_INCREMENT PRIMARY KEY,
    mapping_id BIGINT NOT NULL,
    status VARCHAR(30) NOT NULL DEFAULT 'pending',
    reviewer VARCHAR(100),
    selected_concept_id VARCHAR(100),
    selected_terminology_version VARCHAR(50),
    comment_text VARCHAR(4000),
    reviewed_at TIMESTAMP,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

DROP TABLE IF EXISTS terminology_learned;
CREATE TABLE terminology_learned (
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
    comment_text VARCHAR(4000),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (term_type, match_key, terminology_version)
);

DROP TABLE IF EXISTS diagnosis_code_mapping;
CREATE TABLE diagnosis_code_mapping (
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
    icd11_match_score DECIMAL(8, 6),
    confidence DECIMAL(6, 5),
    decision VARCHAR(30) NOT NULL,
    evidence_json VARCHAR(4000),
    terminology_version VARCHAR(50),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

DROP TABLE IF EXISTS terminology_version;
CREATE TABLE terminology_version (
    version_id VARCHAR(50) PRIMARY KEY,
    system_versions VARCHAR(4000),
    status VARCHAR(20) NOT NULL DEFAULT 'active',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

DROP TABLE IF EXISTS terminology_rule;
CREATE TABLE terminology_rule (
    rule_id VARCHAR(100) NOT NULL,
    term_type VARCHAR(50),
    pattern_text VARCHAR(500) NOT NULL,
    replacement_text VARCHAR(500),
    terminology_version VARCHAR(50) NOT NULL,
    active INT NOT NULL DEFAULT 1,
    PRIMARY KEY (rule_id, terminology_version)
);
