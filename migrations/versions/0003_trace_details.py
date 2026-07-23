"""Add structured trace details for tool inputs and outputs."""

from typing import Optional, Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0003_trace_details"
down_revision: Optional[str] = "0002_qa_review_workflow"
branch_labels: Optional[Union[str, Sequence[str]]] = None
depends_on: Optional[Union[str, Sequence[str]]] = None


def upgrade() -> None:
    with op.batch_alter_table("trace_records") as batch:
        batch.add_column(
            sa.Column(
                "details",
                sa.JSON(),
                nullable=False,
                server_default=sa.text("'{}'"),
            )
        )


def downgrade() -> None:
    with op.batch_alter_table("trace_records") as batch:
        batch.drop_column("details")
