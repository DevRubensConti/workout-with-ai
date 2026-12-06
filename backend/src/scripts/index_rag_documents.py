"""Idempotently index approved guideline claims and workout templates with Gemini embeddings."""

import argparse
import hashlib
import json
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import httpx
from pydantic import ValidationError
from sqlalchemy import delete, select

from src.config import get_settings
from src.database import SessionLocal
from src.scripts.validate_workout_templates import (
    WorkoutTemplateDataset,
    validate_guidelines,
)
from src.workouts.generator import rules
from src.workouts.generator.embeddings import (
    EMBEDDING_DIMENSIONS,
    EmbeddingRequestError,
    request_embeddings,
)
from src.workouts.generator.evidence import (
    guideline_citation_id,
    guideline_reference_payload,
)
from src.workouts.generator.models import RagDocument

DATA_DIR = Path(__file__).parents[2] / "data"
DEFAULT_GUIDELINES_PATH = DATA_DIR / "guidelines.json"
DEFAULT_TEMPLATES_PATH = DATA_DIR / "workout_templates.json"
EMBEDDING_BATCH_SIZE = 16
DOCUMENT_TYPES = ("claim", "template")


@dataclass(frozen=True)
class IndexDocument:
    document_type: Literal["claim", "template"]
    document_id: str
    title: str
    content: str
    metadata: dict

    @property
    def embedding_text(self) -> str:
        return f"title: {self.title} | text: {self.content}"

    @property
    def content_hash(self) -> str:
        return hashlib.sha256(self.embedding_text.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class IndexSummary:
    embedded: int
    unchanged: int
    deleted: int


def _format_recommendation(recommendation: dict | None) -> str:
    if recommendation is None:
        return "Sem recomendação numérica."
    maximum = "sem máximo" if recommendation["max"] is None else str(recommendation["max"])
    return (
        f"{recommendation['variable']}: {recommendation['min']}–{maximum} "
        f"{recommendation['unit']}."
    )


def _claim_document(claim: dict, sources_by_id: dict[str, dict]) -> IndexDocument:
    citation = guideline_reference_payload(claim, sources_by_id)
    population = claim["population"]
    lines = [
        f"Tópico: {claim['topic']}.",
        f"Claim: {claim['claim']}",
        f"Resumo: {claim['summary']}",
        f"Desfecho: {', '.join(claim['outcomes'])}.",
        _format_recommendation(claim["recommendation"]),
        f"População: {population['description']}.",
        f"Faixas etárias: {', '.join(population['age_groups'])}.",
        f"Nível de treinamento: {', '.join(population['training_status'])}.",
    ]
    if claim["applies_when"]:
        lines.append(f"Aplicação: {'; '.join(claim['applies_when'])}.")
    if claim["limitations"]:
        lines.append(f"Limitações: {' '.join(claim['limitations'])}")
    if claim["do_not_cite"]:
        lines.append(f"Não generalizar para: {' '.join(claim['do_not_cite'])}")
    lines.extend(
        [
            f"Força da evidência: {claim['evidence']['strength']}.",
            f"Fontes: {citation['text']}",
        ]
    )
    source_ids = [reference["source_id"] for reference in claim["sources"]]
    return IndexDocument(
        document_type="claim",
        document_id=claim["id"],
        title=f"{claim['topic']}: {claim['claim']}",
        content="\n".join(lines),
        metadata={
            "claim_id": claim["id"],
            "citation_id": guideline_citation_id(claim["id"]),
            "reference": citation,
            "topic": claim["topic"],
            "outcomes": claim["outcomes"],
            "population": population,
            "applies_when": claim["applies_when"],
            "limitations": claim["limitations"],
            "source_ids": source_ids,
            "review_status": claim["review"]["status"],
        },
    )


def _template_document(template: dict) -> IndexDocument:
    lines = [
        f"Objetivo: {template['goal']}.",
        f"Nível: {template['level']}.",
        f"Dias por semana: {template['days_per_week']}.",
        f"Divisão: {template['split_style']}.",
        f"Minutos por sessão: {template['session_minutes']}.",
        f"Equipamento: {template['equipment_profile']}; "
        f"itens: {', '.join(template['equipment']) or 'não especificado'}.",
        f"Músculos em foco: {', '.join(template['focus_muscles']) or 'não especificado'}.",
    ]
    for day in template["days"]:
        lines.append(
            f"Dia {day['name']}; foco: {', '.join(day['focus_muscles']) or 'não especificado'}."
        )
        for exercise in day["exercises"]:
            lines.append(
                f"Exercício {exercise['exercise_source_id']}; função {exercise['role']}; "
                f"{exercise['sets']} séries de {exercise['reps_min']}–{exercise['reps_max']} "
                f"repetições; descanso {exercise['rest_seconds']} segundos."
            )
            if exercise["notes"]:
                lines.append(f"Nota: {exercise['notes']}")
    if template["weekly_volume"]:
        lines.append(
            "Volume semanal: "
            + "; ".join(
                f"{item['muscle']} {item['sets']} séries (meta {item['target']})"
                for item in template["weekly_volume"]
            )
            + "."
        )
    lines.extend(
        [
            f"Racional: {template['rationale']}",
            f"Adaptações: {template['adaptation_notes']}",
        ]
    )
    if template["warnings"]:
        lines.append(f"Avisos: {' '.join(template['warnings'])}")

    return IndexDocument(
        document_type="template",
        document_id=template["id"],
        title=(
            f"Modelo {template['goal']} {template['level']}: "
            f"{template['split_style']} em {template['days_per_week']} dias"
        ),
        content="\n".join(lines),
        metadata={
            "template_id": template["id"],
            "goal": template["goal"],
            "level": template["level"],
            "days_per_week": template["days_per_week"],
            "session_minutes": template["session_minutes"],
            "split_style": template["split_style"],
            "auto_default": template["auto_default"],
            "equipment_profile": template["equipment_profile"],
            "equipment": template["equipment"],
            "focus_muscles": template["focus_muscles"],
            "reference_ids": template["reference_ids"],
            "rule_reference_ids": template["rule_reference_ids"],
            "rules_version": template["rules_version"],
            "review_status": template["review_status"],
        },
    )


def load_index_documents(
    guidelines_path: Path = DEFAULT_GUIDELINES_PATH,
    templates_path: Path = DEFAULT_TEMPLATES_PATH,
) -> list[IndexDocument]:
    guidelines, guideline_errors = validate_guidelines(guidelines_path)
    if guideline_errors:
        raise ValueError("Guidelines validation failed: " + "; ".join(guideline_errors))
    try:
        dataset = WorkoutTemplateDataset.model_validate(
            json.loads(templates_path.read_text(encoding="utf-8-sig"))
        )
    except (OSError, json.JSONDecodeError, ValidationError) as error:
        raise ValueError(f"Workout-template validation failed: {error}") from error

    if dataset.rules_version != rules.RULES_VERSION:
        raise ValueError(
            f"Template rules version {dataset.rules_version!r} does not match "
            f"runtime {rules.RULES_VERSION!r}."
        )

    claims = guidelines["claims"]
    claim_ids = {claim["id"] for claim in claims}
    rule_reference_ids = set(rules.REFERENCES)
    documents = [
        _claim_document(
            claim,
            {source["id"]: source for source in guidelines["sources"]},
        )
        for claim in claims
    ]
    for template in dataset.templates:
        if not set(template.reference_ids) <= claim_ids:
            raise ValueError(f"Template {template.id!r} has unknown guideline claim IDs.")
        if not set(template.rule_reference_ids) <= rule_reference_ids:
            raise ValueError(f"Template {template.id!r} has unknown rule reference IDs.")
        documents.append(_template_document(template.model_dump()))

    keys = [(document.document_type, document.document_id) for document in documents]
    if len(keys) != len(set(keys)):
        raise ValueError("The source datasets contain duplicate RAG document identifiers.")
    return documents


def _chunks(items: Sequence[IndexDocument], size: int):
    for start in range(0, len(items), size):
        yield items[start : start + size]


def _existing_documents(session_factory) -> dict[tuple[str, str], tuple[str, str, int]]:
    with session_factory() as session:
        rows = session.execute(
            select(
                RagDocument.document_type,
                RagDocument.document_id,
                RagDocument.content_hash,
                RagDocument.embedding_model,
                RagDocument.embedding_dimensions,
            ).where(RagDocument.document_type.in_(DOCUMENT_TYPES))
        )
        return {
            (row.document_type, row.document_id): (
                row.content_hash,
                row.embedding_model,
                row.embedding_dimensions,
            )
            for row in rows
        }


def _write_document(
    session,
    document: IndexDocument,
    model: str,
    embedding: list[float] | None,
) -> None:
    row = session.scalar(
        select(RagDocument).where(
            RagDocument.document_type == document.document_type,
            RagDocument.document_id == document.document_id,
        )
    )
    if row is None:
        if embedding is None:
            raise RuntimeError(
                f"Indexed document {document.document_type}/{document.document_id} "
                "disappeared during synchronization."
            )
        session.add(
            RagDocument(
                document_type=document.document_type,
                document_id=document.document_id,
                title=document.title,
                content=document.content,
                metadata_json=document.metadata,
                content_hash=document.content_hash,
                embedding_model=model,
                embedding_dimensions=EMBEDDING_DIMENSIONS,
                embedding=embedding,
            )
        )
        return

    row.title = document.title
    row.content = document.content
    row.metadata_json = document.metadata
    row.content_hash = document.content_hash
    row.embedding_model = model
    row.embedding_dimensions = EMBEDDING_DIMENSIONS
    if embedding is not None:
        row.embedding = embedding


def synchronize_documents(
    documents: Sequence[IndexDocument],
    embed_batch: Callable[[Sequence[str]], list[list[float]]],
    *,
    session_factory=SessionLocal,
    model: str,
) -> IndexSummary:
    existing = _existing_documents(session_factory)
    current_keys = {(doc.document_type, doc.document_id) for doc in documents}
    needs_embedding = [
        document
        for document in documents
        if existing.get((document.document_type, document.document_id))
        != (document.content_hash, model, EMBEDDING_DIMENSIONS)
    ]
    unchanged = [document for document in documents if document not in needs_embedding]

    for batch in _chunks(needs_embedding, EMBEDDING_BATCH_SIZE):
        vectors = embed_batch([document.embedding_text for document in batch])
        if len(vectors) != len(batch):
            raise EmbeddingRequestError("Embedding batch returned an unexpected vector count.")
        if any(len(vector) != EMBEDDING_DIMENSIONS for vector in vectors):
            raise EmbeddingRequestError("Embedding batch returned an unexpected vector dimension.")
        with session_factory() as session, session.begin():
            for document, vector in zip(batch, vectors, strict=True):
                _write_document(session, document, model, vector)

    if unchanged:
        with session_factory() as session, session.begin():
            for document in unchanged:
                _write_document(session, document, model, None)

    deleted = 0
    with session_factory() as session, session.begin():
        for document_type in DOCUMENT_TYPES:
            active_ids = {
                document_id for kind, document_id in current_keys if kind == document_type
            }
            query = delete(RagDocument).where(RagDocument.document_type == document_type)
            if active_ids:
                query = query.where(RagDocument.document_id.not_in(active_ids))
            result = session.execute(query)
            deleted += result.rowcount

    return IndexSummary(
        embedded=len(needs_embedding),
        unchanged=len(unchanged),
        deleted=deleted,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--guidelines", type=Path, default=DEFAULT_GUIDELINES_PATH)
    parser.add_argument("--templates", type=Path, default=DEFAULT_TEMPLATES_PATH)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    documents = load_index_documents(args.guidelines, args.templates)
    counts = {
        document_type: sum(doc.document_type == document_type for doc in documents)
        for document_type in DOCUMENT_TYPES
    }
    if args.dry_run:
        print(f"Validated {len(documents)} documents: {counts}")
        return

    settings = get_settings()
    api_key = settings.GEMINI_API_KEY
    if api_key is None or not api_key.get_secret_value().strip():
        raise SystemExit("Set GEMINI_API_KEY before generating document embeddings.")

    model = settings.GEMINI_EMBEDDING_MODEL
    with httpx.Client(timeout=settings.GEMINI_TIMEOUT_SECONDS) as client:
        summary = synchronize_documents(
            documents,
            lambda texts: request_embeddings(
                client,
                texts,
                api_key.get_secret_value(),
                model,
            ),
            model=model,
        )
    print(
        f"Index synchronized: {summary.embedded} embedded, "
        f"{summary.unchanged} unchanged, {summary.deleted} stale documents removed."
    )


if __name__ == "__main__":
    main()
