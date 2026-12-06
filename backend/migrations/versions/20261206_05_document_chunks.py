"""Add pgvector-backed document chunks.

Revision ID: 20261206_05
Revises: 20261127_04
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from pgvector.sqlalchemy import Vector

revision = "20261206_05"
down_revision = "20261127_04"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.create_table(
        "document_chunks",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("run_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("document_processing_runs.id"), nullable=False),
        sa.Column("chunk_index", sa.Integer, nullable=False),
        sa.Column("text", sa.Text, nullable=False),
        sa.Column("source_block_ids", postgresql.ARRAY(postgresql.UUID(as_uuid=True)), nullable=False),
        sa.Column("source_page_numbers", postgresql.ARRAY(sa.Integer), nullable=False),
        sa.Column("embedding", Vector(1536), nullable=False),
        sa.Column("embedding_provider", sa.String(80), nullable=False),
        sa.Column("embedding_model", sa.String(120), nullable=False),
        sa.Column("embedding_dimensions", sa.Integer, nullable=False),
        sa.Column("chunker_version", sa.String(120), nullable=False),
        sa.Column("content_hash", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("search_vector", postgresql.TSVECTOR, sa.Computed("to_tsvector('english'::regconfig, text)", persisted=True)),
        sa.CheckConstraint("chunk_index >= 0", name="ck_chunk_index"),
        sa.CheckConstraint("embedding_dimensions = 1536", name="ck_chunk_dimensions"),
        sa.CheckConstraint("cardinality(source_block_ids) > 0 AND cardinality(source_block_ids) = cardinality(source_page_numbers)", name="ck_chunk_sources"),
        sa.UniqueConstraint("run_id", "embedding_provider", "embedding_model", "chunker_version", "chunk_index", name="uq_chunk_run_profile_index"),
    )
    op.create_index("ix_chunk_search_vector", "document_chunks", ["search_vector"], postgresql_using="gin")


def downgrade():
    op.drop_table("document_chunks")
