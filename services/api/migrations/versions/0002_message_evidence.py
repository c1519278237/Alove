"""Add optional references for historical retrieval review."""

import sqlalchemy as sa
from alembic import op

revision = "0002_message_evidence"
down_revision = "0001_mvp_plus"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 0001 creates fresh databases from the current ORM metadata.
    if "evidence_refs" not in {
        c["name"] for c in sa.inspect(op.get_bind()).get_columns("messages")
    }:
        op.add_column("messages", sa.Column("evidence_refs", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("messages", "evidence_refs")
