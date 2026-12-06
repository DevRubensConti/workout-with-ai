from datetime import datetime
from typing import Annotated, Literal, get_args
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

from src.workouts.ai_provider import AiProvider
from src.workouts.generator.rules import MUSCLE_LABELS
from src.workouts.generator.splits import SplitStyle, styles_for

TrainableMuscle = Literal[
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
# Mantido como contexto para futura avaliação por IA, sem filtro determinístico.
AvoidMuscle = Literal[
    "abdominals",
    "abductors",
    "adductors",
    "biceps",
    "calves",
    "chest",
    "forearms",
    "glutes",
    "hamstrings",
    "lats",
    "lower back",
    "middle back",
    "neck",
    "quadriceps",
    "shoulders",
    "traps",
    "triceps",
]


class GenerateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    goal: Literal["hypertrophy", "strength", "fat_loss", "general_health"]
    level: Literal["beginner", "intermediate", "expert"]
    days_per_week: int = Field(ge=2, le=6)
    session_minutes: int = Field(ge=30, le=120)
    # "auto" escolhe pelo número de dias; os demais dependem dos dias (ver splits.SPLITS)
    split_style: SplitStyle = "auto"
    focus_muscles: Annotated[list[TrainableMuscle], Field(max_length=3)] = []
    avoid_muscles: Annotated[
        list[AvoidMuscle],
        Field(
            max_length=6,
            description=(
                "Queixas para futura avaliação por IA. Não excluem nem reduzem a prioridade "
                "de exercícios no gerador por regras."
            ),
        ),
    ] = []

    @model_validator(mode="after")
    def split_style_must_exist_for_days(self):
        if self.split_style != "auto" and self.split_style not in styles_for(self.days_per_week):
            raise ValueError(
                "Esse estilo de divisão não está disponível para "
                f"{self.days_per_week} dias por semana."
            )
        return self


class GeneratedExercise(BaseModel):
    exercise_id: UUID
    name: str
    muscle_group: str
    equipment: str | None
    images: list[str]
    role: Literal["compound", "isolation"]
    sets: int
    reps_min: int
    reps_max: int
    rest_seconds: int
    notes: str | None = None
    attention_reason: str | None = None


class GeneratedDay(BaseModel):
    name: str
    notes: str
    estimated_minutes: int
    exercises: list[GeneratedExercise]


class WeeklyVolumeOut(BaseModel):
    muscle: str
    label: str
    sets: float
    target: int


class ReferenceOut(BaseModel):
    id: str
    text: str
    kind: str | None = None
    doi: str | None = None
    population_note: str | None = None


class GeneratedPlan(BaseModel):
    name: str
    description: str
    goal: str
    level: str
    split: str
    days: list[GeneratedDay]
    weekly_volume: list[WeeklyVolumeOut]
    rationale: list[str]
    warnings: list[str]
    references: list[ReferenceOut]
    rules_version: str
    review_status: str
    generator: Literal["rules", "gemini", "ollama"] = "rules"
    model: str | None = None
    prompt_version: str | None = None
    consent_version: str | None = None
    consented_at: datetime | None = None
    profile_updated_at: datetime | None = None


class AiGenerateIn(GenerateIn):
    provider: AiProvider = "gemini"
    ai_consent: Literal[True]
    consent_version: Literal["gemini-training-v1", "ollama-training-v1"]
    preferences: str = Field(default="", max_length=1000)
    complaint_details: str = Field(default="", max_length=1000)
    available_equipment: (
        list[Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]]
        | None
    ) = Field(default=None, max_length=30)
    preferred_exercise_ids: list[UUID] = Field(default_factory=list, max_length=10)

    @field_validator("ai_consent", mode="before")
    @classmethod
    def explicit_consent_only(cls, value):
        if value is not True:
            raise ValueError("É necessário consentimento explícito para enviar dados à IA.")
        return value

    @model_validator(mode="after")
    def consent_matches_provider(self):
        if self.consent_version != f"{self.provider}-training-v1":
            raise ValueError("A versão do consentimento não corresponde ao provedor selecionado.")
        if self.provider != "ollama" and (
            self.available_equipment is not None or self.preferred_exercise_ids
        ):
            raise ValueError("A seleção estruturada de candidatos está disponível no Ollama.")
        return self


assert set(MUSCLE_LABELS) == set(get_args(TrainableMuscle))
