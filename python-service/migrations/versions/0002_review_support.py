"""Review/overlay support columns for the Java management backend.

Revision ID: 0002_review_support
Revises: 0001_baseline
Create Date: 2026-11-09
"""
from alembic import op
from sqlalchemy.exc import OperationalError


revision = "0002_review_support"
down_revision = "0001_baseline"
branch_labels = None
depends_on = None


# Additive only: existing rows keep their values, new columns are nullable or
# have a safe default. Java fills them on the next extraction/rebuild.
ALTERS = [
    # Report projection: visit linkage, stable source key, manual control.
    r'''ALTER TABLE clinical_indicator ADD COLUMN visit_id VARCHAR(100)''',
    r'''ALTER TABLE clinical_indicator ADD COLUMN source_fact_id VARCHAR(100)''',
    r'''ALTER TABLE clinical_indicator ADD COLUMN source_fact_ids_json JSON NULL''',
    r'''ALTER TABLE clinical_indicator ADD COLUMN source_key VARCHAR(128)''',
    r'''ALTER TABLE clinical_indicator ADD COLUMN manual_change_id BIGINT NULL''',
    r'''ALTER TABLE clinical_indicator ADD COLUMN is_suppressed TINYINT(1) NOT NULL DEFAULT 0''',
    r'''ALTER TABLE clinical_indicator ADD INDEX idx_ci_visit (visit_id)''',
    r'''ALTER TABLE clinical_indicator ADD INDEX idx_ci_source_fact (source_fact_id)''',
    r'''ALTER TABLE clinical_indicator ADD INDEX idx_ci_source_key (source_key)''',

    r'''ALTER TABLE diagnosis_info ADD COLUMN visit_id VARCHAR(100)''',
    r'''ALTER TABLE diagnosis_info ADD COLUMN source_fact_id VARCHAR(100)''',
    r'''ALTER TABLE diagnosis_info ADD COLUMN source_fact_ids_json JSON NULL''',
    r'''ALTER TABLE diagnosis_info ADD COLUMN source_key VARCHAR(128)''',
    r'''ALTER TABLE diagnosis_info ADD COLUMN is_noise TINYINT(1) NOT NULL DEFAULT 0''',
    r'''ALTER TABLE diagnosis_info ADD COLUMN review_status VARCHAR(50)''',
    r'''ALTER TABLE diagnosis_info ADD COLUMN confidence DECIMAL(5,3) NULL''',
    r'''ALTER TABLE diagnosis_info ADD COLUMN manual_change_id BIGINT NULL''',
    r'''ALTER TABLE diagnosis_info ADD COLUMN is_suppressed TINYINT(1) NOT NULL DEFAULT 0''',
    r'''ALTER TABLE diagnosis_info ADD INDEX idx_di_visit (visit_id)''',
    r'''ALTER TABLE diagnosis_info ADD INDEX idx_di_source_fact (source_fact_id)''',
    r'''ALTER TABLE diagnosis_info ADD INDEX idx_di_source_key (source_key)''',

    r'''ALTER TABLE lab_info ADD COLUMN visit_id VARCHAR(100)''',
    r'''ALTER TABLE lab_info ADD COLUMN source_fact_id VARCHAR(100)''',
    r'''ALTER TABLE lab_info ADD COLUMN source_key VARCHAR(128)''',
    r'''ALTER TABLE lab_info ADD COLUMN review_status VARCHAR(50)''',
    r'''ALTER TABLE lab_info ADD COLUMN manual_change_id BIGINT NULL''',
    r'''ALTER TABLE lab_info ADD COLUMN is_suppressed TINYINT(1) NOT NULL DEFAULT 0''',
    r'''ALTER TABLE lab_info ADD INDEX idx_lab_visit (visit_id)''',
    r'''ALTER TABLE lab_info ADD INDEX idx_lab_source_fact (source_fact_id)''',
    r'''ALTER TABLE lab_info ADD INDEX idx_lab_source_key (source_key)''',

    # Fact tables: audit link and soft suppression.
    r'''ALTER TABLE blood_pressure ADD COLUMN manual_change_id BIGINT NULL''',
    r'''ALTER TABLE blood_pressure ADD COLUMN is_suppressed TINYINT(1) NOT NULL DEFAULT 0''',
    r'''ALTER TABLE blood_pressure ADD INDEX idx_bp_visit_suppressed (visit_id, is_suppressed)''',

    r'''ALTER TABLE diagnosis ADD COLUMN manual_change_id BIGINT NULL''',
    r'''ALTER TABLE diagnosis ADD COLUMN is_suppressed TINYINT(1) NOT NULL DEFAULT 0''',
    r'''ALTER TABLE diagnosis ADD COLUMN review_status VARCHAR(50)''',
    r'''ALTER TABLE diagnosis ADD INDEX idx_dx_visit_suppressed (visit_id, is_suppressed)''',

    r'''ALTER TABLE medical_event ADD COLUMN manual_change_id BIGINT NULL''',
    r'''ALTER TABLE medical_event ADD COLUMN is_suppressed TINYINT(1) NOT NULL DEFAULT 0''',
    r'''ALTER TABLE medical_event ADD COLUMN review_status VARCHAR(50)''',
    r'''ALTER TABLE medical_event ADD INDEX idx_event_visit_suppressed (visit_id, is_suppressed)''',

    # Archive contract version for rebuild compatibility.
    r'''ALTER TABLE medical_record ADD COLUMN structured_json_version INT NOT NULL DEFAULT 1''',
]


