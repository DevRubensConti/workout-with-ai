import importlib.util
from pathlib import Path

from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import create_engine, inspect


def test_rag_documents_migration_supports_sqlite_tests(tmp_path, monkeypatch):
    migration_path = (
        Path(__file__).parents[1] / "migrations" / "versions" / "0018_rag_documents.py"
    )
    spec = importlib.util.spec_from_file_location("rag_documents_migration", migration_path)
    assert spec is not None and spec.loader is not None
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    engine = create_engine(f"sqlite:///{tmp_path / 'rag.db'}")
    try:
        with engine.begin() as connection:
            monkeypatch.setattr(
                migration,
                "op",
                Operations(MigrationContext.configure(connection)),
            )
            migration.upgrade()
            inspector = inspect(connection)
            assert "rag_documents" in inspector.get_table_names()
            assert {column["name"] for column in inspector.get_columns("rag_documents")} == {
                "id",
                "document_type",
                "document_id",
                "title",
                "content",
                "metadata",
                "content_hash",
                "embedding_model",
                "embedding_dimensions",
                "embedding",
                "indexed_at",
            }
            assert {index["name"] for index in inspector.get_indexes("rag_documents")} == {
                "ix_rag_documents_document_type",
                "ix_rag_documents_embedding_hnsw",
            }
            migration.downgrade()
            assert "rag_documents" not in inspect(connection).get_table_names()
    finally:
        engine.dispose()
