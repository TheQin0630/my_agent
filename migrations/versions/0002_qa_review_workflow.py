"""Add QA deduplication and review audit fields."""

import hashlib
import re
from typing import Optional, Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0002_qa_review_workflow"
down_revision: Optional[str] = "0001_enterprise_core"
branch_labels: Optional[Union[str, Sequence[str]]] = None
depends_on: Optional[Union[str, Sequence[str]]] = None


def _fingerprint(question: str) -> str:
    normalized = re.sub(r"\s+", "", question).strip().lower()
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def upgrade() -> None:
    with op.batch_alter_table("pending_qa") as batch:
        batch.add_column(sa.Column("question_fingerprint", sa.String(length=64), nullable=True))
        batch.add_column(sa.Column("reviewer_id", sa.String(length=128), nullable=True))
        batch.add_column(sa.Column("review_note", sa.Text(), nullable=True))
        batch.add_column(sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True))

    connection = op.get_bind()
    rows = connection.execute(sa.text("SELECT id, question FROM pending_qa")).mappings()
    for row in rows:
        connection.execute(
            sa.text(
                "UPDATE pending_qa SET question_fingerprint = :fingerprint WHERE id = :id"
            ),
            {"fingerprint": _fingerprint(row["question"]), "id": row["id"]},
        )

    with op.batch_alter_table("pending_qa") as batch:
        batch.alter_column("question_fingerprint", existing_type=sa.String(64), nullable=False)

    dialect = connection.dialect.name
    kwargs = {}
    if dialect == "postgresql":
        kwargs["postgresql_where"] = sa.text("status = 'pending'")
    elif dialect == "sqlite":
        kwargs["sqlite_where"] = sa.text("status = 'pending'")
    op.create_index(
        "uq_pending_qa_open_question",
        "pending_qa",
        ["tenant_id", "question_fingerprint"],
        unique=True,
        **kwargs,
    )


def downgrade() -> None:
    op.drop_index("uq_pending_qa_open_question", table_name="pending_qa")
    with op.batch_alter_table("pending_qa") as batch:
        batch.drop_column("reviewed_at")
        batch.drop_column("review_note")
        batch.drop_column("reviewer_id")
        batch.drop_column("question_fingerprint")
