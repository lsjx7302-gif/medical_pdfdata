DROP TABLE IF EXISTS audit_log;

CREATE TABLE audit_log (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    actor_id BIGINT NULL,
    actor_name VARCHAR(100) NULL,
    action VARCHAR(64) NOT NULL,
    entity_type VARCHAR(32) NULL,
    entity_key VARCHAR(128) NULL,
    patient_id VARCHAR(100) NULL,
    visit_id VARCHAR(100) NULL,
    request_id VARCHAR(64) NULL,
    ip VARCHAR(64) NULL,
    before_json VARCHAR(4000) NULL,
    after_json VARCHAR(4000) NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);
