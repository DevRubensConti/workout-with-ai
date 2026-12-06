"""Selecao deterministica e auditavel do catalogo enviado ao Ollama."""

from collections.abc import Sequence
from dataclasses import dataclass
from uuid import UUID

from src.workouts.exercises.models import Exercise
from src.workouts.generator.rules import LEVELS, MUSCLE_LABELS, Level
from src.workouts.generator.splits import Split
from src.workouts.generator.staples import SLOTS, is_guided_or_machine

ALTERNATIVES_PER_GROUP = 3
SELECTION_VERSION = "ollama-candidates-v1"


@dataclass(frozen=True)
class CandidateSelection:
    exercises: tuple[Exercise, ...]
    days: dict[str, tuple[UUID, ...]]
    warnings: tuple[str, ...]


def select_candidates(
    rows: Sequence[Exercise],
    split: Split,
    level: Level,
    available_equipment: list[str] | None,
    preferred_ids: list[UUID],
) -> CandidateSelection:
    """Recebe somente exercicios acessiveis e habilitados pelo usuario."""
    muscles = {item.muscle for day in split.days for item in day.items}
    equipment = (
        set(available_equipment) | {"body only"} if available_equipment is not None else None
    )
    eligible = {
        row.id: row
        for row in rows
        if row.muscle_group in muscles
        and row.level in LEVELS
        and LEVELS.index(row.level) <= LEVELS.index(level)
        and (equipment is None or row.equipment in equipment)
    }
    preferred = set(preferred_ids)
    if preferred - eligible.keys():
        raise ValueError(
            "Um exercício preferido está desabilitado, indisponível ou incompatível "
            "com o nível, os equipamentos ou a divisão. Revise os preferidos."
        )

    curated = {
        source_id
        for slots in SLOTS.values()
        for slot in slots
        for source_id in (*slot.candidates, *(slot.beginner_candidates or ()))
    }
    selected: dict[UUID, Exercise] = {}
    days: dict[str, tuple[UUID, ...]] = {}
    warnings: list[str] = []

    def pick(pool: list[Exercise], order: dict[str, int]) -> list[Exercise]:
        ranked = sorted(
            pool,
            key=lambda row: (
                row.id not in preferred,
                (
                    not is_guided_or_machine(row.source_id, row.equipment)
                    if level == "beginner"
                    else False
                ),
                order.get(row.source_id or "", len(order)),
                LEVELS.index(row.level),
                str(row.id),
            ),
        )
        chosen = [row for row in ranked if row.id in preferred]
        remaining = [row for row in ranked if row.id not in preferred]
        # A primeira opcao segue a curadoria; as seguintes diversificam equipamento.
        while remaining and len(chosen) < ALTERNATIVES_PER_GROUP:
            used_equipment = {row.equipment for row in chosen}
            index = next(
                (i for i, row in enumerate(remaining) if row.equipment not in used_equipment),
                0,
            )
            chosen.append(remaining.pop(index))
        return chosen

    for day in split.days:
        day_rows: dict[UUID, Exercise] = {}
        for item in day.items:
            muscle_rows = [row for row in eligible.values() if row.muscle_group == item.muscle]
            curated_available = False
            slots = [
                slot for slot in SLOTS[item.muscle] if item.slots is None or slot.name in item.slots
            ]
            for slot in slots:
                order = {source: i for i, source in enumerate(slot.ordered_for(level))}
                pool = [
                    row
                    for row in muscle_rows
                    if row.source == "free-exercise-db" and row.source_id in order
                ]
                curated_available = curated_available or bool(pool)
                for row in pick(pool, order):
                    day_rows[row.id] = row
                if not pool:
                    warnings.append(
                        f"{day.name}: sem candidato curado para "
                        f"{MUSCLE_LABELS[item.muscle]}/{slot.name} nos critérios informados."
                    )

            # Sem curadoria disponivel, os metadados fornecem alternativas por musculo,
            # nao equivalencia a um slot. Preferidos compativeis tambem podem entrar.
            if item.slots is None:
                groups: dict[tuple[str, str | None], list[Exercise]] = {}
                for row in muscle_rows:
                    is_curated = row.source == "free-exercise-db" and row.source_id in curated
                    if (
                        not is_curated
                        and (not curated_available or row.id in preferred)
                        and row.category in ("strength", "powerlifting")
                        and row.mechanic in ("compound", "isolation")
                    ):
                        groups.setdefault((row.mechanic, row.force), []).append(row)
                for group in sorted(groups, key=lambda group: (group[0], group[1] or "")):
                    for row in pick(groups[group], {}):
                        day_rows[row.id] = row
            if not any(row.muscle_group == item.muscle for row in day_rows.values()):
                raise ValueError(
                    f"Sem candidatos para {MUSCLE_LABELS[item.muscle]} em {day.name}. "
                    "Revise os equipamentos, o nível e os exercícios habilitados."
                )
        days[day.name] = tuple(day_rows)
        selected.update(day_rows)
    if preferred - selected.keys():
        raise ValueError(
            "Um exercício preferido não possui classificação compatível com os dias. "
            "Revise os preferidos ou os metadados do catálogo."
        )
    return CandidateSelection(tuple(selected.values()), days, tuple(dict.fromkeys(warnings)))
