from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, StringConstraints, field_validator

Username = Annotated[
    str, StringConstraints(strip_whitespace=True, to_lower=True, pattern=r"^[a-z0-9_]{3,30}$")
]
FriendshipStatus = Literal["none", "incoming", "outgoing", "friends"]


class SocialProfileIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    username: Username
    display_name: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)
    ]
    is_private: bool
    bio: Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)] | None = None

    @field_validator("username", mode="before")
    @classmethod
    def normalize_username(cls, value: object) -> object:
        return value.strip().lower() if isinstance(value, str) else value


class ProfileHeader(BaseModel):
    user_id: UUID
    username: str
    display_name: str
    is_private: bool


class SocialProfileOut(ProfileHeader):
    bio: str | None


class MemberOut(ProfileHeader):
    friendship_status: FriendshipStatus
    friendship_id: UUID | None


class MemberProfileOut(MemberOut):
    bio: str | None
    is_self: bool
    can_view_content: bool
    friend_count: int
    published_plan_count: int | None


class MemberPage(BaseModel):
    items: list[MemberOut]
    total: int


class FriendshipIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user_id: UUID


class FriendshipOut(BaseModel):
    id: UUID
    member: ProfileHeader
    status: Literal["pending", "accepted"]
    direction: Literal["incoming", "outgoing"]
    created_at: datetime
    accepted_at: datetime | None


class FriendshipPage(BaseModel):
    items: list[FriendshipOut]
    total: int
