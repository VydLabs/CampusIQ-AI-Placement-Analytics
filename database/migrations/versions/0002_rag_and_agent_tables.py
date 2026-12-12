"""Add RAG document metadata and LangGraph agent memory/execution log tables.

Revision ID: 0002_rag_agents
Revises: 0001_initial
Create Date: 2026-12-11
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "0002_rag_agents"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    existing = set(sa.inspect(bind).get_table_names())

    if "rag_documents" not in existing:
        op.create_table(
            "rag_documents",
            sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("filename", sa.String(length=255), nullable=False),
            sa.Column("category", sa.String(length=80), nullable=False, server_default="Placement Policy"),
            sa.Column("file_path", sa.String(length=500), nullable=False),
            sa.Column("file_size_bytes", sa.Integer(), nullable=False),
            sa.Column("chunk_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
            sa.Column("uploaded_by_user_id", sa.Integer(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.ForeignKeyConstraint(["uploaded_by_user_id"], ["users.id"], ondelete="SET NULL"),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index("ix_rag_documents_uploaded_by_user_id", "rag_documents", ["uploaded_by_user_id"])

    if "agent_conversations" not in existing:
        op.create_table(
            "agent_conversations",
            sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("thread_id", sa.String(length=64), nullable=False),
            sa.Column("user_id", sa.Integer(), nullable=False),
            sa.Column("title", sa.String(length=200), nullable=False, server_default="New Conversation"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("thread_id"),
        )
        op.create_index("ix_agent_conversations_thread_id", "agent_conversations", ["thread_id"], unique=True)
        op.create_index("ix_agent_conversations_user_id", "agent_conversations", ["user_id"])

    if "agent_messages" not in existing:
        op.create_table(
            "agent_messages",
            sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("conversation_id", sa.Integer(), nullable=False),
            sa.Column("role", sa.String(length=30), nullable=False),
            sa.Column("content", sa.Text(), nullable=False),
            sa.Column("metadata_json", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.ForeignKeyConstraint(["conversation_id"], ["agent_conversations.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index("ix_agent_messages_conversation_id", "agent_messages", ["conversation_id"])

    if "agent_execution_logs" not in existing:
        op.create_table(
            "agent_execution_logs",
            sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("conversation_id", sa.Integer(), nullable=True),
            sa.Column("user_id", sa.Integer(), nullable=False),
            sa.Column("user_query", sa.Text(), nullable=False),
            sa.Column("selected_agent", sa.String(length=80), nullable=False),
            sa.Column("routing_reason", sa.String(length=500), nullable=True),
            sa.Column("status", sa.String(length=40), nullable=False),
            sa.Column("tools_called_json", sa.Text(), nullable=True),
            sa.Column("sources_json", sa.Text(), nullable=True),
            sa.Column("trace_json", sa.Text(), nullable=True),
            sa.Column("error_message", sa.Text(), nullable=True),
            sa.Column("duration_ms", sa.Float(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.ForeignKeyConstraint(["conversation_id"], ["agent_conversations.id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index("ix_agent_execution_logs_conversation_id", "agent_execution_logs", ["conversation_id"])
        op.create_index("ix_agent_execution_logs_user_id", "agent_execution_logs", ["user_id"])


def downgrade() -> None:
    pass
