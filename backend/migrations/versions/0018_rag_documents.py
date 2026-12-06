"""Create pgvector storage for approved RAG documents.

Revision ID: 0018
Revises: 0017
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import VECTOR
from sqlalchemy.dialects import postgresql

revision: str = "0018"
down_revision: Union[str, None] = "0017"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

VECTOR_DIMENSIONS = 768


def upgrade() -> None:
    if op.get_context().dialect.name == "postgresql":
        op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    op.create_table(
        "rag_documents",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("document_type", sa.String(length=16), nullable=False),
        sa.Column("document_id", sa.String(length=160), nullable=False),
        sa.Column("title", sa.String(length=500), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column(
            "metadata",
            sa.JSON().with_variant(postgresql.JSONB(), "postgresql"),
            nullable=False,
        ),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column("embedding_model", sa.String(length=100), nullable=False),
        sa.Column(
            "embedding_dimensions",
            sa.Integer(),
            server_default=str(VECTOR_DIMENSIONS),
            nullable=False,
        ),
        sa.Column("embedding", VECTOR(VECTOR_DIMENSIONS), nullable=False),
        sa.Column(
            "indexed_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "document_type IN ('claim', 'template')",
            name="ck_rag_documents_document_type",
        ),
        sa.CheckConstraint(
            "length(trim(title)) > 0 AND length(trim(content)) > 0",
            name="ck_rag_documents_content",
        ),
        sa.CheckConstraint(
            "length(trim(document_id)) > 0 AND length(trim(embedding_model)) > 0",
            name="ck_rag_documents_identity",
        ),
        sa.CheckConstraint(
            "length(content_hash) = 64",
            name="ck_rag_documents_content_hash",
        ),
        sa.CheckConstraint(
            f"embedding_dimensions = {VECTOR_DIMENSIONS}",
            name="ck_rag_documents_embedding_dimensions",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "document_type",
            "document_id",
            name="uq_rag_documents_type_document_id",
        ),
    )
    op.create_index(
        "ix_rag_documents_document_type",
        "rag_documents",
        ["document_type"],
        unique=False,
    )
    op.create_index(
        "ix_rag_documents_embedding_hnsw",
        "rag_documents",
        ["embedding"],
        unique=False,
        postgresql_using="hnsw",
        postgresql_ops={"embedding": "vector_cosine_ops"},
    )


def downgrade() -> None:
    op.drop_index("ix_rag_documents_embedding_hnsw", table_name="rag_documents")
    op.drop_index("ix_rag_documents_document_type", table_name="rag_documents")
    op.drop_table("rag_documents")
