import json

import httpx
import pytest
from sqlalchemy import select

from src.scripts.index_rag_documents import (
    IndexDocument,
    load_index_documents,
    synchronize_documents,
)
from src.workouts.generator.embeddings import (
    EMBEDDING_DIMENSIONS,
    EmbeddingRequestError,
    request_embeddings,
)
from src.workouts.generator.models import RagDocument


def test_load_index_documents_builds_approved_claims_and_templates():
    documents = load_index_documents()

    assert len(documents) == 385
    assert sum(doc.document_type == "claim" for doc in documents) == 25
    assert sum(doc.document_type == "template" for doc in documents) == 360
    claim = next(doc for doc in documents if doc.document_type == "claim")
    assert claim.metadata["citation_id"].startswith("G:")
    assert claim.metadata["reference"]["id"] == claim.metadata["citation_id"]
    assert "Limitações:" in claim.content
    template = next(doc for doc in documents if doc.document_type == "template")
    assert template.metadata["review_status"] == "approved"
    assert "Objetivo:" in template.content


def test_embedding_request_uses_document_prefix_and_validates_dimensions():
    captured = []
    values = [0.25] * EMBEDDING_DIMENSIONS

    def handle(request):
        captured.append(request)
        return httpx.Response(200, json={"embeddings": [{"values": values}]})

    with httpx.Client(transport=httpx.MockTransport(handle)) as client:
        vectors = request_embeddings(
            client,
            ["title: volume | text: semanal"],
            "test-key",
            "gemini-embedding-2",
        )

    payload = json.loads(captured[0].content)
    assert captured[0].url.path.endswith(":batchEmbedContents")
    assert captured[0].headers["x-goog-api-key"] == "test-key"
    assert payload["requests"][0]["outputDimensionality"] == 768
    assert payload["requests"][0]["content"]["parts"][0]["text"].startswith("title:")
    assert vectors == [values]


def test_embedding_request_rejects_wrong_vector_size():
    def handle(_request):
        return httpx.Response(200, json={"embeddings": [{"values": [0.1]}]})

    with httpx.Client(transport=httpx.MockTransport(handle)) as client:
        with pytest.raises(EmbeddingRequestError, match="invalid embedding vector"):
            request_embeddings(client, ["document"], "test-key", "gemini-embedding-2")


def test_index_is_idempotent_and_removes_stale_documents(session_factory):
    docs = [
        IndexDocument(
            document_type="claim",
            document_id="claim-1",
            title="Claim one",
            content="Approved claim.",
            metadata={"citation_id": "G:claim-1"},
        ),
        IndexDocument(
            document_type="template",
            document_id="template-1",
            title="Template one",
            content="Approved template.",
            metadata={"review_status": "approved"},
        ),
    ]
    embedding_calls = []

    def fake_embed(texts):
        embedding_calls.append(list(texts))
        return [[0.125] * EMBEDDING_DIMENSIONS for _ in texts]

    first = synchronize_documents(
        docs,
        fake_embed,
        session_factory=session_factory,
        model="gemini-embedding-2",
    )
    updated_claim = IndexDocument(
        document_type="claim",
        document_id="claim-1",
        title="Claim one",
        content="Approved claim.",
        metadata={
            "citation_id": "G:claim-1",
            "reference": {"id": "G:claim-1", "text": "Claim source."},
        },
    )
    updated_docs = [updated_claim, docs[1]]
    second = synchronize_documents(
        updated_docs,
        fake_embed,
        session_factory=session_factory,
        model="gemini-embedding-2",
    )
    third = synchronize_documents(
        updated_docs[:1],
        fake_embed,
        session_factory=session_factory,
        model="gemini-embedding-2",
    )

    assert first.embedded == 2 and first.unchanged == 0 and first.deleted == 0
    assert second.embedded == 0 and second.unchanged == 2 and second.deleted == 0
    assert third.embedded == 0 and third.unchanged == 1 and third.deleted == 1
    assert len(embedding_calls) == 1
    with session_factory() as session:
        rows = session.scalars(select(RagDocument)).all()
    assert [(row.document_type, row.document_id) for row in rows] == [("claim", "claim-1")]
    assert rows[0].metadata_json["reference"]["id"] == "G:claim-1"


def test_index_reembeds_when_model_changes(session_factory):
    document = IndexDocument(
        document_type="claim",
        document_id="claim-1",
        title="Claim one",
        content="Approved claim.",
        metadata={"citation_id": "G:claim-1"},
    )
    calls = []

    def fake_embed(texts):
        calls.append(list(texts))
        return [[0.5] * EMBEDDING_DIMENSIONS for _ in texts]

    synchronize_documents(
        [document],
        fake_embed,
        session_factory=session_factory,
        model="gemini-embedding-2",
    )
    changed = synchronize_documents(
        [document],
        fake_embed,
        session_factory=session_factory,
        model="new-embedding-model",
    )

    assert changed.embedded == 1
    assert len(calls) == 2


def test_index_reembeds_when_content_hash_changes(session_factory):
    original = IndexDocument(
        document_type="claim",
        document_id="claim-1",
        title="Claim one",
        content="Original content.",
        metadata={"citation_id": "G:claim-1"},
    )
    updated = IndexDocument(
        document_type="claim",
        document_id="claim-1",
        title="Claim one",
        content="Updated content.",
        metadata={"citation_id": "G:claim-1"},
    )
    calls = []

    def fake_embed(texts):
        calls.append(list(texts))
        return [[0.5] * EMBEDDING_DIMENSIONS for _ in texts]

    synchronize_documents(
        [original],
        fake_embed,
        session_factory=session_factory,
        model="gemini-embedding-2",
    )
    changed = synchronize_documents(
        [updated],
        fake_embed,
        session_factory=session_factory,
        model="gemini-embedding-2",
    )

    assert changed.embedded == 1
    assert len(calls) == 2
    with session_factory() as session:
        stored = session.scalar(select(RagDocument).where(RagDocument.document_id == "claim-1"))
    assert stored is not None
    assert stored.content == "Updated content."
