-- Management tables owned by Java/Flyway.
-- The 24 clinical tables remain owned by Python/Alembic; do not add DDL for
-- them here (SchemaGuardTests enforces this).

CREATE TABLE IF NOT EXISTS app_user (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    username VARCHAR(64) NOT NULL,
    password_hash VARCHAR(100) NOT NULL,
    display_name VARCHAR(100) NULL,
    role VARCHAR(20) NOT NULL,
    enabled TINYINT(1) NOT NULL DEFAULT 1,
    last_login_at DATETIME NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    UNIQUE KEY uq_app_user_username (username)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS app_refresh_token (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    user_id BIGINT NOT NULL,
    token_hash CHAR(64) NOT NULL,
    expires_at DATETIME NOT NULL,
    revoked TINYINT(1) NOT NULL DEFAULT 0,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY uq_refresh_token_hash (token_hash),
    KEY idx_refresh_user (user_id, revoked)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS manual_change (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    contract_version INT NOT NULL DEFAULT 1,
    entity_type VARCHAR(32) NOT NULL,
    entity_key VARCHAR(128) NOT NULL,
    fallback_key VARCHAR(128) NULL,
    patient_id VARCHAR(100) NULL,
    visit_id VARCHAR(100) NULL,
    file_name VARCHAR(255) NULL,
    operation VARCHAR(16) NOT NULL,
    target_layer VARCHAR(16) NOT NULL DEFAULT 'BOTH',
    payload_json JSON NOT NULL,
    identity_json JSON NULL,
    status VARCHAR(16) NOT NULL DEFAULT 'ACTIVE',
    revision BIGINT NOT NULL DEFAULT 1,
    source_review_task_id BIGINT NULL,
    created_by BIGINT NOT NULL,
    updated_by BIGINT NOT NULL,
    comment_text TEXT NULL,
    orphan_since DATETIME NULL,
    last_applied_at DATETIME NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    active_unique_key VARCHAR(191) GENERATED ALWAYS AS (
        CASE
            WHEN status = 'ACTIVE' THEN CONCAT(entity_type, ':', entity_key)
            ELSE NULL
        END
    ) STORED,
    UNIQUE KEY uq_manual_change_active (active_unique_key),
    KEY idx_manual_patient_visit (patient_id, visit_id),
    KEY idx_manual_status_type (status, entity_type),
    KEY idx_manual_fallback (fallback_key)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS review_task (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    task_type VARCHAR(32) NOT NULL,
    entity_type VARCHAR(32) NOT NULL,
    entity_key VARCHAR(128) NOT NULL,
    fallback_key VARCHAR(128) NULL,
    patient_id VARCHAR(100) NULL,
    visit_id VARCHAR(100) NULL,
    source_table VARCHAR(64) NULL,
    source_fact_id VARCHAR(128) NULL,
    source_row_id VARCHAR(128) NULL,
    rule_codes JSON NOT NULL,
    severity VARCHAR(16) NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'OPEN',
    priority INT NOT NULL DEFAULT 100,
    title VARCHAR(255) NULL,
    detail_json JSON NULL,
    dedupe_key VARCHAR(191) NOT NULL,
    assigned_to BIGINT NULL,
    resolution VARCHAR(32) NULL,
    comment_text TEXT NULL,
    last_seen_at DATETIME NULL,
    resolved_at DATETIME NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    UNIQUE KEY uq_review_dedupe (dedupe_key),
    KEY idx_review_queue (status, task_type, priority, created_at),
    KEY idx_review_patient_visit (patient_id, visit_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS review_action (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    task_id BIGINT NOT NULL,
    action VARCHAR(32) NOT NULL,
    actor_id BIGINT NOT NULL,
    comment_text TEXT NULL,
    payload_json JSON NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    KEY idx_review_action_task (task_id, created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS audit_log (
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
    before_json JSON NULL,
    after_json JSON NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    KEY idx_audit_entity (entity_type, entity_key, created_at),
    KEY idx_audit_actor (actor_id, created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS patient_identity_link (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    alias_patient_id VARCHAR(100) NOT NULL,
    canonical_patient_id VARCHAR(100) NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'ACTIVE',
    reason TEXT NULL,
    created_by BIGINT NOT NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY uq_identity_alias (alias_patient_id),
    KEY idx_identity_canonical (canonical_patient_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS rebuild_job (
    id CHAR(36) PRIMARY KEY,
    visit_id VARCHAR(100) NOT NULL,
    requested_by BIGINT NOT NULL,
    status VARCHAR(20) NOT NULL,
    source VARCHAR(20) NOT NULL,
    overlay_revision BIGINT NULL,
    applied_count INT NULL,
    orphan_count INT NULL,
    error_code VARCHAR(64) NULL,
    error_message TEXT NULL,
    result_json JSON NULL,
    started_at DATETIME NULL,
    finished_at DATETIME NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    KEY idx_rebuild_visit (visit_id, created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
