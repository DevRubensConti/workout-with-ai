from sqlalchemy import select

from src.workouts.generator.models import RagDocument


def test_rag_document_persists_metadata_and_768_dimension_embedding(session_factory):
    embedding = [0.125] * 768
    with session_factory() as session, session.begin():
        session.add(
            RagDocument(
                document_type="claim",
                document_id="volume-hipertrofia-01",
                title="Volume semanal",
                content="Recomendação e limitações.",
                metadata_json={"claim_id": "volume-hipertrofia-01"},
                content_hash="a" * 64,
                embedding_model="gemini-embedding-2",
                embedding=embedding,
            )
        )

    with session_factory() as session:
        stored = session.scalar(
            select(RagDocument).where(RagDocument.document_id == "volume-hipertrofia-01")
        )

    assert stored is not None
    assert stored.document_type == "claim"
    assert stored.metadata_json == {"claim_id": "volume-hipertrofia-01"}
    assert stored.embedding_dimensions == 768
    assert stored.embedding == embedding
