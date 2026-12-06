import uuid
from datetime import datetime
from typing import Any

from pgvector.sqlalchemy import VECTOR
from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from src.database import Base

VECTOR_DIMENSIONS = 768


class RagDocument(Base):
    __tablename__ = "rag_documents"
    __table_args__ = (
        CheckConstraint(
            "document_type IN ('claim', 'template')",
            name="ck_rag_documents_document_type",
        ),
        CheckConstraint(
            "length(trim(title)) > 0 AND length(trim(content)) > 0",
            name="ck_rag_documents_content",
        ),
        CheckConstraint(
            "length(trim(document_id)) > 0 AND length(trim(embedding_model)) > 0",
            name="ck_rag_documents_identity",
        ),
        CheckConstraint(
            "length(content_hash) = 64",
            name="ck_rag_documents_content_hash",
        ),
        CheckConstraint(
            f"embedding_dimensions = {VECTOR_DIMENSIONS}",
            name="ck_rag_documents_embedding_dimensions",
        ),
        UniqueConstraint(
            "document_type",
            "document_id",
            name="uq_rag_documents_type_document_id",
        ),
        Index("ix_rag_documents_document_type", "document_type"),
        Index(
            "ix_rag_documents_embedding_hnsw",
            "embedding",
            postgresql_using="hnsw",
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    document_type: Mapped[str] = mapped_column(String(16), nullable=False)
    document_id: Mapped[str] = mapped_column(String(160), nullable=False)
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(
        "metadata",
        JSON().with_variant(JSONB(), "postgresql"),
        nullable=False,
        default=dict,
    )
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    embedding_model: Mapped[str] = mapped_column(String(100), nullable=False)
    embedding_dimensions: Mapped[int] = mapped_column(
        Integer, nullable=False, default=VECTOR_DIMENSIONS, server_default=str(VECTOR_DIMENSIONS)
    )
    embedding: Mapped[list[float]] = mapped_column(VECTOR(VECTOR_DIMENSIONS), nullable=False)
    indexed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
