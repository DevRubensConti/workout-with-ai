"""Validate the AI workout-template dataset against the current generator and catalog."""

import argparse
import json
import math
from collections import Counter, defaultdict
from pathlib import Path
from typing import Literal

from jsonschema import Draft202012Validator, FormatChecker
from jsonschema.exceptions import SchemaError
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from src.scripts.import_exercises import load_catalog
from src.workouts.generator import rules
from src.workouts.generator.splits import SplitStyle, get_split, styles_for
from src.workouts.generator.staples import SLOTS

Goal = Literal["hypertrophy", "strength", "fat_loss", "general_health"]
Level = Literal["beginner", "intermediate", "expert"]
Muscle = Literal[
    "chest",
    "lats",
    "middle back",
    "shoulders",
    "quadriceps",
    "hamstrings",
    "glutes",
    "biceps",
    "triceps",
    "calves",
    "abdominals",
]


class TemplateExercise(BaseModel):
    model_config = ConfigDict(extra="forbid")

    exercise_source_id: str = Field(min_length=1)
    role: Literal["compound", "isolation"]
    sets: int = Field(ge=rules.MIN_SETS_PER_EXERCISE, le=rules.MAX_SETS_PER_EXERCISE)
    reps_min: int = Field(ge=1)
    reps_max: int = Field(ge=1)
    rest_seconds: int = Field(ge=1)
    notes: str | None = None


class TemplateDay(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1)
    focus_muscles: list[Muscle]
    estimated_minutes: int = Field(ge=1)
    exercises: list[TemplateExercise] = Field(min_length=1)


class WeeklyVolume(BaseModel):
    model_config = ConfigDict(extra="forbid")

    muscle: Muscle
    sets: float = Field(ge=0)
    target: int = Field(ge=0)


class WorkoutTemplate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1)
    review_status: Literal["approved"]
    reviewed_by: str | None
    reviewed_at: str | None
    goal: Goal
    level: Level
    days_per_week: int = Field(ge=2, le=6)
    session_minutes: int = Field(ge=30, le=120)
    split_style: SplitStyle
    auto_default: bool
    equipment_profile: str = Field(min_length=1)
    equipment: list[str]
    focus_muscles: list[Muscle] = Field(max_length=3)
    days: list[TemplateDay]
    weekly_volume: list[WeeklyVolume]
    rationale: str
    adaptation_notes: str
    warnings: list[str]
    reference_ids: list[str]
    rule_reference_ids: list[str]
    rules_version: str


