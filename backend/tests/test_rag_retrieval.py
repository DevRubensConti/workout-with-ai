from types import SimpleNamespace

import pytest
from pydantic import SecretStr

from src.workouts.ai_provider import AiUnavailableError
from src.workouts.generator import rag_retrieval
from src.workouts.generator.embeddings import EmbeddingRequestError


class FakeResult:
    def __init__(self, rows):
        self.rows = rows

    def all(self):
        return self.rows


class FakeSession:
    def __init__(self, results):
        self.results = iter(results)
        self.statements = []

    def scalars(self, statement):
        self.statements.append(statement)
        return FakeResult(next(self.results))


def _document(document_type, document_id, title, content, metadata):
    return SimpleNamespace(
        document_type=document_type,
        document_id=document_id,
        title=title,
        content=content,
        metadata_json=metadata,
    )


def _settings():
    return SimpleNamespace(
        GEMINI_API_KEY=SecretStr("test-key"),
        GEMINI_TIMEOUT_SECONDS=5,
        GEMINI_EMBEDDING_MODEL="gemini-embedding-2",
    )


def test_retrieve_rag_context_returns_approved_sources_and_references(monkeypatch):
    claims = []
    citations = {}
    for index in range(rag_retrieval.CLAIMS_PER_QUERY):
        citation_id = f"G:volume-claim-{index}"
        citation = {
            "id": citation_id,
            "text": "Artigo e fonte de referencia.",
            "kind": "Diretriz recuperada",
            "doi": None,
            "population_note": "Adultos.",
        }
        citations[citation_id] = citation
        claims.append(
            _document(
                "claim",
                f"volume-claim-{index}",
                "Volume semanal",
                f"Claim aprovado {index}.",
                {
                    "review_status": "approved",
                    "citation_id": citation_id,
                    "reference": citation,
                },
            )
        )
    template = _document(
        "template",
        "template-1",
        "Modelo de hipertrofia",
        "Exemplo de divisao.",
        {"review_status": "approved", "rules_version": "current"},
    )
    session = FakeSession([claims, [template]])
    requests = []
    monkeypatch.setattr(rag_retrieval, "get_settings", _settings)
    monkeypatch.setattr(
        rag_retrieval,
        "request_embeddings",
        lambda _, texts, key, model: (
            requests.append((list(texts), key, model)) or [[0.25] * 768]
        ),
    )

    result = rag_retrieval.retrieve_rag_context(session, "Objetivo: hipertrofia.")

    assert requests == [
        (["Objetivo: hipertrofia."], "test-key", "gemini-embedding-2")
    ]
    assert len(result.guidelines) == rag_retrieval.CLAIMS_PER_QUERY
    assert result.guidelines[0]["citation_id"] == "G:volume-claim-0"
    assert result.guidelines[0]["content"] == "Claim aprovado 0."
    assert result.references == citations
    assert result.templates == [
        {"title": "Modelo de hipertrofia", "content": "Exemplo de divisao."}
    ]
    assert [statement._limit_clause.value for statement in session.statements] == [5, 3]


def test_retrieve_rag_context_surfaces_embedding_failure(monkeypatch):
    monkeypatch.setattr(rag_retrieval, "get_settings", _settings)

    def fail_embedding(*_):
        raise EmbeddingRequestError("sensitive provider detail")

    monkeypatch.setattr(rag_retrieval, "request_embeddings", fail_embedding)

    with pytest.raises(AiUnavailableError, match="consultar a base de evidências") as error:
        rag_retrieval.retrieve_rag_context(FakeSession([]), "query")

    assert "sensitive provider detail" not in str(error.value)
