"""Semantic retrieval for approved workout guidance and examples."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

import httpx
from loguru import logger
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from src.config import get_settings
from src.workouts.ai_provider import AiUnavailableError
from src.workouts.generator import rules
from src.workouts.generator.embeddings import (
    EMBEDDING_DIMENSIONS,
    EmbeddingRequestError,
    request_embeddings,
)
from src.workouts.generator.models import RagDocument

CLAIMS_PER_QUERY = 5
TEMPLATES_PER_QUERY = 3


@dataclass(frozen=True)
class RetrievedRagContext:
    guidelines: list[dict[str, object]]
    templates: list[dict[str, str]]
    references: dict[str, dict[str, str | None]]


def _approved_documents(
    db: Session,
    document_type: Literal["claim", "template"],
    vector: Sequence[float],
    model: str,
) -> list[RagDocument]:
    statement = select(RagDocument).where(
        RagDocument.document_type == document_type,
        RagDocument.embedding_model == model,
        RagDocument.embedding_dimensions == EMBEDDING_DIMENSIONS,
        RagDocument.metadata_json["review_status"].as_string() == "approved",
    )
    if document_type == "template":
        statement = statement.where(
            RagDocument.metadata_json["rules_version"].as_string() == rules.RULES_VERSION
        )
    limit = CLAIMS_PER_QUERY if document_type == "claim" else TEMPLATES_PER_QUERY
    statement = (
        statement.order_by(RagDocument.embedding.cosine_distance(list(vector)))
        .limit(limit)
    )
    return list(db.scalars(statement).all())


def retrieve_rag_context(db: Session, query: str) -> RetrievedRagContext:
    settings = get_settings()
    key = settings.GEMINI_API_KEY
    if key is None or not key.get_secret_value().strip():
        raise AiUnavailableError("A busca RAG precisa da chave de API do Gemini.")

    try:
        with httpx.Client(timeout=settings.GEMINI_TIMEOUT_SECONDS) as client:
            vector = request_embeddings(
                client,
                [query],
                key.get_secret_value(),
                settings.GEMINI_EMBEDDING_MODEL,
            )[0]
    except EmbeddingRequestError:
        logger.warning("Falha ao gerar embedding para a busca RAG.")
        raise AiUnavailableError(
            "Não foi possível consultar a base de evidências. Tente novamente."
        ) from None

    try:
        claims = _approved_documents(db, "claim", vector, settings.GEMINI_EMBEDDING_MODEL)
        templates = _approved_documents(db, "template", vector, settings.GEMINI_EMBEDDING_MODEL)
    except SQLAlchemyError:
        logger.warning("Falha na consulta vetorial da base RAG.")
        raise AiUnavailableError(
            "A base de evidências está indisponível. Verifique a configuração do banco."
        ) from None

    if not claims and not templates:
        raise AiUnavailableError(
            "A base RAG não tem documentos indexados para este modelo. "
            "Sincronize os documentos antes de gerar treinos."
        )

    guidelines: list[dict[str, object]] = []
    references: dict[str, dict[str, str | None]] = {}
    for document in claims:
        citation_id = document.metadata_json.get("citation_id")
        reference = document.metadata_json.get("reference")
        if (
            not isinstance(citation_id, str)
            or not isinstance(reference, dict)
            or reference.get("id") != citation_id
            or not isinstance(reference.get("text"), str)
        ):
            raise AiUnavailableError(
                "Os metadados da base RAG estão desatualizados. "
                "Execute novamente o indexador de documentos."
            )
        references[citation_id] = reference
        guidelines.append(
            {
                "citation_id": citation_id,
                "content": document.content,
                "reference": reference,
            }
        )

    return RetrievedRagContext(
        guidelines=guidelines,
        templates=[
            {"title": document.title, "content": document.content} for document in templates
        ],
        references=references,
    )
