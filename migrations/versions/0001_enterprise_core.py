"""Create enterprise session, trace, tool log, and pending QA tables."""

from typing import Optional, Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0001_enterprise_core"
down_revision: Optional[str] = None
branch_labels: Optional[Union[str, Sequence[str]]] = None
depends_on: Optional[Union[str, Sequence[str]]] = None


IDENTITY_TYPE = sa.BigInteger().with_variant(sa.Integer(), "sqlite")


def upgrade() -> None:
    op.create_table(
        "sessions",
        sa.Column("session_id", sa.String(length=128), primary_key=True),
        sa.Column("tenant_id", sa.String(length=128), nullable=False),
        sa.Column("customer_id", sa.String(length=128), nullable=False),
        sa.Column("current_agent", sa.String(length=64), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_table(
        "messages",
        sa.Column("id", IDENTITY_TYPE, sa.Identity(always=True), primary_key=True),
        sa.Column("session_id", sa.String(length=128), nullable=False),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column("role", sa.String(length=32), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["session_id"], ["sessions.session_id"], ondelete="CASCADE"),
        sa.UniqueConstraint("session_id", "sequence", name="uq_messages_session_sequence"),
    )
    op.create_index("ix_messages_session_sequence", "messages", ["session_id", "sequence"])
    op.create_table(
        "trace_records",
        sa.Column("id", IDENTITY_TYPE, sa.Identity(always=True), primary_key=True),
        sa.Column("session_id", sa.String(length=128), nullable=False),
        sa.Column("trace_id", sa.String(length=64), nullable=False),
        sa.Column("step_name", sa.String(length=64), nullable=False),
        sa.Column("agent_name", sa.String(length=64), nullable=False),
        sa.Column("input_text", sa.Text(), nullable=False),
        sa.Column("output_text", sa.Text(), nullable=False),
        sa.Column("success", sa.Boolean(), nullable=False),
        sa.Column("cost_time_ms", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["session_id"], ["sessions.session_id"], ondelete="CASCADE"),
    )
    op.create_index("ix_trace_session_created", "trace_records", ["session_id", "created_at", "id"])
    op.create_index("ix_trace_trace_id", "trace_records", ["trace_id"])
    op.create_table(
        "tool_call_logs",
        sa.Column("id", IDENTITY_TYPE, sa.Identity(always=True), primary_key=True),
        sa.Column("session_id", sa.String(length=128), nullable=False),
        sa.Column("trace_id", sa.String(length=64), nullable=False),
        sa.Column("tool_name", sa.String(length=128), nullable=False),
        sa.Column("input_summary", sa.Text(), nullable=False, server_default=""),
        sa.Column("output_summary", sa.Text(), nullable=False, server_default=""),
        sa.Column("success", sa.Boolean(), nullable=False),
        sa.Column("cost_time_ms", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["session_id"], ["sessions.session_id"], ondelete="CASCADE"),
    )
    op.create_index("ix_tool_calls_session_created", "tool_call_logs", ["session_id", "created_at"])
    op.create_table(
        "pending_qa",
        sa.Column("id", IDENTITY_TYPE, sa.Identity(always=True), primary_key=True),
        sa.Column("tenant_id", sa.String(length=128), nullable=False),
        sa.Column("question", sa.Text(), nullable=False),
        sa.Column("answer", sa.Text(), nullable=False),
        sa.Column("source_document_id", sa.String(length=128), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="pending"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_pending_qa_status_created", "pending_qa", ["status", "created_at"])


def downgrade() -> None:
    op.drop_index("ix_pending_qa_status_created", table_name="pending_qa")
    op.drop_table("pending_qa")
    op.drop_index("ix_tool_calls_session_created", table_name="tool_call_logs")
    op.drop_table("tool_call_logs")
    op.drop_index("ix_trace_trace_id", table_name="trace_records")
    op.drop_index("ix_trace_session_created", table_name="trace_records")
    op.drop_table("trace_records")
    op.drop_index("ix_messages_session_sequence", table_name="messages")
    op.drop_table("messages")
    op.drop_table("sessions")