DOWNGRADES = [
    r'''ALTER TABLE clinical_indicator DROP INDEX idx_ci_source_key''',
    r'''ALTER TABLE clinical_indicator DROP INDEX idx_ci_source_fact''',
    r'''ALTER TABLE clinical_indicator DROP INDEX idx_ci_visit''',
    r'''ALTER TABLE clinical_indicator DROP COLUMN is_suppressed''',
    r'''ALTER TABLE clinical_indicator DROP COLUMN manual_change_id''',
    r'''ALTER TABLE clinical_indicator DROP COLUMN source_key''',
    r'''ALTER TABLE clinical_indicator DROP COLUMN source_fact_ids_json''',
    r'''ALTER TABLE clinical_indicator DROP COLUMN source_fact_id''',
    r'''ALTER TABLE clinical_indicator DROP COLUMN visit_id''',

    r'''ALTER TABLE diagnosis_info DROP INDEX idx_di_source_key''',
    r'''ALTER TABLE diagnosis_info DROP INDEX idx_di_source_fact''',
    r'''ALTER TABLE diagnosis_info DROP INDEX idx_di_visit''',
    r'''ALTER TABLE diagnosis_info DROP COLUMN is_suppressed''',
    r'''ALTER TABLE diagnosis_info DROP COLUMN manual_change_id''',
    r'''ALTER TABLE diagnosis_info DROP COLUMN confidence''',
    r'''ALTER TABLE diagnosis_info DROP COLUMN review_status''',
    r'''ALTER TABLE diagnosis_info DROP COLUMN is_noise''',
    r'''ALTER TABLE diagnosis_info DROP COLUMN source_key''',
    r'''ALTER TABLE diagnosis_info DROP COLUMN source_fact_ids_json''',
    r'''ALTER TABLE diagnosis_info DROP COLUMN source_fact_id''',
    r'''ALTER TABLE diagnosis_info DROP COLUMN visit_id''',

    r'''ALTER TABLE lab_info DROP INDEX idx_lab_source_key''',
    r'''ALTER TABLE lab_info DROP INDEX idx_lab_source_fact''',
    r'''ALTER TABLE lab_info DROP INDEX idx_lab_visit''',
    r'''ALTER TABLE lab_info DROP COLUMN is_suppressed''',
    r'''ALTER TABLE lab_info DROP COLUMN manual_change_id''',
    r'''ALTER TABLE lab_info DROP COLUMN review_status''',
    r'''ALTER TABLE lab_info DROP COLUMN source_key''',
    r'''ALTER TABLE lab_info DROP COLUMN source_fact_id''',
    r'''ALTER TABLE lab_info DROP COLUMN visit_id''',

    r'''ALTER TABLE blood_pressure DROP INDEX idx_bp_visit_suppressed''',
    r'''ALTER TABLE blood_pressure DROP COLUMN is_suppressed''',
    r'''ALTER TABLE blood_pressure DROP COLUMN manual_change_id''',

    r'''ALTER TABLE diagnosis DROP INDEX idx_dx_visit_suppressed''',
    r'''ALTER TABLE diagnosis DROP COLUMN review_status''',
    r'''ALTER TABLE diagnosis DROP COLUMN is_suppressed''',
    r'''ALTER TABLE diagnosis DROP COLUMN manual_change_id''',

    r'''ALTER TABLE medical_event DROP INDEX idx_event_visit_suppressed''',
    r'''ALTER TABLE medical_event DROP COLUMN review_status''',
    r'''ALTER TABLE medical_event DROP COLUMN is_suppressed''',
    r'''ALTER TABLE medical_event DROP COLUMN manual_change_id''',

    r'''ALTER TABLE medical_record DROP COLUMN structured_json_version''',
]


def _ignorable_schema_error(exc):
    """Duplicate column/index or missing object during a downgrade."""
    code = getattr(getattr(exc, "orig", None), "args", [None])[0]
    return code in (1060, 1061, 1091)


def upgrade():
    for sql in ALTERS:
        try:
            op.execute(sql)
        except OperationalError as exc:
            if not _ignorable_schema_error(exc):
                raise


def downgrade():
    for sql in DOWNGRADES:
        try:
            op.execute(sql)
        except OperationalError as exc:
            if not _ignorable_schema_error(exc):
                raise
