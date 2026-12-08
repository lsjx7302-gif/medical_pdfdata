"""Auto-approved terminology is confirmed without a human review.

Auto-approved mappings still created a ``pending_confirmation`` review so a
clinician could sign off before the term was learned. The business decision on
2026-12-08 is that the auto-approval thresholds are the final decision, so the
confirmation queue is retired. Existing open confirmations are closed as
``approved`` here; new extractions no longer create them.

Revision ID: 0003_auto_confirm_terms
Revises: 0002_review_support
Create Date: 2026-12-08
"""
from alembic import op


revision = "0003_auto_confirm_terms"
down_revision = "0002_review_support"
branch_labels = None
depends_on = None


REVIEWER = "system:auto_approved"
COMMENT = "自动通过术语按策略直接确认，无需人工复核"


def upgrade():
    # Keep the approved row self-contained (selected concept/version), matching
    # what a human resolve would have written.
    op.execute(
        f"""
        UPDATE terminology_review r
        JOIN terminology_mapping m ON m.mapping_id = r.mapping_id
        SET r.status = 'approved',
            r.reviewer = '{REVIEWER}',
            r.selected_concept_id = m.concept_id,
            r.selected_terminology_version = m.terminology_version,
            r.comment_text = '{COMMENT}',
            r.reviewed_at = NOW()
        WHERE r.status = 'pending_confirmation'
        """
    )


def downgrade():
    op.execute(
        f"""
        UPDATE terminology_review
        SET status = 'pending_confirmation',
            reviewer = NULL,
            selected_concept_id = NULL,
            selected_terminology_version = NULL,
            comment_text = NULL,
            reviewed_at = NULL
        WHERE status = 'approved'
          AND reviewer = '{REVIEWER}'
        """
    )