class WorkoutTemplateDataset(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: Literal[1]
    generated_at: str
    generator: str = Field(min_length=1)
    rules_version: str
    notes: str
    templates: list[WorkoutTemplate] = Field(min_length=1)


def validate_guidelines(guidelines_path: Path) -> tuple[dict, list[str]]:
    guidelines = json.loads(guidelines_path.read_text(encoding="utf-8-sig"))
    if not isinstance(guidelines, dict):
        raise ValueError("guidelines must be a JSON object")
    schema_reference = guidelines.get("$schema")
    if not isinstance(schema_reference, str):
        raise ValueError("guidelines must declare a relative $schema path")
    schema_path = Path(schema_reference)
    if schema_path.is_absolute() or ".." in schema_path.parts:
        raise ValueError("guidelines $schema must be a local relative path")
    schema_file = guidelines_path.parent / schema_path
    schema = json.loads(schema_file.read_text(encoding="utf-8-sig"))
    Draft202012Validator.check_schema(schema)
    validator = Draft202012Validator(schema, format_checker=FormatChecker())
    issues = sorted(
        validator.iter_errors(guidelines),
        key=lambda issue: tuple(str(part) for part in issue.absolute_path),
    )
    errors = [
        f"guidelines schema at "
        f"{'/'.join(str(part) for part in issue.absolute_path) or '<root>'}: {issue.message}"
        for issue in issues[:20]
    ]
    if len(issues) > 20:
        errors.append(f"guidelines schema: {len(issues) - 20} additional validation errors")

    sources = guidelines.get("sources")
    claims = guidelines.get("claims")
    if not isinstance(sources, list) or not isinstance(claims, list):
        return guidelines, errors
    source_ids = [
        source["id"]
        for source in sources
        if isinstance(source, dict) and isinstance(source.get("id"), str)
    ]
    claim_ids = [
        claim["id"]
        for claim in claims
        if isinstance(claim, dict) and isinstance(claim.get("id"), str)
    ]
    if len(source_ids) != len(set(source_ids)):
        errors.append("guidelines contains duplicate source IDs")
    if len(claim_ids) != len(set(claim_ids)):
        errors.append("guidelines contains duplicate claim IDs")
    source_id_set = set(source_ids)
    for claim in claims:
        if not isinstance(claim, dict):
            continue
        claim_id = claim.get("id", "<unknown>")
        for reference in claim.get("sources", []):
            source_id = reference.get("source_id") if isinstance(reference, dict) else None
            if isinstance(source_id, str) and source_id not in source_id_set:
                errors.append(
                    f"guidelines claim {claim_id!r} references unknown source "
                    f"{source_id!r}"
                )
    known_source_ids = set(source_ids)
    for source in sources:
        if (
            isinstance(source, dict)
            and source.get("superseded_by") is not None
            and source["superseded_by"] not in known_source_ids
        ):
            errors.append(
                f"guidelines source {source.get('id')!r} superseded_by references "
                f"unknown source {source['superseded_by']!r}"
            )
    return guidelines, errors


def validate_dataset(
    templates_path: Path,
    catalog_path: Path,
    guidelines_path: Path,
) -> tuple[WorkoutTemplateDataset, list[str]]:
    raw_dataset = json.loads(templates_path.read_text(encoding="utf-8-sig"))
    dataset = WorkoutTemplateDataset.model_validate(raw_dataset)
    catalog = {exercise.id: exercise for exercise in load_catalog(catalog_path)}
    guidelines, guideline_errors = validate_guidelines(guidelines_path)
    guideline_claims = guidelines.get("claims", [])
    claim_ids = {
        claim["id"]
        for claim in guideline_claims
        if isinstance(claim, dict) and isinstance(claim.get("id"), str)
    }
    rule_reference_ids = set(rules.REFERENCES)
    curated_roles: dict[str, set[str]] = defaultdict(set)
    for slots in SLOTS.values():
        for slot in slots:
            for source_id in (*slot.candidates, *(slot.beginner_candidates or ())):
                curated_roles[source_id].add(slot.role)

    errors: list[str] = list(guideline_errors)
    warnings: list[str] = []
    approved_claims_without_reviewer = 0
    for claim in guideline_claims:
        review = claim.get("review") if isinstance(claim, dict) else None
        if isinstance(review, dict) and review.get("status") == "approved":
            if not review.get("reviewed_by") or not review.get("reviewed_at"):
                approved_claims_without_reviewer += 1
    if approved_claims_without_reviewer:
        warnings.append(
            f"{approved_claims_without_reviewer} approved guideline claims have no "
            "reviewer/date metadata."
        )
    if dataset.rules_version != rules.RULES_VERSION:
        errors.append(
            f"dataset rules_version={dataset.rules_version!r}; runtime={rules.RULES_VERSION!r}"
        )

    template_ids = [template.id for template in dataset.templates]
    duplicates = sorted(
        template_id for template_id, count in Counter(template_ids).items() if count > 1
    )
    if duplicates:
        errors.append(f"duplicate template IDs: {duplicates[:10]}")

    missing_catalog_ids: set[str] = set()
    uncurated_occurrences = 0
    uncurated_ids: set[str] = set()
    exercise_occurrences = 0
    approved_without_reviewer = 0

    for template in dataset.templates:
        label = template.id
        if template.rules_version != rules.RULES_VERSION:
            errors.append(f"{label}: stale rules_version={template.rules_version!r}")

        if not set(template.reference_ids) <= claim_ids:
            errors.append(
                f"{label}: unknown guideline claim IDs "
                f"{sorted(set(template.reference_ids) - claim_ids)}"
            )
        if not set(template.rule_reference_ids) <= rule_reference_ids:
            errors.append(
                f"{label}: unknown rule reference IDs "
                f"{sorted(set(template.rule_reference_ids) - rule_reference_ids)}"
            )
        if template.reviewed_by is None or template.reviewed_at is None:
            approved_without_reviewer += 1

        if template.split_style not in styles_for(template.days_per_week):
            errors.append(
                f"{label}: split {template.split_style!r} is unavailable for "
                f"{template.days_per_week} days"
            )
            continue

        split = get_split(template.split_style, template.days_per_week)
        expected_day_names = [day.name for day in split.days]
        if [day.name for day in template.days] != expected_day_names:
            errors.append(f"{label}: day names/order do not match the selected split")

        frequencies = Counter(item.muscle for day in split.days for item in day.items)
        targets = {
            muscle: rules.weekly_target(
                muscle,
                template.goal,
                template.level,
                muscle in template.focus_muscles,
            )
            for muscle in frequencies
        }
        calculated_volume: defaultdict[str, float] = defaultdict(float)

        for day_index, day in enumerate(template.days, start=1):
            day_label = f"{label}/day-{day_index}"
            seconds = 0
            seen_ids: set[str] = set()
            for exercise in day.exercises:
                exercise_occurrences += 1
                source_id = exercise.exercise_source_id
                if source_id in seen_ids:
                    errors.append(f"{day_label}: duplicate exercise {source_id}")
                seen_ids.add(source_id)

                catalog_exercise = catalog.get(source_id)
                if catalog_exercise is None:
                    missing_catalog_ids.add(source_id)
                    continue
                allowed_roles = curated_roles.get(source_id)
                if allowed_roles is None:
                    uncurated_ids.add(source_id)
                    uncurated_occurrences += 1
                elif exercise.role not in allowed_roles:
                    errors.append(
                        f"{day_label}/{source_id}: role={exercise.role!r}; "
                        f"curated roles={sorted(allowed_roles)}"
                    )

                goal_rules = rules.GOALS[template.goal]
                expected_reps = (
                    goal_rules.compound_reps[template.level]
                    if exercise.role == "compound"
                    else goal_rules.isolation_reps
                )
                if (exercise.reps_min, exercise.reps_max) != expected_reps:
                    errors.append(
                        f"{day_label}/{source_id}: reps "
                        f"{(exercise.reps_min, exercise.reps_max)} != {expected_reps}"
                    )
                expected_rest = (
                    goal_rules.rest_compound[template.level]
                    if exercise.role == "compound"
                    else goal_rules.rest_isolation
                )
                if exercise.rest_seconds != expected_rest:
                    errors.append(
                        f"{day_label}/{source_id}: rest={exercise.rest_seconds} != {expected_rest}"
                    )

                seconds += rules.SETUP_SECONDS_PER_EXERCISE + exercise.sets * (
                    rules.SECONDS_PER_SET + exercise.rest_seconds
                )
                for muscle, value in rules.exercise_volume(
                    catalog_exercise.primaryMuscles,
                    catalog_exercise.secondaryMuscles,
                    exercise.sets,
                ).items():
                    calculated_volume[muscle] += value

            expected_minutes = rules.WARMUP_MINUTES + math.ceil(seconds / 60)
            if day.estimated_minutes != expected_minutes:
                errors.append(
                    f"{day_label}: estimated_minutes={day.estimated_minutes}; "
                    f"calculated={expected_minutes}"
                )
            if expected_minutes > template.session_minutes:
                errors.append(
                    f"{day_label}: duration {expected_minutes} exceeds "
                    f"{template.session_minutes} minute budget"
                )

        weekly = {entry.muscle: entry for entry in template.weekly_volume}
        if len(weekly) != len(template.weekly_volume) or set(weekly) != set(rules.TIER):
            errors.append(f"{label}: weekly_volume must contain each tracked muscle once")
        for muscle in rules.TIER:
            entry = weekly.get(muscle)
            if entry is None:
                continue
            expected_sets = round(calculated_volume[muscle] * 10) / 10
            if not math.isclose(entry.sets, expected_sets, abs_tol=0.051):
                errors.append(
                    f"{label}/{muscle}: weekly sets={entry.sets}; calculated={expected_sets}"
                )
            expected_target = targets.get(muscle, 0)
            if entry.target != expected_target:
                errors.append(
                    f"{label}/{muscle}: target={entry.target}; calculated={expected_target}"
                )

    if missing_catalog_ids:
        errors.append(
            f"exercise IDs missing from catalog ({len(missing_catalog_ids)}): "
            f"{sorted(missing_catalog_ids)[:20]}"
        )
    if uncurated_ids:
        warnings.append(
            f"{len(uncurated_ids)} exercise IDs ({uncurated_occurrences} occurrences) "
            "exist in the exercise catalog but are outside the deterministic engine's "
            "curated staples; valid as AI examples, not reproducible by the rules engine."
        )
    if approved_without_reviewer:
        warnings.append(
            f"{approved_without_reviewer} approved templates have no reviewer/date metadata."
        )

    print(f"Templates: {len(dataset.templates)}")
    print(f"Exercise occurrences: {exercise_occurrences}")
    print(f"Rules version: {dataset.rules_version}")
    print(f"Exercise catalog records: {len(catalog)}")
    for warning in warnings:
        print(f"WARNING: {warning}")
    for error in errors:
        print(f"ERROR: {error}")
    print(f"Result: {'VALID' if not errors else 'INVALID'}")
    return dataset, errors


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("templates", type=Path)
    parser.add_argument("catalog", type=Path)
    parser.add_argument("guidelines", type=Path)
    args = parser.parse_args()
    try:
        _, errors = validate_dataset(args.templates, args.catalog, args.guidelines)
    except (
        OSError,
        json.JSONDecodeError,
        SchemaError,
        ValidationError,
        ValueError,
        KeyError,
    ) as error:
        raise SystemExit(f"Template validation failed: {error}") from error
    if errors:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
