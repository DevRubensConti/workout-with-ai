from uuid import UUID

import pytest
from pydantic import ValidationError

from src.workouts.exercises.models import Exercise
from src.workouts.generator.candidates import select_candidates
from src.workouts.generator.schemas import AiGenerateIn
from src.workouts.generator.splits import DayTemplate, Item, Split
from src.workouts.generator.staples import SLOTS


def exercise(number, *, source_id=None, equipment="dumbbell", **values):
    return Exercise(
        id=UUID(int=number),
        source="free-exercise-db",
        source_id=source_id or f"custom-{number}",
        name=f"Exercise {number}",
        muscle_group="chest",
        level="beginner",
        equipment=equipment,
        category="strength",
        mechanic="compound",
        force="push",
        **values,
    )


def split(slots=None):
    return Split("Test", (DayTemplate("Day", (Item("chest", slots),)),))


def press_rows():
    return [
        exercise(index + 1, source_id=source, equipment="barbell" if index < 2 else "machine")
        for index, source in enumerate(SLOTS["chest"][0].candidates)
    ]


def test_curated_selection_is_order_independent_and_diversifies_equipment():
    rows = press_rows()
    result = select_candidates(rows, split(("press",)), "intermediate", None, [])
    reversed_result = select_candidates(rows[::-1], split(("press",)), "intermediate", None, [])
    assert result == reversed_result
    assert len(result.exercises) == 3
    assert [row.id for row in result.exercises] == [rows[i].id for i in (0, 2, 1)]
    assert result.days == {"Day": tuple(row.id for row in result.exercises)}
    assert not result.warnings


def test_beginner_selection_prioritizes_guided_and_machine_candidates():
    rows = press_rows()
    rows[0].equipment = "barbell"
    rows[2].equipment = "machine"
    result = select_candidates(rows, split(("press",)), "beginner", None, [])
    assert result.exercises[0].equipment == "machine"


def test_all_explicit_preferences_survive_group_limit():
    rows = press_rows()
    preferred = [row.id for row in rows[-4:]]
    result = select_candidates(rows, split(("press",)), "intermediate", None, preferred)
    assert {row.id for row in result.exercises} == set(preferred)


def test_level_filter_and_bodyweight_always_available():
    rows = press_rows()
    rows[0].level = "expert"
    rows[1].level = None
    rows[2].equipment = "body only"
    result = select_candidates(rows, split(("press",)), "beginner", [], [])
    assert result.exercises == (rows[2],)
    with pytest.raises(ValueError, match="preferido"):
        select_candidates(rows, split(("press",)), "beginner", [], [rows[0].id])


@pytest.mark.parametrize("preferred", [UUID(int=999), UUID(int=1)])
def test_unavailable_or_incompatible_preferences_are_rejected(preferred):
    rows = press_rows()
    with pytest.raises(ValueError, match="preferido"):
        select_candidates(rows, split(("press",)), "beginner", [], [preferred])


def test_restricted_days_do_not_admit_other_slots_or_spoofed_curated_ids():
    press = press_rows()[0]
    fly = exercise(20, source_id=SLOTS["chest"][2].candidates[0])
    spoof = exercise(21, source_id=press.source_id)
    spoof.source = "manual"
    result = select_candidates([press, fly, spoof], split(("press",)), "intermediate", None, [])
    assert result.exercises == (press,)
    with pytest.raises(ValueError, match="classificação"):
        select_candidates([press, fly, spoof], split(("press",)), "intermediate", None, [spoof.id])
    with pytest.raises(ValueError, match="Sem candidatos"):
        select_candidates([fly, spoof], split(("press",)), "intermediate", None, [])


def test_supplemental_metadata_only_used_as_fallback_or_explicit_preference():
    custom = exercise(100)
    press = press_rows()[0]
    result = select_candidates([press, custom], split(), "intermediate", None, [])
    assert result.exercises == (press,)
    assert len(result.warnings) == 2  # incline and fly are not represented
    result = select_candidates([press, custom], split(), "intermediate", None, [custom.id])
    assert {row.id for row in result.exercises} == {press.id, custom.id}
    result = select_candidates([custom], split(), "intermediate", None, [])
    assert result.exercises == (custom,)
    assert len(result.warnings) == 3
    custom.category = "stretching"
    with pytest.raises(ValueError, match="Sem candidatos"):
        select_candidates([custom], split(), "intermediate", None, [])


def test_supplemental_groups_keep_distinct_mechanic_and_force_metadata():
    rows = [exercise(index) for index in range(1, 7)]
    for row in rows[3:]:
        row.mechanic = "isolation"
    result = select_candidates(rows, split(), "beginner", None, [])
    assert len(result.exercises) == 6
    assert {row.mechanic for row in result.exercises} == {"compound", "isolation"}


@pytest.mark.parametrize(
    "values",
    [
        {"available_equipment": [""]},
        {"available_equipment": [" "]},
        {"available_equipment": ["a" * 81]},
        {"available_equipment": ["dumbbell"] * 31},
        {"preferred_exercise_ids": [str(UUID(int=1))] * 11},
        {"preferred_exercise_ids": ["invalid"]},
        {"provider": "gemini", "consent_version": "gemini-training-v1", "available_equipment": []},
    ],
)
def test_structured_input_validation(values):
    body = {
        "goal": "hypertrophy",
        "level": "beginner",
        "days_per_week": 3,
        "session_minutes": 60,
        "provider": "ollama",
        "ai_consent": True,
        "consent_version": "ollama-training-v1",
    }
    with pytest.raises(ValidationError):
        AiGenerateIn.model_validate({**body, **values})
