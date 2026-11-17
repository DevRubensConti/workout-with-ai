from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

from src.workouts.ai_provider import AiProvider
from src.workouts.exercises.schemas import ExerciseSummary
from src.workouts.plans.schemas import WorkoutPlanDetail, WorkoutPlanIn
from src.workouts.sessions.schemas import SessionDetail


class DraftContext(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mode: Literal["draft"]
    workout: WorkoutPlanIn
    day_index: int = Field(ge=0)
    exercise_index: int = Field(ge=0)
    complaint_details: str = Field(default="", max_length=1000)
    avoid_muscles: list[
        Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
    ] = Field(default_factory=list, max_length=6)


class PlanContext(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mode: Literal["plan"]
    plan_id: UUID
    day_id: UUID
    row_id: UUID


class SessionContext(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mode: Literal["session"]
    session_id: UUID
    exercise_id: UUID


ReplacementContext = Annotated[
    DraftContext | PlanContext | SessionContext, Field(discriminator="mode")
]
SavedContext = Annotated[PlanContext | SessionContext, Field(discriminator="mode")]


class SuggestIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    context: ReplacementContext
    provider: AiProvider = "gemini"
    ai_consent: Literal[True]

    @field_validator("ai_consent", mode="before")
    @classmethod
    def explicit_consent_only(cls, value):
        if value is not True:
            raise ValueError("É necessário consentimento explícito para enviar dados à IA.")
        return value


ComparisonText = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)
]


class AiComparison(BaseModel):
    model_config = ConfigDict(extra="forbid")

    candidate_index: int = Field(strict=True, ge=0, le=2)
    pro: ComparisonText
    con: ComparisonText
    attention_reason: str = Field(max_length=350)


class AiComparisons(BaseModel):
    model_config = ConfigDict(extra="forbid")

    comparisons: list[AiComparison] = Field(min_length=1, max_length=3)


class ReplacementOption(BaseModel):
    exercise: ExerciseSummary
    pro: str
    con: str
    attention_reason: str | None = None


class SuggestionsOut(BaseModel):
    provider: AiProvider = "gemini"
    model: str | None = None
    options: list[ReplacementOption]
    revision: str
    message: str | None = None


class ApplyIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    context: SavedContext
    replacement_id: UUID
    revision: str = Field(min_length=64, max_length=4096)


class AppliedOut(BaseModel):
    plan: WorkoutPlanDetail | None = None
    session: SessionDetail | None = None
